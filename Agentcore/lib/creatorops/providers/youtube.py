"""YouTube provider: public search page, no API key, channel results only."""

from __future__ import annotations

import json
from concurrent.futures import ThreadPoolExecutor
import html as html_lib
import re
import urllib.parse
from typing import Any, Dict, List

from .base import Provider, ProviderUnavailable, clean_handle, creator, fetch, parse_count

UA = ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/120.0 Safari/537.36")
CHANNEL_FILTER = "EgIQAg%3D%3D"
HEADERS = {"User-Agent": UA, "Accept-Language": "en"}


class YouTubeProvider(Provider):
    name = "youtube"
    kind = "free"
    platform = "youtube"

    def available(self) -> bool:
        return True

    def search(self, plan: Dict[str, Any], limit: int) -> List[Dict[str, Any]]:
        query = plan.get("youtube_query") or _query(plan)
        url = "https://www.youtube.com/results?search_query=" + urllib.parse.quote_plus(query) + "&sp=" + CHANNEL_FILTER
        data = _initial(_html(url, 25), strict=True)
        channels: List[Dict[str, Any]] = []
        _walk(data, lambda node: channels.append(node["channelRenderer"]) if node.get("channelRenderer") else None)
        results = [_from_channel(ch, url) for ch in channels[:40]]
        results = [row for row in results if row]
        minimum, maximum = plan.get("min_followers") or 1000, plan.get("max_followers") or float("inf")
        qualified = [row for row in results if row.get("followers") is not None and minimum <= row["followers"] <= maximum]
        if len(qualified) < limit:
            extra = _initial(_html_optional("https://www.youtube.com/results?search_query=" + urllib.parse.quote_plus(query), 25))
            for row in _from_videos(extra, 10) if extra else []:
                if row.get("followers") is not None and minimum <= row["followers"] <= maximum and all(item["handle"] != row["handle"] for item in qualified):
                    qualified.append(row)
        qualified.sort(key=lambda row: row["followers"], reverse=True)
        return qualified[:limit]


def _html(url: str, timeout: int) -> str:
    try:
        return fetch(url, headers=HEADERS, timeout=timeout).decode("utf-8", "ignore")
    except Exception as exc:
        raise ProviderUnavailable(f"youtube: {exc}") from exc


def _html_optional(url: str, timeout: int) -> str | None:
    try:
        return fetch(url, headers=HEADERS, timeout=timeout).decode("utf-8", "ignore")
    except Exception:
        return None


def _initial(page: str | None, strict: bool = False) -> Any:
    match = re.search(r"var ytInitialData = (\{.*?\});</script>", page or "", re.S)
    if not match:
        if strict:
            raise ProviderUnavailable("youtube: no ytInitialData")
        return None
    try:
        return json.loads(match.group(1))
    except Exception:
        if strict:
            raise
        return None


def _walk(node: Any, visit) -> None:
    if isinstance(node, dict):
        visit(node)
        for value in node.values():
            _walk(value, visit)
    elif isinstance(node, list):
        for value in node:
            _walk(value, visit)


def _text(node: Any) -> str:
    if not isinstance(node, dict):
        return ""
    if isinstance(node.get("simpleText"), str):
        return node["simpleText"]
    runs = node.get("runs")
    return "".join(str(run.get("text", "")) for run in runs) if isinstance(runs, list) else ""


def _query(plan: Dict[str, Any]) -> str:
    parts = [*(plan.get("keywords") or [])]
    for key in ("niche", "location"):
        if plan.get(key):
            parts.append(plan[key])
    return " ".join(dict.fromkeys(part for part in parts if part))


def _from_channel(ch: Dict[str, Any], source_url: str) -> Dict[str, Any] | None:
    path = (ch.get("navigationEndpoint", {}).get("browseEndpoint", {}) or {}).get("canonicalBaseUrl") or ""
    handle = clean_handle(path)
    if not handle:
        return None
    labels = [_text(ch.get("subscriberCountText")), _text(ch.get("videoCountText"))]
    subs = next((parse_count(label) for label in labels if re.search(r"subscribers?|订阅", label, re.I)), None)
    title = _text(ch.get("title")) or _text(ch.get("channelName"))
    return creator(handle, platform="youtube", name=title or handle,
                   url="https://www.youtube.com" + (path if path.startswith("/") else "/@" + handle),
                   bio=_text(ch.get("descriptionSnippet"))[:300], followers=subs,
                   source="youtube", confidence=0.55, sources=[{"kind": "youtube", "url": source_url}])


def _from_videos(data: Any, want: int) -> List[Dict[str, Any]]:
    owners: List[Dict[str, str]] = []

    def visit(node: Dict[str, Any]) -> None:
        video = node.get("videoRenderer")
        if not video:
            return
        runs = (video.get("ownerText") or {}).get("runs") or []
        if not runs:
            return
        run = runs[0]
        path = (((run.get("navigationEndpoint") or {}).get("browseEndpoint") or {}).get("canonicalBaseUrl") or "")
        handle = clean_handle(path)
        if handle and all(owner["handle"] != handle for owner in owners):
            owners.append({"handle": handle, "name": run.get("text") or handle})

    _walk(data, visit)
    out: List[Dict[str, Any]] = []
    with ThreadPoolExecutor(max_workers=4) as pool:
        for enriched in pool.map(lambda owner: _enrich(owner["handle"]), owners[:max(0, min(want, 10))]):
            if enriched:
                out.append(enriched)
    return out


def _enrich(handle: str) -> Dict[str, Any] | None:
    url = "https://www.youtube.com/@" + handle
    page = _html_optional(url, 12)
    if not page:
        return None
    subs = re.search(r'"subscriberCountText":\{"simpleText":"([^"]+)"', page) or re.search(r'"content":"([\d.,]+[KMB]? subscribers)"', page)
    desc = re.search(r'"description":"(.*?)","', page)
    name = re.search(r'<meta property="og:title" content="([^"]+)"', page)
    bio = html_lib.unescape((desc.group(1)[:300] if desc else "").replace("\\n", " "))
    return creator(handle, platform="youtube", name=html_lib.unescape(name.group(1)) if name else handle,
                   url=url, bio=bio, followers=parse_count(subs.group(1)) if subs else None,
                   source="youtube", confidence=0.5, sources=[{"kind": "youtube", "url": url}])
