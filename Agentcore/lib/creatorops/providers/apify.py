"""Apify BYO-key provider (paid, optional). Uses run-sync-get-dataset-items."""

from __future__ import annotations

import json
import os
from typing import Any, Dict, List

from .base import Provider, ProviderUnavailable, creator, fetch, parse_count

DEFAULT_ACTOR = "apify~instagram-scraper"


class ApifyProvider(Provider):
    name = "apify"
    kind = "byok"
    platform = "instagram"

    def available(self) -> bool:
        return bool(os.environ.get("APIFY_TOKEN"))

    def search(self, plan: Dict[str, Any], limit: int) -> List[Dict[str, Any]]:
        token = getattr(self, "personal_key", None) or os.environ.get("APIFY_TOKEN")
        if not token:
            raise ProviderUnavailable("apify: APIFY_TOKEN not set")
        actor = os.environ.get("APIFY_ACTOR", DEFAULT_ACTOR)
        query = " ".join(plan.get("keywords") or []) or plan.get("niche") or "creator"
        payload = {
            "search": query,
            "searchType": "user",
            "searchLimit": limit,
            "resultsType": "details",
            "resultsLimit": limit,
        }
        url = f"https://api.apify.com/v2/acts/{actor}/run-sync-get-dataset-items"
        try:
            items = json.loads(fetch(url, data=json.dumps(payload).encode(),
                                     headers={"Content-Type": "application/json", "Authorization": "Bearer "+token}, timeout=120).decode())
        except Exception as exc:
            raise ProviderUnavailable("Apify 查询失败，请检查凭证和用量") from None
        out = []
        for row in items if isinstance(items, list) else items.get("items", []):
            handle = row.get("username") or row.get("ownerUsername")
            if not handle:
                continue
            out.append(creator(
                handle, platform="instagram", name=row.get("fullName") or handle,
                url=f"https://www.instagram.com/{handle}/", bio=row.get("biography") or "",
                followers=parse_count(str(row.get("followersCount") or "")),
                posts=parse_count(str(row.get("postsCount") or "")),
                email=row.get("businessEmail") or row.get("email"),
                location=row.get("cityName") or plan.get("location"), niche=plan.get("niche"),
                source="apify", confidence=0.85, sources=[{"kind": "apify", "url": url.split("?")[0]}],
            ))
        return out[:limit]
