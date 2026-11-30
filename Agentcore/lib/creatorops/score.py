"""Explainable, deliberately simple match score (0-100)."""

from __future__ import annotations

from typing import Any, Dict, Tuple


def score_creator(c: Dict[str, Any], plan: Dict[str, Any]) -> Tuple[float, Dict[str, float]]:
    text = " ".join(str(c.get(k) or "") for k in ("name", "handle", "bio", "niche", "location")).lower()
    keyword_hits = sum(1 for k in (plan.get("keywords") or []) if k and k.lower() in text)
    keyword = min(1.0, keyword_hits / 2) if plan.get("keywords") else 0.5

    followers = c.get("followers") or 0
    lo, hi = plan.get("min_followers") or 0, plan.get("max_followers") or 0
    if lo and hi:
        fit = 1.0 if lo <= followers <= hi else max(0.0, 1 - abs(followers - min(max(followers, lo), hi)) / max(hi, 1))
    elif hi:
        fit = 1.0 if followers <= hi else max(0.0, 1 - (followers - hi) / max(hi, 1))
    elif lo:
        fit = 1.0 if followers >= lo else followers / max(lo, 1)
    else:
        fit = 1.0 if followers >= 1000 else 0.5

    eng = c.get("engagement")
    engagement = min(1.0, float(eng) / 6.0) if eng else 0.35
    email = 1.0 if c.get("email") else 0.0
    confidence = float(c.get("confidence") or 0.3)

    parts = {
        "keywords": keyword * 30,
        "followers": fit * 25,
        "engagement": engagement * 20,
        "email": email * 15,
        "confidence": confidence * 10,
    }
    total = round(sum(parts.values()), 1)
    return total, {k: round(v, 1) for k, v in parts.items()}
