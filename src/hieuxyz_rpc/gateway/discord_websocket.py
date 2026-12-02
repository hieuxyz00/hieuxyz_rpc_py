import asyncio
import json
import math
import random
import zlib
from typing import Any
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

import aiohttp

from ..utils.logger import logger
from .entities.identify import ClientProperties, get_identify_payload
from .entities.opcode import OpCode
from .entities.types import DiscordUser, PresenceUpdatePayload


class GatewayError(ConnectionError):
    """A terminal gateway error (for example invalid authentication)."""


class DiscordWebSocketOptions:
    """Gateway settings. Timeout is in milliseconds; retry delays are in seconds."""

    def __init__(
        self,
        always_reconnect: bool = False,
        properties: ClientProperties | None = None,
        connection_timeout: int = 30000,
        gateway_url: str = "wss://gateway.discord.gg/",
        reconnect_delay: float = 5.0,
        max_reconnect_delay: float = 60.0,
    ) -> None:
        if (
            not all(
                math.isfinite(value)
                for value in (connection_timeout, reconnect_delay, max_reconnect_delay)
            )
            or connection_timeout <= 0
            or reconnect_delay < 0
            or max_reconnect_delay < reconnect_delay
        ):
            raise ValueError("Invalid gateway timeout or reconnect delay")
        self.always_reconnect = always_reconnect
        self.properties = properties
        self.connection_timeout = connection_timeout
        self.gateway_url = gateway_url
        self.reconnect_delay = reconnect_delay
        self.max_reconnect_delay = max_reconnect_delay


class DiscordWebSocket:
    """Manage Discord Gateway authentication, heartbeats and session resumption.

    One supervisor owns all connection attempts, retries and heartbeat tasks.
    """

    MAX_PAYLOAD = 8 * 1024 * 1024
    FATAL_CODES = {4004, 4010, 4011, 4012, 4013, 4014}

    def __init__(self, token: str, options: DiscordWebSocketOptions):
        if len(token.split(".")) < 3:
            raise ValueError("Invalid token provided.")
        self.token = token
        self.options = options
        self.ws: aiohttp.ClientWebSocketResponse | None = None
        self.session: aiohttp.ClientSession | None = None
        self.sequence: int | None = None
        self.session_id: str | None = None
        self.resume_gateway_url: str | None = None
        self.user: DiscordUser | None = None
        self.heartbeat_task: asyncio.Task[None] | None = None
        self.listen_task: asyncio.Task[None] | None = None
        self.is_reconnecting = False
        self.permanent_close = False
        self.last_heartbeat_ack = True
        self.heartbeat_interval_value = 0
        self._ready_future: asyncio.Future[DiscordUser] | None = None
        self._buffer = bytearray()
        self._zlib = zlib.decompressobj()
        self._presence: PresenceUpdatePayload | None = None
        self._session_ready = False
        self._deadline: asyncio.Timeout | None = None
        self._close_code: int | None = None
        self._retry_floor = 0.0

    @property
    def ready_future(self) -> asyncio.Future[DiscordUser]:
        """Resolve with the logged-in user on READY; fail on a terminal startup error."""
        # Construction before asyncio.run() must not bind a future to the wrong loop.
        if self._ready_future is None:
            self._ready_future = asyncio.get_running_loop().create_future()
        return self._ready_future

    @staticmethod
    def _gateway_url(url: str) -> str:
        parts = urlsplit(url)
        params = dict(parse_qsl(parts.query))
        params.update(v="10", encoding="json", compress="zlib-stream")
        return urlunsplit((parts.scheme, parts.netloc, parts.path or "/", urlencode(params), ""))

    async def connect(self) -> None:
        """Start connecting, resuming an existing session when possible.

        Repeated calls while connecting or connected reuse the same supervisor.
        Await ``ready_future`` to wait for authentication.
        """
        if self.listen_task and not self.listen_task.done():
            return
        self.permanent_close = False
        if self._ready_future is not None and self._ready_future.done():
            self._ready_future = None
        _ = self.ready_future
        self.listen_task = asyncio.create_task(self._run(), name="rpc-gateway")

    async def _run(self) -> None:
        delay = self.options.reconnect_delay
        try:
            while not self.permanent_close:
                code = 1006  # EOF, DNS and transport failures are never normal closes.
                self.is_reconnecting = True
                self._session_ready = False
                self._close_code = None
                self._retry_floor = 0.0
                self._buffer.clear()
                self._zlib = zlib.decompressobj()
                try:
                    async with aiohttp.ClientSession() as session:
                        self.session = session
                        async with asyncio.timeout(
                            self.options.connection_timeout / 1000
                        ) as deadline:
                            self._deadline = deadline
                            url = self._gateway_url(
                                self.resume_gateway_url or self.options.gateway_url
                            )
                            self.ws = await session.ws_connect(url, max_msg_size=self.MAX_PAYLOAD)
                            self.is_reconnecting = False
                            await self._listen()
                            code = self._close_code or self.ws.close_code or 1006
                except (
                    aiohttp.ClientError,
                    OSError,
                    TimeoutError,
                    ValueError,
                    KeyError,
                    TypeError,
                    zlib.error,
                ) as error:
                    logger.warn(f"Gateway connection failed: {error}")
                finally:
                    await self._cleanup_heartbeat()
                    self.ws = None
                    self.session = None
                    self._deadline = None
                    self.is_reconnecting = False

                if code in (4007, 4009):
                    self._clear_session()
                if self.permanent_close:
                    break
                if not self._should_reconnect(code):
                    if not self.ready_future.done():
                        self.ready_future.set_exception(
                            GatewayError(f"Gateway closed with code {code}")
                        )
                    break
                if self._session_ready:
                    delay = self.options.reconnect_delay
                await asyncio.sleep(max(delay, self._retry_floor))
                delay = min(
                    self.options.max_reconnect_delay, max(delay * 2, self.options.reconnect_delay)
                )
        finally:
            self.is_reconnecting = False
            await self._cleanup_heartbeat()
            if self._ready_future is not None and not self._ready_future.done():
                self._ready_future.cancel()

    async def _listen(self) -> None:
        """Read and decode text events and bounded zlib-stream packets."""
        if self.ws is None:
            return
        async for msg in self.ws:
            if msg.type == aiohttp.WSMsgType.TEXT:
                await self._on_message(json.loads(msg.data))
            elif msg.type == aiohttp.WSMsgType.BINARY:
                self._buffer.extend(msg.data)
                if len(self._buffer) > self.MAX_PAYLOAD:
                    raise ValueError("Compressed gateway payload too large")
                while (end := self._buffer.find(b"\x00\x00\xff\xff")) >= 0:
                    packet = bytes(self._buffer[: end + 4])
                    del self._buffer[: end + 4]
                    raw = self._zlib.decompress(packet, self.MAX_PAYLOAD + 1)
                    if len(raw) > self.MAX_PAYLOAD or self._zlib.unconsumed_tail:
                        raise ValueError("Gateway payload too large")
                    await self._on_message(json.loads(raw))
            elif msg.type == aiohttp.WSMsgType.ERROR:
                raise aiohttp.ClientConnectionError(str(self.ws.exception()))

    def _clear_session(self) -> None:
        self.session_id = None
        self.sequence = None
        self.resume_gateway_url = None

    async def _on_message(self, payload: dict[str, Any]) -> None:
        if not isinstance(payload, dict):
            raise ValueError("Gateway payload must be an object")
        op = payload.get("op")
        d: Any = payload.get("d")
        if payload.get("s") is not None:
            self.sequence = payload["s"]
        if op == OpCode.HELLO:
            self.heartbeat_interval_value = d["heartbeat_interval"]
            if (
                not math.isfinite(self.heartbeat_interval_value)
                or self.heartbeat_interval_value <= 0
            ):
                raise ValueError("Invalid heartbeat interval")
            await self._start_heartbeating()
            if self.session_id and self.sequence is not None:
                await self._resume()
            else:
                await self._identify()
        elif op == OpCode.DISPATCH and payload.get("t") in ("READY", "RESUMED"):
            if payload["t"] == "READY":
                self.session_id = d["session_id"]
                self.resume_gateway_url = d.get("resume_gateway_url") or self.options.gateway_url
                self.user = d["user"]
            self._session_ready = True
            if self._deadline:
                self._deadline.reschedule(None)
            if not self.ready_future.done() and self.user is not None:
                self.ready_future.set_result(self.user)
            if self._presence is not None:
                await self._send_json({"op": OpCode.PRESENCE_UPDATE, "d": self._presence})
        elif op == OpCode.HEARTBEAT_ACK:
            self.last_heartbeat_ack = True
        elif op == OpCode.HEARTBEAT:
            await self._send_heartbeat(track_ack=False)
        elif op in (OpCode.INVALID_SESSION, OpCode.RECONNECT):
            if op == OpCode.INVALID_SESSION:
                self._retry_floor = random.uniform(1, 5)
                if not d:
                    self._clear_session()
            self._close_code = 4000
            if self.ws is not None:
                await self.ws.close(code=4000)

    async def _start_heartbeating(self) -> None:
        await self._cleanup_heartbeat()
        self.last_heartbeat_ack = True

        async def heartbeat_loop() -> None:
            interval = self.heartbeat_interval_value / 1000
            await asyncio.sleep(interval * random.random())
            while self.ws and not self.ws.closed:
                if not self.last_heartbeat_ack:
                    logger.warn("Heartbeat ACK missing; reconnecting.")
                    await self._force_teardown()
                    return
                await self._send_heartbeat()
                await asyncio.sleep(interval)

        self.heartbeat_task = asyncio.create_task(heartbeat_loop(), name="rpc-heartbeat")

    async def _send_heartbeat(self, track_ack: bool = True) -> None:
        if track_ack:
            self.last_heartbeat_ack = False
        await self._send_json({"op": OpCode.HEARTBEAT, "d": self.sequence})

    async def _identify(self) -> None:
        await self._send_json(
            {"op": OpCode.IDENTIFY, "d": get_identify_payload(self.token, self.options.properties)}
        )

    async def _resume(self) -> None:
        await self._send_json(
            {
                "op": OpCode.RESUME,
                "d": {"token": self.token, "session_id": self.session_id, "seq": self.sequence},
            }
        )

    async def send_activity(self, presence: PresenceUpdatePayload) -> None:
        """Send presence when ready and retain the latest payload for reconnect replay."""
        # Cache even while disconnected; the newest state is replayed after READY/RESUMED.
        self._presence = json.loads(json.dumps(presence))
        if self._session_ready:
            await self._send_json({"op": OpCode.PRESENCE_UPDATE, "d": self._presence})

    async def _send_json(self, data: dict[str, Any]) -> None:
        if self.ws and not self.ws.closed:
            try:
                await self.ws.send_json(data)
            except (aiohttp.ClientError, OSError, RuntimeError):
                await self._force_teardown()

    async def _force_teardown(self) -> None:
        if self.session and not self.session.closed:
            await self.session.close()

    async def close(self, force: bool = False) -> None:
        """Close the socket and its tasks.

        Args:
            force: Disable retries even when ``always_reconnect`` is enabled.
        """
        if force or not self.options.always_reconnect:
            self.permanent_close = True
            if self.listen_task and self.listen_task is not asyncio.current_task():
                self.listen_task.cancel()
                try:
                    await self.listen_task
                except asyncio.CancelledError:
                    pass
        elif self.ws:
            self._close_code = 1000
            await self.ws.close(code=1000)
        await self._force_teardown()

    async def _cleanup_heartbeat(self) -> None:
        task, self.heartbeat_task = self.heartbeat_task, None
        if task and task is not asyncio.current_task():
            task.cancel()
            try:
                await task
            except asyncio.CancelledError:
                pass

    def _should_reconnect(self, code: int) -> bool:
        return code not in self.FATAL_CODES and (self.options.always_reconnect or code != 1000)
