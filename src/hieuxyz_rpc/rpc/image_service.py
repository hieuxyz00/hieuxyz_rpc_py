import os
from typing import NotRequired, TypedDict

import aiohttp

from ..utils.logger import logger

DEFAULT_IMAGE_SERVICE_URL = "https://rpc-api.hieuxyz.workers.dev"


class UploadResult(TypedDict):
    """Resolved Discord asset key and optional renewal message metadata."""

    id: str
    message_id: NotRequired[str | None]


class DiscordAsset(TypedDict):
    """An image asset registered to a Discord application."""

    id: str
    name: str
    type: int


class ImageService:
    """
    A service to handle external image proxying and local image uploading.
    Interact with a backend API service to manage image assets.
    """

    def __init__(
        self,
        api_base_url: str | None = None,
        discord_api_base_url: str = "https://discord.com/api/v10",
    ) -> None:
        """
        Create an ImageService instance.

        Args:
            api_base_url (str): The base URL of the image upload/proxy API.
            discord_api_base_url (str): Discord REST endpoint, using API v10 by default.
        """
        self.api_base_url = api_base_url or DEFAULT_IMAGE_SERVICE_URL
        self.discord_api_base_url = discord_api_base_url
        self._session: aiohttp.ClientSession | None = None

    async def _get_session(self) -> aiohttp.ClientSession:
        if self._session is None or self._session.closed:
            self._session = aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=30))
        return self._session

    async def close(self) -> None:
        """Release the shared HTTP session; await before closing the event loop."""
        if self._session and not self._session.closed:
            await self._session.close()

    async def get_external_url(self, url: str) -> UploadResult | None:
        """
        Get an asset key proxy for an external image URL.

        Args:
            url (str): URL of external image.

        Returns:
            Optional[Dict]: Asset key resolved (id) or None if failed.
        """
        try:
            session = await self._get_session()
            async with session.get(f"{self.api_base_url}/image", params={"url": url}) as response:
                response.raise_for_status()
                data = await response.json()
                if (
                    isinstance(data, dict)
                    and data.get("status") == 200
                    and isinstance(data.get("id"), str)
                ):
                    return {"id": data["id"]}
        except Exception as error:
            logger.error(f"Unable to get external proxy URL for {url}: {error}")
        return None

    async def upload_image(self, file_path: str, file_name: str) -> UploadResult | None:
        """
        Upload an image from the local file system to the image service.

        Args:
            file_path (str): Path to the image file.
            file_name (str): File name to use when uploading.

        Returns:
            Optional[Dict]: Dict with 'id' and 'message_id' or None if failed.
        """
        try:
            if not os.path.exists(file_path):
                logger.error(f"File not found at path: {file_path}")
                return None

            with open(file_path, "rb") as file:
                data = aiohttp.FormData()
                data.add_field("file", file, filename=file_name)
                data.add_field("file_name", file_name)
                session = await self._get_session()
                async with session.post(f"{self.api_base_url}/upload", data=data) as response:
                    response.raise_for_status()
                    res_data = await response.json()
                    if (
                        isinstance(res_data, dict)
                        and res_data.get("status") == 200
                        and isinstance(res_data.get("id"), str)
                    ):
                        message_id = res_data.get("message_id")
                        return {
                            "id": res_data["id"],
                            "message_id": message_id if isinstance(message_id, str) else None,
                        }
        except Exception as error:
            logger.error(f"Unable to upload image {file_name}: {error}")
        return None

    async def renew_image(self, asset_id: str) -> str | None:
        """
        Requests a new signed URL for an expired or expiring attachment asset.

        Args:
            asset_id (str): The asset ID part of the URL.

        Returns:
            Optional[str]: The new asset key or None if it failed.
        """
        try:
            session = await self._get_session()
            async with session.post(
                f"{self.api_base_url}/renew", json={"asset_id": asset_id}
            ) as response:
                response.raise_for_status()
                data = await response.json()
                if isinstance(data, dict) and data.get("status") == 200:
                    renewed_id = data.get("id")
                    if isinstance(renewed_id, str) and renewed_id:
                        return renewed_id
        except Exception as error:
            logger.error(f"Failed to renew asset {asset_id}: {error}")
        return None

    async def fetch_application_assets(self, application_id: str) -> list[DiscordAsset]:
        """
        Fetch all assets for a specific Discord Application.

        Args:
            application_id (str): The ID of the application.

        Returns:
            List[Dict]: List of assets (id, name, type).
        """
        try:
            url = f"{self.discord_api_base_url}/oauth2/applications/{application_id}/assets"
            session = await self._get_session()
            async with session.get(url) as response:
                response.raise_for_status()
                data = await response.json()
                if not isinstance(data, list):
                    return []
                return [
                    {"id": item["id"], "name": item["name"], "type": item["type"]}
                    for item in data
                    if isinstance(item, dict)
                    and isinstance(item.get("id"), str)
                    and isinstance(item.get("name"), str)
                    and isinstance(item.get("type"), int)
                ]
        except Exception as error:
            logger.error(
                f"Failed to fetch assets for application {application_id}: {error}. Ensure the App ID is correct."
            )
            return []
