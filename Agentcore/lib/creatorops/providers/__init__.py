from .base import Provider, ProviderUnavailable, clean_handle, parse_count
from .seed import SeedProvider
from .youtube import YouTubeProvider
from .browser import BrowserProvider
from .apify import ApifyProvider
from .modash import ModashProvider


def registry():
    import json
    import os
    from pathlib import Path
    config = os.environ.get("CREATOROPS_CONNECTIONS")
    if config and Path(config).exists():
        os.environ.update(json.loads(Path(config).read_text()))
    return {
        "seed": SeedProvider(),
        "youtube": YouTubeProvider(),
        "browser": BrowserProvider(),
        "apify": ApifyProvider(),
        "modash": ModashProvider(),
    }


DEFAULT_PROVIDERS = ["youtube"]
