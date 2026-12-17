"""Only a revocable user credential is provisioned on the desktop."""

import json
import os
import re
import stat
import subprocess
import sys
from pathlib import Path
from .social import PILOT, SEARCH
import urllib.error
import urllib.request
from urllib.parse import urlsplit

from .. import index
from .tiktok_data import NoRedirect


LOCAL = Path.home() / "Library/Application Support/Kuplo/Discovery/local.py"


def enabled():
    access = config()
    if not access:
        return set()
    if access[0] == "local":
        return PILOT
    try:
        platforms = json.loads(
            (index.home() / "discovery-access.json").read_text()
        ).get("platforms", list(PILOT))
        return {"tiktok", *SEARCH}.intersection(platforms)
    except (OSError, ValueError, TypeError, AttributeError):
        return set()


def config():
    path = index.home() / "discovery-access.json"
    try:
        info = path.lstat()
        if (
            not stat.S_ISREG(info.st_mode)
            or info.st_uid != os.getuid()
            or info.st_mode & 0o077
        ):
            return None
        data = json.loads(path.read_text())
        if (
            data["origin"] == "local"
            and LOCAL.is_file()
            and re.fullmatch("[a-zA-Z0-9_-]{40,128}", data["token"])
        ):
            return "local", data["token"]
        url = urlsplit(data["origin"])
        if (
            url.scheme != "https"
            or not url.hostname
            or url.username is not None
            or url.path not in ("", "/")
            or url.query
            or url.fragment
            or not re.fullmatch("[a-zA-Z0-9_-]{40,128}", data["token"])
        ):
            return None
        return data["origin"].rstrip("/"), data["token"]
    except (OSError, ValueError, TypeError, KeyError, AttributeError):
        return None


def lookup(access, job, step, mode, params):
    origin, token = access
    body = dict(
        job=job.replace("-", ""),
        step=step,
        mode=mode,
        term=params["sec_user_id" if mode == "posts" else "keyword"],
    )
    if origin == "local":
        try:
            result = subprocess.run(
                [sys.executable, "-I", str(LOCAL)],
                input=json.dumps(dict(token=token, body=body)),
                env={},
                capture_output=True,
                text=True,
                timeout=25,
                check=True,
            )
            code, response = json.loads(result.stdout)
        except (subprocess.SubprocessError, ValueError, OSError):
            raise ValueError("本机找人服务暂不可用") from None
        if code != 200:
            raise ValueError(
                {
                    403: "该接口不支持免费额度，请使用浏览器核实",
                    429: "今日找人额度已用完",
                    409: "重复查询已停止",
                }.get(code, "找人服务暂不可用")
            )
        return response["rows"]
    req = urllib.request.Request(
        origin + "/v1/discover",
        json.dumps(body).encode(),
        {"Authorization": "Bearer " + token, "Content-Type": "application/json"},
    )
    try:
        with urllib.request.build_opener(NoRedirect).open(req, timeout=25) as res:
            rows = json.loads(res.read(2_000_000))["rows"]
            if not isinstance(rows, list) or len(rows) > 20:
                raise ValueError
            return rows
    except urllib.error.HTTPError as exc:
        raise ValueError(
            {
                401: "找人授权失效",
                403: "该平台未开通，请使用浏览器查询",
                409: "已提交过这一步，未重复查询",
                429: "今日找人额度已用完",
            }.get(exc.code, "找人服务暂不可用")
        ) from None
    except (OSError, ValueError, TypeError, KeyError):
        raise ValueError("找人服务连接异常，未自动重试") from None
