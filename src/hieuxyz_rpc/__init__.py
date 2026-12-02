__VERSION__ = "0.0.4"
__AUTHOR__ = "hieuxyz"
from .client import Client, ClientOptions
from .gateway.discord_websocket import DiscordWebSocket, DiscordWebSocketOptions, GatewayError
from .gateway.entities.identify import ClientProperties
from .gateway.entities.types import (
    Activity,
    ActivityButton,
    ActivityFlags,
    ActivitySecrets,
    ActivityType,
    DiscordPlatform,
    DiscordUser,
    PresenceStatus,
    PresenceUpdatePayload,
)
from .rpc.hieuxyz_rpc import HieuxyzRPC
from .rpc.image_service import DEFAULT_IMAGE_SERVICE_URL, DiscordAsset, ImageService, UploadResult
from .rpc.rpc_image import (
    ApplicationImage,
    DiscordImage,
    ExternalImage,
    LocalImage,
    RawImage,
    RpcImage,
)
from .utils.logger import logger

__all__ = [
    "__VERSION__",
    "__AUTHOR__",
    "Client",
    "ClientOptions",
    "DiscordWebSocket",
    "DiscordWebSocketOptions",
    "GatewayError",
    "ClientProperties",
    "Activity",
    "ActivityButton",
    "ActivityFlags",
    "ActivitySecrets",
    "ActivityType",
    "DiscordPlatform",
    "DiscordUser",
    "PresenceStatus",
    "PresenceUpdatePayload",
    "HieuxyzRPC",
    "DEFAULT_IMAGE_SERVICE_URL",
    "DiscordAsset",
    "ImageService",
    "UploadResult",
    "RpcImage",
    "ApplicationImage",
    "DiscordImage",
    "ExternalImage",
    "LocalImage",
    "RawImage",
    "logger",
]
