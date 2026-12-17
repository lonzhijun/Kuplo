"""TikHub search allowlist. No user-controlled URL or arbitrary query parameters."""

import re
from html import unescape

# path, keyword parameter, fixed filters
SEARCH = {
    "instagram": ("instagram/v3/search_users", "query", {}),
    "douyin": ("douyin/search/fetch_user_search_v2", "keyword", {"cursor": 0}),
    "xiaohongshu": ("xiaohongshu/app_v2/search_users", "keyword", {}),
    "bilibili": (
        "bilibili/app/fetch_search_by_type",
        "keyword",
        {"search_type": "user"},
    ),
    "weibo": ("weibo/web_v2/fetch_user_search", "query", {}),
    "kuaishou": ("kuaishou/app/search_user_v2", "keyword", {}),
    "zhihu": ("zhihu/web/fetch_user_search_v3", "keyword", {}),
    "xigua": ("xigua/app/v2/search_video", "keyword", {}),
    "wechat_mp": (
        "wechat_search/v2/fetch_search",
        "keyword",
        {"business_type": "account", "need_format": True},
    ),
    "wechat_channels": (
        "wechat_search/v2/fetch_search",
        "keyword",
        {"business_type": "account", "need_format": True},
    ),
    "x": (
        "twitter/web_v2/fetch_search_timeline",
        "keyword",
        {"search_type": "People", "need_format": "true"},
    ),
    "reddit": (
        "reddit/app/fetch_dynamic_search",
        "query",
        {"search_type": "people", "need_format": "true"},
    ),
    "youtube": ("youtube/web_v2/search_channels", "keyword", {"need_format": "true"}),
}
POST = {"douyin", "wechat_mp", "wechat_channels"}
# Only endpoints eligible for promotional credit at enrollment.
PILOT = {"tiktok", "douyin", "zhihu", "xigua"}
URLS = {
    "instagram": ("https://www.instagram.com/", "username"),
    "douyin": ("https://www.douyin.com/user/", "sec_uid"),
    "xiaohongshu": ("https://www.xiaohongshu.com/user/profile/", "user_id userId id"),
    "bilibili": ("https://space.bilibili.com/", "mid uid"),
    "weibo": ("https://weibo.com/u/", "uid idstr id"),
    "kuaishou": ("https://www.kuaishou.com/profile/", "user_id userId user_id_str"),
    "zhihu": ("https://www.zhihu.com/people/", "url_token"),
    "xigua": ("https://www.ixigua.com/home/", "user_id"),
    "x": ("https://x.com/", "screen_name username"),
    "reddit": ("https://www.reddit.com/user/", "username name"),
    "youtube": ("https://www.youtube.com/channel/", "channel_id channelId"),
}


def field(obj, names):
    for k in names.split():
        value = obj.get(k)
        if (
            isinstance(value, (str, int))
            and not isinstance(value, bool)
            and str(value).strip()
        ):
            return unescape(re.sub("<[^>]+>", "", str(value))).strip()[:512]
    return ""


def items(data):
    for _ in range(5):
        if isinstance(data, list):
            return data
        if not isinstance(data, dict):
            break
        data = next(
            (
                data[k]
                for k in (
                    "user_list",
                    "users",
                    "items",
                    "list",
                    "channels",
                    "results",
                    "result",
                    "people",
                    "feeds",
                    "data",
                )
                if isinstance(data.get(k), (dict, list))
            ),
            None,
        )
    raise ValueError("无法识别平台返回的列表")


def decode(platform, body):
    if str(body.get("code", 200)) not in ("0", "200"):
        raise ValueError("平台请求失败")
    records = items(body.get("data", body))
    rows = {}
    for item in records[:100]:
        if not isinstance(item, dict):
            continue
        if platform.startswith("wechat_"):
            kind = field(item, "accTypeName")
            if kind not in (
                ("视频号",)
                if platform == "wechat_channels"
                else ("公众号", "服务号", "订阅号")
            ):
                continue
            user = item.get("jumpInfo") or {}
            if not isinstance(user, dict):
                continue
            handle = field(user, "userName username")
            name = field(user, "nickName") or field(item, "title")
            url = ""
        else:
            user = item
            for layer in (
                "data",
                "object",
                "user_info",
                "userInfo",
                "user",
                "author",
                "legacy",
            ):
                if isinstance(user.get(layer), dict):
                    user = user[layer]
            prefix, keys = URLS[platform]
            uid = field(user, keys)
            if not re.fullmatch(r"[a-zA-Z0-9_-][a-zA-Z0-9._-]{0,180}", uid):
                uid = ""
            url = prefix + uid if uid else ""
            handle = (
                field(
                    user,
                    {
                        "douyin": "unique_id user_id",
                        "youtube": "handle",
                        "xiaohongshu": "red_id redId",
                    }.get(platform, ""),
                ).lstrip("@")
                or uid
            )
            name = field(
                user,
                "nickname nick_name nickName name uname screen_name user_name userName title",
            )
        if not handle or len(handle) > 192 or not handle.isprintable():
            continue
        followers = field(
            user,
            "follower_count fans_cnt followers_count fans fansCount fan_count followerCount subscriber_count",
        )
        rows[handle] = dict(
            platform=platform,
            handle=handle,
            url=url,
            name=name or handle,
            followers=int(followers)
            if re.fullmatch("[0-9]{1,15}", followers)
            else None,
            bio=field(user, "signature desc biography description sign headline"),
            location=field(user, "city_name city"),
            source="tikhub",
            sources=[dict(kind="tikhub", url=url)] if url else [],
        )
        if len(rows) >= 20:
            break
    if records and not rows:
        raise ValueError("未找到可核验的账号标识")
    return list(rows.values())
