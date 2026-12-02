import asyncio
import copy
import re
import time
from collections.abc import Awaitable, Callable
from typing import Any, TypedDict
from urllib.parse import parse_qs, urlparse

from ..gateway.entities.types import (
    Activity,
    ActivityAssets,
    ActivityButton,
    ActivitySecrets,
    ActivityTimestamps,
    ActivityType,
    PresenceStatus,
)
from ..gateway.entities.types import DiscordPlatform as DiscordPlatform
from ..utils.logger import logger
from .image_service import ImageService
from .rpc_image import ApplicationImage, DiscordImage, ExternalImage, RawImage, RpcImage

UpdateCallback = Callable[[], Awaitable[None]]


class RpcAssets(TypedDict, total=False):
    """Pending images and hover text, resolved when the activity is built."""

    large_image: RpcImage
    small_image: RpcImage
    large_text: str | None
    small_text: str | None


class HieuxyzRPC:
    """
    Class built for creating and managing Discord Rich Presence states.
    """

    def __init__(self, image_service: ImageService, on_update: UpdateCallback):
        self.image_service = image_service
        self.on_update = on_update
        self.activity: Activity = {}
        self.assets: RpcAssets = {}
        self.status: PresenceStatus = "online"
        self.application_id = "1416676323459469363"
        self.platform: DiscordPlatform = "desktop"
        self.resolved_assets_cache: dict[str, str] = {}
        self.asset_message_ids: dict[str, str] = {}
        self.MAX_CACHE_SIZE = 50
        self.application_assets_cache: dict[str, dict[str, str]] = {}
        self.renewal_task: asyncio.Task[None] | None = None

    @property
    def large_image_url(self) -> str | None:
        """Returns the resolved URL for the large image, or None."""
        if "large_image" not in self.assets or not self.assets["large_image"]:
            return None
        cache_key = self.assets["large_image"].get_cache_key()
        resolved_asset = self.resolved_assets_cache.get(cache_key)
        return self._resolve_asset_url(resolved_asset) if resolved_asset else None

    @property
    def small_image_url(self) -> str | None:
        """Returns the resolved URL for the small image, or None."""
        if "small_image" not in self.assets or not self.assets["small_image"]:
            return None
        cache_key = self.assets["small_image"].get_cache_key()
        resolved_asset = self.resolved_assets_cache.get(cache_key)
        return self._resolve_asset_url(resolved_asset) if resolved_asset else None

    @property
    def current_status(self) -> PresenceStatus:
        """Get the current status set for this RPC instance."""
        return self.status

    def _resolve_asset_url(self, asset_key: str) -> str | None:
        if asset_key.startswith("mp:"):
            return f"https://media.discordapp.net/{asset_key[3:]}"
        if asset_key.startswith("spotify:"):
            return f"https://i.scdn.co/image/{asset_key[8:]}"
        if asset_key.startswith("youtube:"):
            return f"https://i.ytimg.com/vi/{asset_key[8:]}/hqdefault.jpg"
        if asset_key.startswith("twitch:"):
            return f"https://static-cdn.jtvnw.net/previews-ttv/live_user_{asset_key[7:]}.png"
        if self.application_id and not asset_key.startswith("http"):
            return f"https://cdn.discordapp.com/app-assets/{self.application_id}/{asset_key}.png"
        return None

    def _to_rpc_image(self, source: str | RpcImage) -> RpcImage:
        if not isinstance(source, str):
            return source

        if source.startswith("https://") or source.startswith("http://"):
            try:
                url = urlparse(source)
                if url.hostname in ["cdn.discordapp.com", "media.discordapp.net"]:
                    discord_asset_path = url.path[1:] + (f"?{url.query}" if url.query else "")
                    return DiscordImage(discord_asset_path)
                else:
                    return ExternalImage(source)
            except ValueError:
                logger.warn(f'Could not parse "{source}" into a valid URL. Treating as RawImage.')
                return RawImage(source)

        if source.startswith("attachments/") or source.startswith("external/"):
            return DiscordImage(source)
        if re.match(r"^[a-zA-Z0-9_]+$", source) and not re.match(r"^\d{17,20}$", source):
            return ApplicationImage(source)

        return RawImage(source)

    def _cleanup_nulls(self, obj: dict[str, Any]) -> dict[str, Any]:
        return {k: v for k, v in obj.items() if v is not None}

    def _sanitize(self, s: str, length: int = 128) -> str:
        return s[:length] if len(s) > length else s

    def set_name(self, name: str) -> "HieuxyzRPC":
        """Name the operation (first line of RPC)."""
        self.activity["name"] = self._sanitize(name)
        return self

    def set_details(self, details: str) -> "HieuxyzRPC":
        """Set details for the operation (second line of RPC)."""
        self.activity["details"] = self._sanitize(details)
        return self

    def set_state(self, state: str) -> "HieuxyzRPC":
        """Set the state for the operation (third line of the RPC)."""
        self.activity["state"] = self._sanitize(state)
        return self

    def set_type(self, type_val: int | str) -> "HieuxyzRPC":
        """Set the activity type."""
        if isinstance(type_val, str):
            type_map = {
                "playing": ActivityType.Playing,
                "streaming": ActivityType.Streaming,
                "listening": ActivityType.Listening,
                "watching": ActivityType.Watching,
                "custom": ActivityType.Custom,
                "competing": ActivityType.Competing,
            }
            self.activity["type"] = type_map.get(type_val.lower(), ActivityType.Playing)
        else:
            self.activity["type"] = type_val
        return self

    def set_timestamps(self, start: int | None = None, end: int | None = None) -> "HieuxyzRPC":
        """Set a start and/or end timestamp for the activity."""
        timestamps: ActivityTimestamps = {}
        if start is not None:
            timestamps["start"] = start
        if end is not None:
            timestamps["end"] = end
        self.activity["timestamps"] = timestamps
        return self

    def set_party(self, current_size: int, max_size: int, id_val: str = "hieuxyz") -> "HieuxyzRPC":
        """Set party information for the activity."""
        self.activity["party"] = {"id": id_val, "size": [current_size, max_size]}
        return self

    def set_large_image(self, source: str | RpcImage, text: str | None = None) -> "HieuxyzRPC":
        """Set large image and its caption text."""
        self.assets["large_image"] = self._to_rpc_image(source)
        self.assets["large_text"] = self._sanitize(text) if text is not None else None
        return self

    def set_small_image(self, source: str | RpcImage, text: str | None = None) -> "HieuxyzRPC":
        """Set the small image and its caption text."""
        self.assets["small_image"] = self._to_rpc_image(source)
        self.assets["small_text"] = self._sanitize(text) if text is not None else None
        return self

    def add_button(self, label: str, url: str) -> "HieuxyzRPC":
        """Add a single button to the activity."""
        if self.activity.get("buttons") is None:
            self.activity["buttons"] = []
        if self.activity.get("metadata") is None:
            self.activity["metadata"] = {"button_urls": []}
        labels = self.activity["buttons"]
        metadata = self.activity["metadata"]
        assert labels is not None and metadata is not None
        if metadata.get("button_urls") is None:
            metadata["button_urls"] = []
        urls = metadata["button_urls"]
        assert urls is not None

        if len(labels) >= 2:
            logger.warn("Cannot add more than 2 buttons. Button ignored.")
            return self

        labels.append(self._sanitize(label, 32))
        urls.append(url)
        return self

    def set_buttons(self, buttons: list[ActivityButton]) -> "HieuxyzRPC":
        """Set clickable buttons for RPC (up to 2)."""
        valid_buttons = buttons[:2]
        self.activity["buttons"] = [self._sanitize(b["label"], 32) for b in valid_buttons]
        self.activity["metadata"] = {"button_urls": [b["url"] for b in valid_buttons]}
        return self

    def set_secrets(self, secrets: ActivitySecrets) -> "HieuxyzRPC":
        """Set secrets for joining, spectating, and matching games."""
        self.activity["secrets"] = secrets
        return self

    def set_sync_id(self, sync_id: str) -> "HieuxyzRPC":
        """Set the sync_id, typically used for Spotify track synchronization."""
        self.activity["sync_id"] = sync_id
        return self

    def set_flags(self, flags: int) -> "HieuxyzRPC":
        """Set activity flags."""
        self.activity["flags"] = flags
        return self

    def set_application_id(self, id_val: str) -> "HieuxyzRPC":
        """Set custom application ID for RPC."""
        if not re.fullmatch(r"[0-9]{17,20}", id_val):
            raise ValueError("The app ID must be a valid number string (17-20 digits).")
        self.application_id = id_val
        return self

    def set_status(self, status: PresenceStatus) -> "HieuxyzRPC":
        """Set the user's status."""
        self.status = status
        return self

    def set_platform(self, platform: DiscordPlatform) -> "HieuxyzRPC":
        """Set the platform on which the activity is running."""
        self.platform = platform
        return self

    def set_instance(self, instance: bool) -> "HieuxyzRPC":
        """Marks the activity as a joinable instance for the game."""
        self.activity["instance"] = instance
        return self

    def clear_details(self) -> "HieuxyzRPC":
        """Remove activity details."""
        self.activity.pop("details", None)
        return self

    def clear_state(self) -> "HieuxyzRPC":
        """Remove the activity state."""
        self.activity.pop("state", None)
        return self

    def clear_timestamps(self) -> "HieuxyzRPC":
        """Remove start and end timestamps."""
        self.activity.pop("timestamps", None)
        return self

    def clear_party(self) -> "HieuxyzRPC":
        """Remove party ID and size."""
        self.activity.pop("party", None)
        return self

    def clear_buttons(self) -> "HieuxyzRPC":
        """Remove buttons and their matching URLs."""
        self.activity.pop("buttons", None)
        self.activity.pop("metadata", None)
        return self

    def clear_secrets(self) -> "HieuxyzRPC":
        """Remove join, spectate and match secrets."""
        self.activity.pop("secrets", None)
        return self

    def clear_instance(self) -> "HieuxyzRPC":
        """Remove the instance flag, including an explicit false value."""
        self.activity.pop("instance", None)
        return self

    def clear_large_image(self) -> "HieuxyzRPC":
        """Remove the large image and its hover text."""
        self.assets.pop("large_image", None)
        self.assets.pop("large_text", None)
        return self

    def clear_small_image(self) -> "HieuxyzRPC":
        """Remove the small image and its hover text."""
        self.assets.pop("small_image", None)
        self.assets.pop("small_text", None)
        return self

    def _get_expiry_time(self, asset_key: str) -> int | None:
        if not asset_key.startswith("mp:attachments"):
            return None
        url_part = asset_key[3:]
        try:
            url = urlparse(f"https://cdn.discordapp.com/{url_part}")
            expires_timestamp = parse_qs(url.query).get("ex", [None])[0]
            if expires_timestamp:
                return int(expires_timestamp, 16) * 1000
        except Exception:
            logger.error(f"Could not parse asset URL for expiry check: {asset_key}")
        return None

    async def _renew_asset_if_needed(self, cache_key: str, asset_key: str) -> str:
        expiry_time_ms = self._get_expiry_time(asset_key)
        if expiry_time_ms and expiry_time_ms < (time.time() * 1000) + 3600000:
            # logger.info(f"Asset {cache_key} is expiring soon. Renewing...")
            message_id = self.asset_message_ids.get(cache_key)
            parts = asset_key.split("/")
            if message_id and len(parts) >= 4:
                channel_id = parts[1]
                filename = parts[-1].split("?")[0]
                renew_id = f"{channel_id}/{message_id}/{filename}"
                new_asset = await self.image_service.renew_image(renew_id)
                if new_asset:
                    if self.resolved_assets_cache.get(cache_key) == asset_key:
                        self.resolved_assets_cache[cache_key] = new_asset
                    return new_asset
            else:
                logger.warn(f"Cannot renew asset: Message ID missing for {cache_key}")

            logger.warn("Failed to renew asset, will use the old one.")
        return asset_key

    def _start_background_renewal(self) -> None:
        async def renewal_loop() -> None:
            while True:
                await asyncio.sleep(600)
                # logger.info('Running background asset renewal check...')
                for cache_key, asset_key in list(self.resolved_assets_cache.items()):
                    try:
                        await self._renew_asset_if_needed(cache_key, asset_key)
                    except Exception as error:
                        logger.warn(f"Asset renewal failed: {error}")

        if self.renewal_task:
            self.renewal_task.cancel()

        try:
            loop = asyncio.get_running_loop()
            self.renewal_task = loop.create_task(renewal_loop())
        except RuntimeError:
            pass

    def stop_background_renewal(self) -> None:
        """Stop periodic attachment renewal; cached assets remain available."""
        if self.renewal_task:
            self.renewal_task.cancel()
            self.renewal_task = None

    async def _ensure_app_assets_loaded(self, application_id: str | None = None) -> None:
        application_id = application_id or self.application_id
        if application_id not in self.application_assets_cache:
            logger.info(f"Fetching assets for Application ID: {self.application_id}...")
            assets = await self.image_service.fetch_application_assets(application_id)
            if not assets:
                return  # Retry transient failures on the next build.
            if len(self.application_assets_cache) >= self.MAX_CACHE_SIZE:
                self.application_assets_cache.pop(next(iter(self.application_assets_cache)))
            asset_map = {}
            for asset in assets:
                asset_map[asset["name"]] = asset["id"]
            self.application_assets_cache[application_id] = asset_map
            logger.info(f"Loaded {len(assets)} assets for Application ID: {self.application_id}.")

    async def _resolve_image(
        self, image: RpcImage | None, application_id: str | None = None
    ) -> str | None:
        application_id = application_id or self.application_id
        if not image:
            return None
        cache_key = image.get_cache_key()

        if cache_key.startswith("app_asset:"):
            await self._ensure_app_assets_loaded(application_id)
            asset_name = cache_key[len("app_asset:") :]
            app_assets = self.application_assets_cache.get(application_id)
            asset_id = app_assets.get(asset_name) if app_assets else None
            if not asset_id:
                logger.warn(
                    f'Asset with name "{asset_name}" not found for Application ID {self.application_id}.'
                )
                return None
            self._cache_asset(cache_key, asset_id)
            return asset_id

        if (
            len(self.resolved_assets_cache) >= self.MAX_CACHE_SIZE
            and cache_key not in self.resolved_assets_cache
        ):
            oldest_key = next(iter(self.resolved_assets_cache))
            del self.resolved_assets_cache[oldest_key]
            self.asset_message_ids.pop(oldest_key, None)

        cached_asset = self.resolved_assets_cache.get(cache_key)
        if cached_asset:
            return await self._renew_asset_if_needed(cache_key, cached_asset)

        result = await image.resolve(self.image_service)
        if result and "id" in result:
            asset_id = result["id"]

            message_id = result.get("message_id")
            if message_id:
                self.asset_message_ids[cache_key] = message_id
                if self.renewal_task is None:
                    self._start_background_renewal()

            if asset_id.startswith("app_asset:"):
                return await self._resolve_image(ApplicationImage(asset_id[10:]), application_id)

            self._cache_asset(cache_key, asset_id)
            return asset_id
        return None

    def _cache_asset(self, key: str, value: str) -> None:
        if (
            len(self.resolved_assets_cache) >= self.MAX_CACHE_SIZE
            and key not in self.resolved_assets_cache
        ):
            oldest = next(iter(self.resolved_assets_cache))
            self.resolved_assets_cache.pop(oldest)
            self.asset_message_ids.pop(oldest, None)
        self.resolved_assets_cache[key] = value

    async def build_activity(self) -> Activity | None:
        """
        Publicly accessible method to build the Activity object.
        """
        activity = copy.deepcopy(self.activity)
        assets = self.assets.copy()
        application_id = self.application_id
        platform = self.platform
        if (
            not self.activity
            and not self.assets.get("large_image")
            and not self.assets.get("small_image")
        ):
            return None

        large_image = await self._resolve_image(assets.get("large_image"), application_id)
        small_image = await self._resolve_image(assets.get("small_image"), application_id)

        final_assets: ActivityAssets = {}
        large_text = assets.get("large_text")
        small_text = assets.get("small_text")
        if large_text is not None:
            final_assets["large_text"] = large_text
        if small_text is not None:
            final_assets["small_text"] = small_text
        if large_image:
            final_assets["large_image"] = large_image
        if small_image:
            final_assets["small_image"] = small_image

        final_activity = activity

        if large_image or small_image:
            final_activity["assets"] = final_assets

        final_activity["application_id"] = application_id
        final_activity["platform"] = platform

        if not final_activity.get("name"):
            final_activity["name"] = "hieuxyzRPC"
        if "type" not in final_activity:
            final_activity["type"] = ActivityType.Playing

        return final_activity

    async def build(self) -> None:
        """Builds and sends the presence payload to Discord."""
        await self.on_update()

    async def update_rpc(self) -> None:
        """Alias for build()."""
        await self.build()

    def clear(self) -> None:
        """Clears the Rich Presence from the user's profile and resets the builder."""
        self.activity = {}
        self.assets = {}
        self.application_id = "1416676323459469363"
        self.platform = "desktop"
        logger.info("RPC instance cleared.")
        asyncio.ensure_future(self.on_update())

    def clear_cache(self) -> None:
        """Manually clear the asset cache to free memory."""
        self.resolved_assets_cache.clear()
        self.application_assets_cache.clear()
        self.asset_message_ids.clear()
        logger.info("RPC Asset cache has been cleared.")

    def destroy(self) -> None:
        """Permanently destroy this RPC instance."""
        self.stop_background_renewal()
        self.clear_cache()
        self.activity = {}
        self.assets = {}
