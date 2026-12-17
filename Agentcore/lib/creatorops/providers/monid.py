"""Allowlisted Monid reads. All prices are integer micro-dollars internally."""

import json
import time
import urllib.error
import urllib.request
from decimal import Decimal

from .tiktok_data import NoRedirect, parse as parse

ROOT = "/api/v1/tiktok/app/v3/fetch_"
PATHS = {
    "accounts": ROOT + "user_search_result",
    "viral": ROOT + "video_search_result",
    "posts": ROOT + "user_post_videos",
    "instagram": "/api/v1/instagram/v1/fetch_user_info_by_username",
}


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
