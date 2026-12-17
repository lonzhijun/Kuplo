"""Run a plan through providers, merge duplicates, score and persist."""

from __future__ import annotations

from typing import Any, Dict, List

from . import index
from .plan import plan_brief
from .providers import DEFAULT_PROVIDERS, registry
from .providers.base import ProviderUnavailable
from .score import score_creator

CONFIDENCE = {"modash": 0.9, "apify": 0.85, "youtube": 0.55, "browser": 0.45, "seed": 0.35}


def search(brief: str, limit: int = 12, providers: List[str] | None = None,
           platform: str = "", llm: bool = False, store: bool = True, source_key=None) -> Dict[str, Any]:
    plan = plan_brief(brief, llm=llm)
    if platform:
        plan["platform"] = platform
    count = max(1, min(limit or plan.get("count") or 12, 50))
    reg = registry()
    if source_key:
        for name in ("apify","modash"):
            if name in (providers or []):
                reg[name].personal_key = source_key(name)
    # browser.search always refuses. The product search button asks for seed and
    # the configured sources explicitly; this default stays the live public sources.
    names = providers or [name for name in DEFAULT_PROVIDERS
                          if reg[name].available() and (not plan.get("platform") or reg[name].platform in {plan["platform"], "mixed"})]
    errors: List[Dict[str, str]] = []
    found: Dict[tuple, Dict[str, Any]] = {}
    if not names:
        errors.append({"provider": "configuration", "error": "目标平台尚无可用数据源，请在连接与设置中启用对应来源"})

    for name in names:
        provider = reg.get(name)
        if provider is None:
            errors.append({"provider": name, "error": "unknown provider"})
            continue
        try:
            for row in provider.search(plan, count) or []:
                _merge(found, row)
        except ProviderUnavailable as exc:
            errors.append({"provider": name, "error": str(exc)})
        except Exception as exc:
            errors.append({"provider": name, "error": f"{type(exc).__name__}: {exc}"})

    results: List[Dict[str, Any]] = []
    unverified = []
    minimum = plan.get("min_followers") or 1000
    maximum = plan.get("max_followers") or float("inf")
    for row in found.values():
        if row.get("followers") is None or not minimum <= row["followers"] <= maximum:
            continue
        value, parts = score_creator(row, plan)
        row["score"] = value
        row["score_parts"] = parts
        row["confidence"] = max(float(row.get("confidence") or 0), CONFIDENCE.get(row.get("source", ""), 0.3))
        missing = []
        if plan.get('platform') and row.get('platform') != plan['platform']:
            continue
        if plan.get('location') and plan['location'].casefold() not in str(row.get('location') or '').casefold():
            missing.append('地区未核实')
        if plan.get('niche') and plan['niche'].casefold() not in str(row.get('niche') or '').casefold():
            missing.append('领域未核实')
        if missing:
            unverified.append({**row, 'verification_needed': missing})
        else:
            results.append(row)
    results.sort(key=lambda r: (r["score"], r.get("followers") or 0), reverse=True)
    results = results[:count]

    project_id = None
    if store:
        conn = index.connect()
        try:
            project_id = index.create_project(conn, brief)
            for row in results:
                row["id"] = index.upsert_creator(conn, row)
            conn.commit()
        finally:
            conn.close()

    return {
        "plan": plan,
        "providers": names,
        "errors": errors,
        "results": results,
        "unverified": unverified[:count],
        "project_id": project_id,
        "stored": bool(store),
    }


def _merge(found: Dict[tuple, Dict[str, Any]], row: Dict[str, Any]) -> None:
    key = ((row.get("platform") or "web").lower(), (row.get("handle") or "").lower().lstrip("@"))
    if not key[1]:
        return
    current = found.get(key)
    if not current:
        found[key] = row
        return
    better = CONFIDENCE.get(row.get("source", ""), 0) >= CONFIDENCE.get(current.get("source", ""), 0)
    for field in ("name", "bio", "followers", "posts", "engagement", "email", "location", "niche", "url"):
        if better and row.get(field) not in (None, ""):
            current[field] = row[field]
    current.setdefault("sources", [])
    current["sources"].extend(row.get("sources") or [])
    if better:
        current["source"] = row.get("source")


def provider_status() -> list[dict]:
    """What this machine can actually use, with a human reason when it cannot."""
    import os
    import shutil

    rows = []
    for name, provider in registry().items():
        if name == "seed":
            rows.append({"name": name, "available": True, "reason": "本地演示数据", "kind": "demo"})
        elif name == "youtube":
            rows.append({"name": name, "available": True, "reason": "公开频道搜索", "kind": "free"})
        elif name == "browser":
            ok=provider.available()
            rows.append({'name':name,'available':ok,'reason':'浏览器就绪，由助手根据实际网页执行' if ok else '请在工作环境中允许使用浏览器','kind':'free','agent_managed':True})
        elif name == "apify":
            ok = bool(os.environ.get("APIFY_TOKEN"))
            rows.append({"name": name, "available": ok,
                         "reason": "Apify token 已配置" if ok else "未配置：需要 APIFY_TOKEN", "kind": "paid"})
        elif name == "modash":
            ok = bool(os.environ.get("MODASH_API_KEY") and os.environ.get("MODASH_API_URL"))
            rows.append({"name": name, "available": ok,
                         "reason": "Modash 已配置" if ok else "未配置：需要 MODASH_API_KEY + MODASH_API_URL", "kind": "paid"})
    from .providers import kuplo
    if kuplo.config():
        rows.append(dict(name="kuplo", available=True, kind="included",
                         reason="多平台找人", platforms=sorted(kuplo.enabled()), explicit_only=True))
    rows.append(dict(name="monid",available=bool(os.getenv("MONID_API_KEY")),kind="paid",
                     reason="仅在选择 Monid 时按次计费",explicit_only=True))
    return rows
