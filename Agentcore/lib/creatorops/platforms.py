"""Platform identities and public search pages for the creator-search agent."""

import re
from urllib.parse import quote

# Key, aliases, public site, search route. Empty routes require site-native search.
SITES = {
    "tiktok": ("TikTok", "tiktok.com", "/search/user?q={}"),
    "instagram": ("Instagram|ig|ins", "instagram.com", "/explore/search/keyword/?q={}"),
    "youtube": ("YouTube|油管", "youtube.com", "/results?search_query={}"),
    "x": ("X|twitter|推特", "x.com", "/search?f=user&q={}"),
    "facebook": ("Facebook|脸书|fb", "facebook.com", "/search/pages/?q={}"),
    "linkedin": (
        "LinkedIn|领英",
        "linkedin.com",
        "/search/results/people/?keywords={}",
    ),
    "reddit": ("Reddit", "reddit.com", "/search/?type=users&q={}"),
    "pinterest": ("Pinterest", "pinterest.com", "/search/users/?q={}"),
    "twitch": ("Twitch", "twitch.tv", "/search?term={}"),
    "douyin": ("抖音|douyin", "douyin.com", "/search/{}?type=user"),
    "xiaohongshu": (
        "小红书|xiaohongshu|xhs|rednote",
        "xiaohongshu.com",
        "/search_result?keyword={}",
    ),
    "bilibili": ("B站|bilibili|哔哩哔哩", "search.bilibili.com", "/upuser?keyword={}"),
    "kuaishou": ("快手|kuaishou", "kuaishou.com", "/search/search?searchKey={}"),
    "weibo": ("微博|weibo", "s.weibo.com", "/user?q={}"),
    "wechat_mp": (
        "微信公众号|公众号|wechat_mp",
        "weixin.sogou.com",
        "/weixin?type=1&query={}",
    ),
    "wechat_channels": (
        "微信视频号|视频号|wechat_channels",
        "channels.weixin.qq.com",
        "",
    ),
    "zhihu": ("知乎|zhihu", "zhihu.com", "/search?type=people&q={}"),
    "xigua": ("西瓜视频|西瓜|xigua", "ixigua.com", "/search/{}"),
}
ALIASES = {
    term.lower(): key
    for key, (aliases, _, _) in SITES.items()
    for term in aliases.split("|")
}
REGIONS = {"国内": list(SITES)[9:], "海外": list(SITES)[:9]}


def targets(brief):
    words = brief.lower()
    if any(t in words for t in ("全平台", "所有平台", "各个平台", "all platforms")):
        return list(SITES)
    explicit = [
        key
        for term, key in ALIASES.items()
        if term.isascii()
        and re.search(r"(?<![a-z0-9])" + re.escape(term) + r"(?![a-z0-9])", words)
    ]
    explicit += [
        key for term, key in ALIASES.items() if not term.isascii() and term in words
    ]
    if explicit:
        return list(dict.fromkeys(explicit))
    return [k for area, keys in REGIONS.items() if area in words for k in keys]


def platform_for_host(host):
    host = host.lower().removeprefix("www.")
    if host in ("twitter.com", "mobile.twitter.com"):
        return "x"
    if host == "mp.weixin.qq.com":
        return "wechat_mp"
    for key, (_, site, _) in SITES.items():
        domain = {"bilibili": "bilibili.com", "weibo": "weibo.com"}.get(key, site)
        if host == domain or host.endswith("." + domain):
            return key
    return host


def routes(keys, keyword, enabled):
    term = keyword.strip()
    if not term or len(term) > 100 or not term.isprintable():
        raise ValueError("请提供公开关键词")
    result = []
    for key in dict.fromkeys(keys):
        if key not in SITES:
            raise ValueError("未知平台")
        aliases, site, route = SITES[key]
        result.append(
            dict(
                platform=key,
                name=aliases.split("|")[0],
                managed=key in enabled,
                browser="https://"
                + site
                + (route.format(quote(term, safe="")) if route else "/"),
                native_search=not route,
            )
        )
    return result


def plan_search(brief, keyword, requested=None, limit=5):
    """Read local candidates first. Do not send anything to an external service."""
    from contextlib import closing
    from . import index
    from .providers import kuplo

    keys = requested or targets(brief)
    if not keys:
        keys = (
            ["xiaohongshu", "douyin", "bilibili"]
            if re.search("[一-龥]", keyword)
            else ["tiktok", "instagram", "youtube"]
        )
    plan = routes(keys, keyword, kuplo.enabled())
    if index.db_path().is_file():
        with closing(index.connect()) as conn:
            for route in plan:
                matches = index.query_creators(
                    conn,
                    q=keyword,
                    platform=route["platform"],
                    limit=min(10, max(1, limit)),
                )
                route["cached"] = [
                    {
                        k: r.get(k)
                        for k in (
                            "id",
                            "platform",
                            "url",
                            "handle",
                            "name",
                            "followers",
                            "location",
                            "updated_at",
                        )
                    }
                    for r in matches
                    if r.get("url") and r.get("source") != "seed"
                ]
    return plan


def dispatch(plan, keyword, filters, operation, run):
    """Submit allowed account searches, keeping one stable job per platform and task."""
    import json
    import uuid

    for route in plan:
        if not route["managed"]:
            route["next"] = "youtube" if route["platform"] == "youtube" else "browser"
            continue
        platform = route["platform"]
        payload = dict(
            provider="kuplo",
            mode="accounts",
            query=keyword,
            platform=platform,
            **{
                k: filters[k]
                for k in ("min_followers", "max_followers", "location")
                if filters.get(k)
            },
        )
        fingerprint = json.dumps([operation, payload], sort_keys=True)
        payload["id"] = str(uuid.uuid5(uuid.NAMESPACE_URL, fingerprint))
        try:
            job = run("research", payload)
            if job.get("id") != payload["id"]:
                raise ValueError("Unexpected task id")
            route.update(next="research-status", job=job["id"], status=job["status"])
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            route.update(
                next="browser",
                message="内置查询未确认，先检查任务，勿重复提交",
                job=payload["id"],
            )
    return plan
