"""Fixed vendor endpoints shared by personal and managed search."""
import json
from urllib.parse import urlencode
from urllib.request import Request, build_opener
from .social import SEARCH, POST, decode
from .tiktok_data import NoRedirect, parse

ENDPOINTS = {
    "accounts": "user_search_result",
    "viral": "video_search_result",
    "posts": "user_post_videos_v2",
}


def fetch(mode, term, key, opener=build_opener):
    if mode in SEARCH:
        path, param, filters = SEARCH[mode]
        params = {param: term, **filters}
        return decode(mode, get_data(path, params, mode in POST, key, opener))
    params = {"sec_user_id" if mode == "posts" else "keyword": term, "count": 20}
    if mode == "viral":
        params["publish_time"] = 30
    data = get_data("tiktok/app/v3/fetch_" + ENDPOINTS[mode], params, False, key, opener)
    return parse(mode, data, source="tikhub")[:20]


def get_data(path, params, post, key, opener):
    url = "https://api.tikhub.io/api/v1/" + path
    req = Request(
        url if post else url + "?" + urlencode(params),
        data=json.dumps(params).encode() if post else None,
        headers={
            "Content-Type": "application/json",
            "User-Agent": "Kuplo-Discovery/0.2.34",
            "Authorization": "Bearer " + key,
        },
    )
    with opener(NoRedirect).open(req, timeout=15) as response:
        return json.loads(response.read(16_000_000))
