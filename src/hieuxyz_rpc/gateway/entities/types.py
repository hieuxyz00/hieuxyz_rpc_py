from enum import IntEnum, IntFlag
from typing import Any, Literal, TypedDict

PresenceStatus = Literal["online", "dnd", "idle", "invisible", "offline"]
DiscordPlatform = Literal["desktop", "android", "ios", "samsung", "xbox", "ps4", "ps5", "embedded"]


class ActivityButton(TypedDict):
    """A button label and its destination URL; up to two buttons are sent."""

    label: str
    url: str


class ActivityType(IntEnum):
    Playing = 0
    Streaming = 1
    Listening = 2
    Watching = 3
    Custom = 4
    Competing = 5


class UserFlags(IntFlag):
    STAFF = 1 << 0
    PARTNER = 1 << 1
    HYPESQUAD = 1 << 2
    BUG_HUNTER_LEVEL_1 = 1 << 3
    HYPESQUAD_ONLINE_HOUSE_1 = 1 << 6  # Bravery
    HYPESQUAD_ONLINE_HOUSE_2 = 1 << 7  # Brilliance
    HYPESQUAD_ONLINE_HOUSE_3 = 1 << 8  # Balance
    PREMIUM_EARLY_SUPPORTER = 1 << 9
    TEAM_PSEUDO_USER = 1 << 10
    BUG_HUNTER_LEVEL_2 = 1 << 14
    VERIFIED_BOT = 1 << 16
    VERIFIED_DEVELOPER = 1 << 17
    CERTIFIED_MODERATOR = 1 << 18
    BOT_HTTP_INTERACTIONS = 1 << 19
    ACTIVE_DEVELOPER = 1 << 22


class ActivityFlags(IntFlag):
    INSTANCE = 1 << 0
    JOIN = 1 << 1
    SPECTATE = 1 << 2
    JOIN_REQUEST = 1 << 3
    SYNC = 1 << 4
    PLAY = 1 << 5


class DiscordUser(TypedDict, total=False):
    """
    Represents a Discord User structure from the Gateway.
    Using total=False to allow optional fields without strict checks at runtime.
    """

    id: str
    username: str
    discriminator: str
    global_name: str | None
    avatar: str | None
    bot: bool | None
    system: bool | None
    mfa_enabled: bool | None
    banner: str | None
    accent_color: int | None
    locale: str | None
    verified: bool | None
    email: str | None
    flags: int | None
    premium_type: int | None  # 0: None, 1: Nitro Classic, 2: Nitro, 3: Nitro Basic
    public_flags: int | None
    bio: str | None
    phone: str | None
    nsfw_allowed: bool | None
    pronouns: str | None
    mobile: bool | None
    desktop: bool | None
    clan: dict[str, Any] | None
    primary_guild: dict[str, Any] | None
    purchased_flags: int | None
    premium_usage_flags: int | None
    premium: bool | None
    premium_state: dict[str, Any] | None
    avatar_decoration_data: dict[str, Any] | None
    collectibles: dict[str, Any] | None
    display_name_styles: dict[str, Any] | None
    banner_color: str | None
    age_verification_status: int | None


class ActivityParty(TypedDict, total=False):
    id: str | None
    size: list[int] | None  # [current, max]


class ActivityTimestamps(TypedDict, total=False):
    start: int | None
    end: int | None


class ActivityAssets(TypedDict, total=False):
    large_image: str | None
    large_text: str | None
    small_image: str | None
    small_text: str | None


class ActivitySecrets(TypedDict, total=False):
    join: str | None
    spectate: str | None
    match: str | None


class ActivityMetadata(TypedDict, total=False):
    button_urls: list[str] | None


class Activity(TypedDict, total=False):
    name: str
    type: int
    application_id: str | None
    details: str | None
    state: str | None
    platform: str | None
    instance: bool | None
    flags: int | None
    sync_id: str | None
    party: ActivityParty | None
    timestamps: ActivityTimestamps | None
    assets: ActivityAssets | None
    secrets: ActivitySecrets | None
    buttons: list[str] | None
    metadata: ActivityMetadata | None


class PresenceUpdatePayload(TypedDict):
    since: int
    activities: list[Activity]
    status: PresenceStatus
    afk: bool
