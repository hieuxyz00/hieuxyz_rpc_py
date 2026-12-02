from typing import Any, TypedDict


class ClientProperties(TypedDict, total=False):
    """
    Client properties to send to Discord gateway.

    Attributes:
        os (str): The operating system. (e.g., 'Windows', 'Android')
        browser (str): The browser or client. (e.g., 'Discord Client', 'Discord Android')
        device (str): The device. (e.g., 'Android16')
    """

    os: str | None
    browser: str | None
    device: str | None


def get_identify_payload(token: str, properties: ClientProperties | None = None) -> dict[str, Any]:
    default_properties = {
        "os": "Windows",
        "browser": "Discord Client",
        "device": "hieuxyz©rpc",
    }

    final_properties = default_properties.copy()
    if properties:
        final_properties.update({k: v for k, v in properties.items() if isinstance(v, str)})

    return {
        "token": token,
        "capabilities": 65,
        "largeThreshold": 50,
        "properties": final_properties,
        "compress": True,
    }
