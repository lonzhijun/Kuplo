"""Kuplo creator discovery. Serve as WSGI behind HTTPS with a persistent volume."""

import hashlib
import json
import os
import re
import sqlite3
import time
from contextlib import closing
from urllib.request import build_opener

from creatorops.providers.social import SEARCH
from creatorops.providers.tikhub import ENDPOINTS, fetch as vendor_fetch


def fetch(mode,term):
    return vendor_fetch(mode,term,os.environ["TIKHUB_API_KEY"],build_opener)


def reserve(user, job, step):
    # Count attempts, even on network failure. Never replay an uncertain debit.
    day = int(time.time() // 86400)
    with closing(sqlite3.connect(os.environ["DISCOVERY_DB"])) as db, db:
        db.execute(
            "CREATE TABLE IF NOT EXISTS attempts (user TEXT, job TEXT, step TEXT, day INTEGER, PRIMARY KEY(user,job,step))"
        )
        db.execute("BEGIN IMMEDIATE")
        if db.execute(
            "SELECT 1 FROM attempts WHERE user=? AND job=? AND step=?",
            (user, job, step),
        ).fetchone():
            return 409
        if (
            step != "search"
            and not db.execute(
                "SELECT 1 FROM attempts WHERE user=? AND job=? AND step='search'",
                (user, job),
            ).fetchone()
        ):
            return 400
        total, personal = db.execute(
            "SELECT count(*),count(case when user=? then 1 end) FROM attempts WHERE day=?",
            (user, day),
        ).fetchone()
        if total >= int(os.environ["DISCOVERY_DAILY_TOTAL"]) or personal >= int(
            os.environ["DISCOVERY_DAILY_USER"]
        ):
            return 429
        db.execute("INSERT INTO attempts VALUES(?,?,?,?)", (user, job, step, day))
        return 200


def handle(env):
    if env.get("REQUEST_METHOD") != "POST" or env.get("PATH_INFO") != "/v1/discover":
        return 404, {}
    match = re.fullmatch(
        r"Bearer ([a-zA-Z0-9_-]{40,128})", env.get("HTTP_AUTHORIZATION", "")
    )
    if not match:
        return 401, {}
    user = hashlib.sha256(match[1].encode()).hexdigest()
    if user not in os.getenv("DISCOVERY_ACCESS_HASHES", "").split(","):
        return 401, {}
    if not os.getenv("TIKHUB_API_KEY"):
        return 503, {}
    try:
        size = int(env.get("CONTENT_LENGTH") or 0)
        if not 0 < size <= 2048 or env.get("CONTENT_TYPE") != "application/json":
            return 400, {}
        data = json.loads(env["wsgi.input"].read(size))
        if not isinstance(data, dict) or set(data) != {"job", "step", "mode", "term"}:
            return 400, {}
        job, step, mode, term = (data[k] for k in ("job", "step", "mode", "term"))
        if (mode not in ENDPOINTS and mode not in SEARCH) or not re.fullmatch(
            "[0-9a-f]{32}", job
        ):
            return 400, {}
        if mode == "posts":
            if not re.fullmatch("posts-[1-5]", step) or not re.fullmatch(
                "[a-zA-Z0-9_-]{1,256}", term
            ):
                return 400, {}
        elif (
            step != "search"
            or not isinstance(term, str)
            or not term.strip()
            or len(term) > 100
            or not term.isprintable()
        ):
            return 400, {}
    except (ValueError, TypeError):
        return 400, {}
    if mode not in os.environ.get(
        "DISCOVERY_MODES", "accounts,viral,zhihu,douyin,xigua"
    ).split(","):
        return 403, {}
    code = reserve(user, job, step)
    if code != 200:
        return code, {}
    try:
        return 200, {"rows": fetch(mode, term)}
    except Exception:
        return 502, {}


def application(env, start_response):
    from http import HTTPStatus

    try:
        code, body = handle(env)
    except Exception:
        code, body = 503, {}
    start_response(
        f"{code} {HTTPStatus(code).phrase}",
        [("Content-Type", "application/json"), ("Cache-Control", "no-store")],
    )
    return [json.dumps(body).encode()]
