"""Seed provider: curated, clearly-labelled demo creators that always work."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any, Dict, List

from .base import Provider

DATA = Path(os.environ.get("CREATOROPS_TEST_CREATORS") or Path(__file__).with_name("seed_creators.json"))


class SeedProvider(Provider):
    name = "seed"
    kind = "free"
    platform = "mixed"

    def search(self, plan: Dict[str, Any], limit: int) -> List[Dict[str, Any]]:
        rows = json.loads(DATA.read_text(encoding="utf-8"))
        platform = plan.get("platform")
        location = (plan.get("location") or "").lower()
        niche = (plan.get("niche") or "").lower()
        lo, hi = plan.get("min_followers") or 0, plan.get("max_followers") or 10**9
        def pack(row):
            out = dict(row)
            out["source"] = "seed"
            out["url"] = out.get("url") or _profile_url(out["platform"], out["handle"])
            out["sources"] = [{"kind": "seed", "url": out["url"]}]
            return out

        picked = []
        for r in rows:
            if platform and r["platform"] != platform:
                continue
            if niche and niche not in (r.get("niche") or ""):
                continue
            if location and location not in (r.get("location") or "").lower():
                continue
            if not (lo <= (r.get("followers") or 0) <= hi):
                continue
            picked.append(pack(r))
        if not picked:  # never leave a demo empty-handed
            picked = [pack(r) for r in rows[:limit]]
        return picked[:limit]


def _profile_url(platform: str, handle: str) -> str:
    if platform == "instagram":
        return f"https://www.instagram.com/{handle}/"
    if platform == "tiktok":
        return f"https://www.tiktok.com/@{handle}"
    if platform == "youtube":
        return f"https://www.youtube.com/@{handle}"
    return f"https://example.com/{handle}"
