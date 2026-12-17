"""Shared decoding for public social profiles and videos."""

import re
import urllib.request


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def number(value):
    return int(value) if str(value).isdigit() and len(str(value)) < 19 else None


def parse(mode, output, source="monid"):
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
                source=source,
                sources=[dict(kind=source, url=url)],
            )
            if mode == "viral":
                row["video"] = url + "/video/" + pid
        rows.append(row)
    if items and not rows:
        raise ValueError("数据缺少可核验的账号或播放指标")
    return rows[:100]
