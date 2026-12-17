"""Provider contract: every discovery source returns the same creator shape."""

from __future__ import annotations

import re
import urllib.request
from typing import Any, Dict, List


class ProviderUnavailable(Exception):
    """Raised when a provider cannot run (missing key, missing login, offline)."""


class Provider:
    name = "base"
    kind = "free"  # free | byok
    platform = "web"

    def available(self) -> bool:
        return True

    def search(self, plan: Dict[str, Any], limit: int) -> List[Dict[str, Any]]:
        raise NotImplementedError

    def enrich(self, creator: Dict[str, Any]) -> Dict[str, Any] | None:
        return None


def parse_count(text: str | None) -> int | None:
    """'1.02K subscribers' -> 1020, '1.2万' -> 12000, '12,400' -> 12400."""
    if not text:
        return None
    t = str(text).strip().lower().replace(",", "")
    m = re.search(r"(\d+(?:\.\d+)?)\s*([kmb万亿]?)", t)
    if not m:
        return None
    value = float(m.group(1)) * {"":1, "k":1000, "m":1000000, "b":1000000000, "万":10000, "亿":100000000}[m.group(2)]

    return int(value)


def fetch(url: str, *, data: bytes | None = None, headers: Dict[str, str] | None = None, timeout: int = 30) -> bytes:
    # Call urlopen the same way existing tests stub it: read() directly, no context manager.
    request = urllib.request.Request(url, data=data, headers=headers or {}, method="POST" if data is not None else "GET")
    if request.has_header("Authorization"):
        from .tiktok_data import NoRedirect
        with urllib.request.build_opener(NoRedirect).open(request,timeout=timeout) as response:
            return response.read()
    return urllib.request.urlopen(request, timeout=timeout).read()


def creator(handle: str, **fields: Any) -> Dict[str, Any]:
    """One creator shape. Callers override only the fields they actually know."""
    row: Dict[str, Any] = {
        "platform": "web", "handle": handle, "name": handle, "url": "", "bio": "",
        "followers": None, "posts": None, "engagement": None, "email": None,
        "location": None, "niche": None, "language": "en",
        "source": "", "confidence": 0.5, "sources": [],
    }
    row.update(fields)
    return row


def clean_handle(value: str | None) -> str:
    if not value:
        return ""
    h = value.strip().split("?")[0].rstrip("/")
    h = h.rsplit("/", 1)[-1] if "/" in h else h
    return h.lstrip("@").strip()
