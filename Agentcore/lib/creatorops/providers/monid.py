"""Allowlisted Monid reads. All prices are integer micro-dollars internally."""

import json
import re
import time
import urllib.error
import urllib.request
from decimal import Decimal

ROOT = "/api/v1/tiktok/app/v3/fetch_"
PATHS = {
    "accounts": ROOT + "user_search_result",
    "viral": ROOT + "video_search_result",
    "posts": ROOT + "user_post_videos",
    "instagram": "/api/v1/instagram/v1/fetch_user_info_by_username",
}


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def request(key, path, body=None, token=None):
    headers = {"Authorization": "Bearer " + key, "Content-Type": "application/json"}
    if token:
        headers["Idempotency-Key"] = token
    req = urllib.request.Request(
        "https://api.monid.ai/v1" + path,
        json.dumps(body).encode() if body is not None else None,
        headers,
    )
    for attempt in range(2):
        try:
            with urllib.request.build_opener(NoRedirect).open(req, timeout=20) as res:
                return json.loads(res.read(16000000))
        except urllib.error.HTTPError as exc:
            wait = exc.headers.get("Retry-After", "2")
            if exc.code == 429 and not attempt and wait.isdigit() and int(wait) <= 5:
                time.sleep(int(wait))
                continue
            raise ValueError(
                {
                    401: "Monid 密钥无效",
                    402: "Monid 余额不足",
                    403: "Monid 权限不足",
                    429: "Monid 请求过于频繁",
                }.get(exc.code, f"Monid 请求失败（{exc.code}）")
            ) from None
        except (OSError, ValueError):
            raise ValueError("Monid 网络或响应异常，请核对账单") from None


def inspect_price(key, mode, send=request):
    spec = dict(provider="tikhub", endpoint=PATHS[mode])
    info = send(key, "/inspect", spec)
    if (
        info.get("provider", "tikhub") != "tikhub"
        or info.get("endpoint", PATHS[mode]) != PATHS[mode]
    ):
        raise ValueError("Monid 接口身份不匹配")
    price = info.get("price") or {}
    amount = price.get("amount") or {}
    if (
        price.get("type") != "PER_CALL"
        or amount.get("currency") != "USD"
        or price.get("flatFee")
        or info.get("deprecation")
        or info.get("method", "GET") != "GET"
    ):
        raise ValueError("接口已变更或无法确认按次报价")
    value = Decimal(str(amount.get("value", -1))) * 1000000
    if not value.is_finite() or value < 0 or int(value) != value:
        raise ValueError("报价无效")
    return spec, int(value)


def number(value):
    return int(value) if str(value).isdigit() and len(str(value)) < 19 else None


def parse(mode, output):
    if not isinstance(output, dict) or output.get("code", 200) not in (0, 200, "200"):
        raise ValueError("上游未返回有效数据")
    data = output.get("data", output)
    if mode == "instagram":
        for field in ("data", "user"):
            data = data.get(field, data)
        items = [data]
    elif isinstance(data, list):
        items = data
    else:
        items = next(
            (
                data[k]
                for k in (
                    "aweme_list",
                    "user_list",
                    "data",
                    "users",
                    "items",
                    "search_user_list",
                )
                if isinstance(data.get(k), list)
            ),
            None,
        )
    if not isinstance(items, list):
        raise ValueError("无法识别作品或账号列表")
    rows = []
    for item in items:
        post = item.get("aweme_info") or item.get("aweme") or item
        row = {}
        if mode in ("viral", "posts"):
            views = number((post.get("statistics") or {}).get("play_count"))
            date = number(post.get("create_time"))
            pid = str(post.get("aweme_id", ""))
            if views is None or not date or not pid.isdigit():
                continue
            row.update(views=views, date=date, pid=pid)
        if mode != "posts":
            user = (
                post.get("author") or item.get("user_info") or item.get("user") or item
            )
            handle = user.get("unique_id") or user.get("username") or ""
            if not re.fullmatch(r"[a-zA-Z0-9_.]{1,64}", handle):
                continue
            ig = mode == "instagram"
            url = (
                "https://www.instagram.com/" if ig else "https://www.tiktok.com/@"
            ) + handle
            row.update(
                platform="instagram" if ig else "tiktok",
                handle=handle,
                url=url,
                name=user.get("nickname") or user.get("full_name") or handle,
                followers=number(
                    user.get(
                        "follower_count",
                        (user.get("edge_followed_by") or {}).get("count"),
                    )
                ),
                bio=user.get("signature") or user.get("biography") or "",
                posts=number(user.get("aweme_count", user.get("media_count"))),
                location=user.get("city_name") or user.get("city") or "",
                sec=user.get("sec_uid"),
                source="monid",
                sources=[dict(kind="monid", url=url)],
            )
            if mode == "viral":
                row["video"] = url + "/video/" + pid
        rows.append(row)
    if items and not rows:
        raise ValueError("数据缺少可核验的账号或播放指标")
    return rows[:100]
