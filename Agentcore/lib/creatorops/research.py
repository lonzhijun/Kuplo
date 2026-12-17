"""Opt-in creator research. Replay completed steps locally after a restart."""

import json
import re
import statistics
import threading
import time
import uuid
from contextlib import closing
from decimal import Decimal, InvalidOperation

from . import index
from .providers.monid import request, inspect_price
from .providers.tiktok_data import parse
from .providers import kuplo, tikhub
from .score import score_creator

LOCK = threading.Lock()
ACTIVE = set()
DAY = 86400
SCHEMA = """
CREATE TABLE IF NOT EXISTS discovery_jobs(
 id TEXT PRIMARY KEY, created REAL, options TEXT, status TEXT, message TEXT DEFAULT '');
CREATE TABLE IF NOT EXISTS discovery_calls(
 job TEXT, step TEXT, quote INTEGER, paid INTEGER, run TEXT, payload TEXT,
 PRIMARY KEY(job,step));
CREATE TABLE IF NOT EXISTS creator_posts(job TEXT, creator INTEGER, sample TEXT, PRIMARY KEY(job,creator));
CREATE TABLE IF NOT EXISTS creator_analyses(job TEXT, creator INTEGER, result TEXT, PRIMARY KEY(job,creator));
"""


def cleanup(db):
    db.executescript(SCHEMA)
    expired = "SELECT id FROM discovery_jobs WHERE created < ?"
    cutoff = (time.time() - 30 * DAY,)
    with db:
        for table in ("creator_posts", "creator_analyses"):
            db.execute(f"DELETE FROM {table} WHERE job IN ({expired})", cutoff)
        db.execute(
            f"UPDATE discovery_calls SET payload=NULL WHERE payload IS NOT NULL AND job IN ({expired})",
            cutoff,
        )
        db.execute(
            "UPDATE discovery_jobs SET options='{}',status='expired' WHERE created < ? AND status!='expired'",
            cutoff,
        )


def status(job, cancel=False):
    with closing(index.connect()) as db:
        cleanup(db)
        if cancel:
            with db:
                db.execute(
                    "UPDATE discovery_jobs SET status='cancelled' WHERE id=? AND status IN ('pending','running')",
                    (job,),
                )
        item = db.execute("SELECT * FROM discovery_jobs WHERE id=?", (job,)).fetchone()
        if not item:
            raise ValueError("找不到搜索任务")
        calls = db.execute(
            "SELECT step,quote,paid FROM discovery_calls WHERE job=?", (job,)
        ).fetchall()
        rows = [
            json.loads(x[0])
            for x in db.execute(
                "SELECT result FROM creator_analyses WHERE job=?", (job,)
            )
        ]
        charges = {c["step"]: c["paid"] for c in calls}
        for row in rows:
            paid = charges.get(row.get("step"))
            row["analysis_cost"] = None if paid is None else paid / 1e6
            row["shortlisted"] = bool(
                db.execute(
                    "SELECT 1 FROM shortlist WHERE creator_id=?", (row["id"],)
                ).fetchone()
            )
        rows.sort(key=lambda x: (x.get("multiple", -1), x["score"]), reverse=True)
        return dict(
            id=job,
            status=item["status"],
            message=item["message"],
            rows=rows,
            options=json.loads(item["options"]),
            created=item["created"],
            spent=sum(x["paid"] or 0 for x in calls) / 1e6,
            held=sum(x["quote"] for x in calls if x["paid"] is None) / 1e6,
            calls=len(calls),
        )


def submit(data, key, sync=False):
    provider = data.get("provider", "monid")
    if provider in ("kuplo", "tikhub"):
        if provider == "tikhub":
            if not key or data.get("confirm_cost") is not True:
                raise ValueError("请先连接 TikHub 并确认使用个人额度")
            key = ("tikhub", key)
            enabled = {"tiktok", *tikhub.SEARCH}
        else:
            key = kuplo.config()
            enabled = kuplo.enabled()
        platform = data.get("platform", "tiktok")
        if (
            not isinstance(platform, str)
            or not key
            or platform not in enabled
            or data.get("mode") not in ("viral", "accounts")
            or (platform != "tiktok" and data.get("mode") != "accounts")
        ):
            raise ValueError("Kuplo 找人服务未开通或不支持此平台")
    elif provider != "monid" or not key:
        raise ValueError("请先在工作环境的数据来源中配置 Monid")
    mode = data.get("mode")
    query = str(data.get("query") or "").strip().lstrip("@")
    if (
        mode not in ("viral", "accounts", "instagram")
        or not 0 < len(query) <= 100
        or "\n" in query
    ):
        raise ValueError("请填写简短的领域关键词或账号")
    if mode == "instagram" and not re.fullmatch(r"[a-zA-Z0-9_.]{1,30}", query):
        raise ValueError("请输入一个 Instagram 用户名")
    try:
        budget = Decimal(str(data.get("budget", "0.10")))
        if (
            not budget.is_finite()
            or not 0 < budget <= 100
            or budget.as_tuple().exponent < -6
        ):
            raise ValueError
        opts = {
            k: int(data.get(k) or 0)
            for k in ("min_followers", "max_followers", "min_views")
        }
        if min(opts.values()) < 0 or (
            opts["max_followers"] and opts["max_followers"] < opts["min_followers"]
        ):
            raise ValueError
    except (ValueError, TypeError, InvalidOperation):
        raise ValueError("请检查预算和筛选范围") from None
    opts.update(
        mode=mode,
        query=query,
        budget=float(budget),
        location=str(data.get("location") or "").strip()[:64],
    )
    if provider in ("kuplo", "tikhub"):
        opts.update(provider=provider, budget=0)
        if platform != "tiktok":
            if opts["min_views"]:
                raise ValueError("此平台仅支持账号搜索")
            opts["platform"] = platform
    job = str(uuid.UUID(str(data["id"]))) if data.get("id") else str(uuid.uuid4())
    with closing(index.connect()) as db:
        cleanup(db)
        with db:
            db.execute(
                "INSERT OR IGNORE INTO discovery_jobs(id,created,options,status) VALUES(?,?,?,'pending')",
                (job, time.time(), json.dumps(opts)),
            )
    if status(job)["options"] != opts:
        raise ValueError("任务条件已变化，请重新搜索")
    launch(job, key, sync)
    return status(job)


def launch(job, key, sync=False):
    with LOCK:
        if job in ACTIVE or status(job)["status"] not in ("pending", "running"):
            return
        ACTIVE.add(job)
    if sync:
        worker(job, key)
    else:
        threading.Thread(target=worker, args=(job, key), daemon=True).start()


def recover(key):
    if not index.db_path().exists():
        return
    with closing(index.connect()) as db:
        cleanup(db)
        for job, options in db.execute(
            "SELECT id,options FROM discovery_jobs WHERE status IN ('pending','running')"
        ):
            if json.loads(options).get("provider") == "tikhub":
                with db:
                    db.execute("UPDATE discovery_jobs SET status='partial', message=? WHERE id=?", ("查询已中断，未自动重复扣费", job))
                continue
            access = (
                kuplo.config()
                if json.loads(options).get("provider") == "kuplo"
                else key
            )
            if access:
                launch(job, access)


def check(db, job):
    if (
        db.execute("SELECT status FROM discovery_jobs WHERE id=?", (job,)).fetchone()[0]
        == "cancelled"
    ):
        raise ValueError("已取消")


def call(db, job, key, mode, params, step, budget):
    check(db, job)
    prior = db.execute(
        "SELECT * FROM discovery_calls WHERE job=? AND step=?", (job, step)
    ).fetchone()
    if prior and prior["payload"] is not None:
        return json.loads(prior["payload"])
    if isinstance(key, tuple):
        if prior:
            raise ValueError("上次查询结果未确认，未自动重复请求")
        with db:
            db.execute(
                "INSERT INTO discovery_calls(job,step,quote) VALUES(?,?,0)", (job, step)
            )
        check(db, job)
        if key[0] == "tikhub":
            try:
                rows = tikhub.fetch(mode, params["sec_user_id" if mode=="posts" else "keyword"], key[1])
            except Exception:
                raise ValueError("TikHub 查询未完成，请核对密钥权限、余额和调用记录") from None
        else:
            rows = kuplo.lookup(key, job, step, mode, params)
        with db:
            db.execute(
                "UPDATE discovery_calls SET payload=? WHERE job=? AND step=?",
                (json.dumps(rows), job, step),
            )
        return rows
    run = prior and prior["run"]
    if prior and not run and time.time() - status(job)["created"] >= 6 * DAY:
        raise ValueError("旧任务已停止，请核对历史账单")
    if not run:
        spec, quote = inspect_price(key, mode, request)
        used = (
            db.execute(
                "SELECT SUM(COALESCE(paid,quote)) FROM discovery_calls WHERE job=? AND step!=?",
                (job, step),
            ).fetchone()[0]
            or 0
        )
        if used + quote > budget:
            raise ValueError("剩余预算不足，已停止查询")
        check(db, job)
        with db:
            db.execute(
                "INSERT OR REPLACE INTO discovery_calls(job,step,quote) VALUES(?,?,?)",
                (job, step, quote),
            )
        reply = request(
            key,
            "/run",
            dict(**spec, input={"queryParams": params}, maxCost=quote / 1e6),
            job + ":" + step,
        )
        run = reply.get("runId")
        with db:
            db.execute(
                "UPDATE discovery_calls SET run=? WHERE job=? AND step=?",
                (run, job, step),
            )
    else:
        reply = {"status": "RUNNING"}
    for _ in range(40):
        if reply.get("status") not in ("READY", "RUNNING", "STOPPING"):
            break
        if not run or not re.fullmatch("[a-zA-Z0-9_-]+", run):
            raise ValueError("任务编号异常")
        try:
            check(db, job)
        except ValueError:
            request(key, "/runs/" + run + "/stop", {})
            raise
        time.sleep(1)
        reply = request(key, "/runs/" + run)
    bill = (reply.get("billing") or {}).get("reportedCost") or {}
    paid = None
    if reply.get("status") == "BLOCKED":
        paid = 0
    elif (
        bill.get("currency") == "USD"
        and type(bill.get("value")) is int
        and bill["value"] >= 0
    ):
        paid = (
            bill["value"]
            * {"MICRO_DOLLAR": 1, "CENT": 10000, "DOLLAR": 1000000}[bill["unit"]]
        )
    with db:
        db.execute(
            "UPDATE discovery_calls SET paid=? WHERE job=? AND step=?",
            (paid, job, step),
        )
    if (
        reply.get("status") != "COMPLETED"
        or not 200
        <= int((reply.get("providerResponse") or {}).get("httpStatus", 200))
        < 300
    ):
        raise ValueError(
            "Monid 预算或余额限制"
            if reply.get("status") == "BLOCKED"
            else "上游请求失败或超时"
        )
    rows = parse(mode, reply.get("output"))
    with db:
        db.execute(
            "UPDATE discovery_calls SET payload=? WHERE job=? AND step=?",
            (json.dumps(rows), job, step),
        )
    return rows


def analyze(row, posts, now):
    sample = {
        p["pid"]: p
        for p in posts
        if p["pid"] != row["pid"] and 2 * DAY <= now - p["date"] <= 30 * DAY
    }
    sample = sorted(sample.values(), key=lambda p: p["date"], reverse=True)[:20]
    row["samples"] = len(sample)
    if len(sample) >= 5:
        median = statistics.median(p["views"] for p in sample)
        if median:
            row.update(median=median, multiple=round(row["views"] / median, 2))
    return sample


def search(db, job, key):
    info = status(job)
    opts = info["options"]
    mode, query, now = opts["mode"], opts["query"], info["created"]
    budget = round(opts["budget"] * 1e6)
    params = (
        {"username": query} if mode == "instagram" else {"keyword": query, "count": 20}
    )
    if mode == "viral":
        params["publish_time"] = 30
    found = call(db, job, key, opts.get("platform", mode), params, "search", budget)
    seen = set()
    warning = (
        "免费额度只提供视频数据，尚未比较历史表现"
        if mode == "viral" and isinstance(key, tuple) and key[0] == "local"
        else ""
    )
    for row in sorted(found, key=lambda x: x.get("views", 0), reverse=True):
        check(db, job)
        handle = row["handle"].casefold()
        if (
            handle in seen
            or len(seen) >= 20
            or (mode == "instagram" and handle != query.casefold())
        ):
            continue
        if mode == "viral" and (
            not 2 * DAY <= now - row["date"] <= 30 * DAY
            or row["views"] < opts["min_views"]
        ):
            continue
        count = row["followers"]
        if opts["min_followers"] or opts["max_followers"]:
            if (
                count is None
                or count < opts["min_followers"]
                or (opts["max_followers"] and count > opts["max_followers"])
            ):
                continue
        sec = row.pop("sec", None)
        row["verified"] = bool(row.get("url")) and (
            not opts["location"]
            or opts["location"].casefold() == row["location"].strip().casefold()
        )
        if opts["location"] and row["location"] and not row["verified"]:
            continue
        seen.add(handle)
        row["score"], _ = score_creator(row, dict(opts, keywords=[query]))
        sample = []
        if (
            mode == "viral"
            and len(seen) <= 5
            and sec
            and not (isinstance(key, tuple) and key[0] == "local")
            and not warning
            and row["verified"]
        ):
            try:
                row["step"] = "posts-" + str(len(seen))
                posts = call(
                    db,
                    job,
                    key,
                    "posts",
                    {"sec_user_id": sec, "count": 20},
                    row["step"],
                    budget,
                )
                sample = analyze(row, posts, now)
            except ValueError as exc:
                warning = str(exc)
        check(db, job)
        with db:
            old = db.execute(
                "SELECT creator FROM creator_analyses WHERE job=? AND json_extract(result,'$.handle')=?",
                (job, row["handle"]),
            ).fetchone()
            if old:
                continue
            # Unverified matches remain in the report until reviewed.
            if not row["verified"]:
                cid = -len(seen)
            else:
                cid = index.upsert_creator(db, row)
            row["id"] = cid
            db.execute(
                "INSERT OR REPLACE INTO creator_posts VALUES(?,?,?)",
                (job, cid, json.dumps(sample)),
            )
            db.execute(
                "INSERT OR REPLACE INTO creator_analyses VALUES(?,?,?)",
                (job, cid, json.dumps(row)),
            )
    return warning


def worker(job, key):
    try:
        with closing(index.connect()) as db:
            with db:
                db.execute(
                    "UPDATE discovery_jobs SET status='running' WHERE id=? AND status='pending'",
                    (job,),
                )
            try:
                message = search(db, job, key)
                state = "partial" if message else "completed"
            except Exception as exc:
                message = (
                    str(exc)
                    if type(exc) is ValueError and len(str(exc)) < 80
                    else "搜索数据格式异常"
                )
                state = "partial" if status(job)["rows"] else "failed"
            with db:
                db.execute(
                    "UPDATE discovery_jobs SET status=?,message=? WHERE id=? AND status!='cancelled'",
                    (state, message, job),
                )
    finally:
        with LOCK:
            ACTIVE.discard(job)
