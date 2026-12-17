"""Modash discovery using a personal API plan."""

from __future__ import annotations

import json
import os
from typing import Any, Dict, List

from .base import Provider, ProviderUnavailable, creator, fetch, parse_count


class ModashProvider(Provider):
    name = "modash"
    kind = "byok"
    platform = "instagram"

    def available(self) -> bool:
        return bool(os.environ.get("MODASH_API_KEY") and os.environ.get("MODASH_API_URL"))

    def search(self, plan: Dict[str, Any], limit: int) -> List[Dict[str, Any]]:
        personal = getattr(self, "personal_key", None)
        key = personal or os.environ.get("MODASH_API_KEY")
        base = "https://api.modash.io/v1" if personal else os.environ.get("MODASH_API_URL")
        if not key or not base:
            raise ProviderUnavailable("modash: set MODASH_API_KEY and MODASH_API_URL")
        path = "/discovery/search" if personal else os.environ.get("MODASH_API_PATH", "/discovery/search")
        payload = {
            "query": " ".join(plan.get("keywords") or []) or plan.get("brief", ""),
            "platforms": [plan.get("platform")] if plan.get("platform") else ["instagram", "tiktok", "youtube"],
            "limit": limit,
        }
        if plan.get("min_followers") or plan.get("max_followers"):
            payload["followers"] = {"min": plan.get("min_followers") or 0,
                                     "max": plan.get("max_followers") or 10**9}
        if plan.get("location"):
            payload["locations"] = [plan["location"]]
        if personal:
            tags=plan.get("keywords") or [plan.get("niche") or plan.get("brief","")]
            payload=dict(page=0,limit=min(15,limit),sort=dict(field="followers",direction="desc"),
                         filter=dict(influencer=dict(relevance=["#"+t.strip().lstrip("#") for t in tags if t.strip()])))
        try:
            data = json.loads(fetch(base.rstrip("/") + path, data=json.dumps(payload).encode(),
                                    headers={"Content-Type": "application/json", "Authorization": f"Bearer {key}"},
                                    timeout=90).decode())
        except Exception as exc:
            raise ProviderUnavailable("Modash 查询失败，请检查凭证和 API 套餐") from None
        rows = data.get("influencers") or data.get("results") or data.get("creators") or data.get("data") or []
        out = []
        for row in rows:
            if not isinstance(row,dict):
                continue
            if isinstance(row.get("profile"),dict):
                row={**row,**row["profile"]}
            handle = row.get("username") or row.get("handle")
            if not handle:
                continue
            out.append(creator(
                handle, platform=(row.get("platform") or "instagram").lower(),
                name=row.get("fullName") or row.get("name") or handle,
                url=row.get("url") or f"https://www.instagram.com/{handle}/",
                bio=row.get("bio") or row.get("description") or "",
                followers=parse_count(str(row.get("followers") or "")),
                posts=parse_count(str(row.get("posts") or "")),
                engagement=row.get("engagementRate") or row.get("engagement"),
                email=row.get("email") or row.get("businessEmail"),
                location=row.get("location") or plan.get("location"),
                niche=row.get("niche") or plan.get("niche"),
                source="modash", confidence=0.9, sources=[{"kind": "modash", "url": base}],
            ))
        return out[:limit]
