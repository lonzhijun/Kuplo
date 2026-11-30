"""Turn a natural-language brief into a small, explicit search plan."""

from __future__ import annotations

import json
import os
import re
from pathlib import Path
from typing import Any, Dict, List

from .providers.base import fetch

LOCATIONS = {
    "墨尔本": "Melbourne", "melbourne": "Melbourne", "melb": "Melbourne",
    "悉尼": "Sydney", "sydney": "Sydney",
    "布里斯班": "Brisbane", "brisbane": "Brisbane",
    "洛杉矶": "Los Angeles", "los angeles": "Los Angeles", "la": "Los Angeles",
    "纽约": "New York", "new york": "New York",
    "伦敦": "London", "london": "London",
    "北美": "North America", "north america": "North America",
    "英国": "United Kingdom", "uk": "United Kingdom",
    "澳洲": "Australia", "australia": "Australia",
    "美国": "United States", "usa": "United States",
}

NICHES = {
    "护肤": "skincare", "skincare": "skincare", "skin": "skincare",
    "美妆": "beauty", "beauty": "beauty", "makeup": "beauty",
    "健身": "fitness", "fitness": "fitness", "pilates": "fitness", "yoga": "fitness",
    "美食": "food", "food": "food", "餐饮": "food", "recipe": "food",
    "穿搭": "fashion", "时尚": "fashion", "fashion": "fashion",
    "母婴": "parenting", "parenting": "parenting", "mom": "parenting",
    "科技": "tech", "数码": "tech", "tech": "tech",
    "旅行": "travel", "travel": "travel",
    "生活方式": "lifestyle", "lifestyle": "lifestyle",
}

PLATFORMS = {
    "x":"x", "twitter":"x", "推特":"x", "linkedin":"linkedin", "领英":"linkedin", "facebook":"facebook",
    "instagram": "instagram", "ig": "instagram", "ins": "instagram",
    "tiktok": "tiktok", "抖音": "douyin",
    "youtube": "youtube", "油管": "youtube",
    "小红书": "xiaohongshu", "xiaohongshu": "xiaohongshu",
}


def plan_brief(brief: str, llm: bool = False) -> Dict[str, Any]:
    if llm:
        try:
            return _llm_plan(brief)
        except Exception:
            pass
    return _heuristic(brief)


def _heuristic(brief: str) -> Dict[str, Any]:
    low = brief.lower()
    count_m = re.search(r"(\d+)\s*(位|个|名|人|creators?|influencers?)", brief)
    count = int(count_m.group(1)) if count_m else 12
    count = max(1, min(count, 50))

    def matches(term):
        return bool(re.search(r"(?<![a-z])" + re.escape(term) + r"(?![a-z])", low)) if term.isascii() else term in low
    location = next((v for k, v in LOCATIONS.items() if matches(k)), "")
    niche = next((v for k, v in NICHES.items() if matches(k)), "")
    platform = next((v for k, v in PLATFORMS.items() if matches(k)), "")

    lo, hi = _followers(low)
    keywords: List[str] = []
    for token in re.findall(r"[a-zA-Z][a-zA-Z0-9&.-]{2,24}", brief):
        t = token.lower()
        if t in {"find", "some", "creators", "creator", "influencers", "influencer", "the", "for", "with", "and", "who", "youtube", "instagram", "tiktok", "followers", "subscribers", "channels", "channel"}:
            continue
        if t not in keywords:
            keywords.append(t)
    if niche and niche not in keywords:
        keywords.insert(0, niche)
    query = " ".join(dict.fromkeys([*keywords, niche, location])).strip() or "creator"
    return {
        "brief": brief, "platform": platform, "location": location, "niche": niche,
        "keywords": keywords[:6], "min_followers": lo, "max_followers": hi,
        "count": count, "youtube_query": query,
    }


def _followers(low: str):
    m = re.search(r"(\d+(?:\.\d+)?)\s*([kKwW万]?)\s*(?:[-–—~到至]|to)\s*(\d+(?:\.\d+)?)\s*([kKwW万]?)", low)
    if m:
        return _num(m.group(1), m.group(2)), _num(m.group(3), m.group(4))
    m = re.search(r"(\d+(?:\.\d+)?)\s*([kKwW万])\s*(粉|followers?)", low)
    if m:
        n = _num(m.group(1), m.group(2))
        if "以上" in low or "以上" in low:
            return n, 0
        return n, 0
    return 0, 0


def _num(value: str, unit: str) -> int:
    n = float(value)
    if unit in ("k", "K"):
        n *= 1_000
    elif unit in ("w", "W", "万"):
        n *= 10_000
    return int(n)


def _llm_plan(brief: str) -> Dict[str, Any]:
    key = os.environ.get("DEEPSEEK_API_KEY")
    if not key:
        auth = Path.home() / ".pi/agent/auth.json"
        if auth.exists():
            key = json.loads(auth.read_text()).get("deepseek", {}).get("key")
    if not key:
        raise RuntimeError("no key")
    prompt = (
        "Extract a creator-search plan as JSON with keys: platform (instagram|tiktok|youtube|xiaohongshu or empty), "
        "location (city in English or empty), niche (one of skincare,beauty,fitness,food,fashion,parenting,tech,travel,lifestyle or empty), "
        "keywords (array, max 6), min_followers, max_followers, count, youtube_query. Brief: " + brief
    )
    body = json.dumps({"model": "deepseek-chat", "response_format": {"type": "json_object"},
                       "messages": [{"role": "user", "content": prompt}]}).encode()
    data = json.loads(fetch("https://api.deepseek.com/chat/completions", data=body,
                            headers={"Content-Type": "application/json", "Authorization": f"Bearer {key}"},
                            timeout=30).decode())
    plan = json.loads(data["choices"][0]["message"]["content"])
    plan["brief"] = brief
    plan.setdefault("count", 12)
    plan.setdefault("keywords", [])
    plan.setdefault("youtube_query", " ".join([plan.get("niche") or "", plan.get("location") or "", "creator"]).strip())
    return plan
