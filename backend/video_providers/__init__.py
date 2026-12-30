from video_providers.kling_provider import KlingVideoProvider
from video_providers.veo_provider import VeoVideoProvider

_PROVIDERS = {
    "veo": VeoVideoProvider(),
    "kling": KlingVideoProvider(),
}


def get_provider(provider_id: str):
    pid = (provider_id or "").lower()
    if pid not in _PROVIDERS:
        raise ValueError(f"Unknown video provider '{provider_id}'. Supported: {list(_PROVIDERS.keys())}")
    return _PROVIDERS[pid]


def list_providers() -> list:
    return [
        {
            "provider_id": p.provider_id,
            "name": p.display_name,
            "configured": p.is_configured(),
            "env_var": p.env_var,
        }
        for p in _PROVIDERS.values()
    ]
