"""Local-first creator index.

Everything Kuplo discovers lands here first: one SQLite file, no server,
no account. Snapshots keep the history that makes growth/engagement real on the
second visit instead of mocked on the first.
"""

from __future__ import annotations

import os
import sqlite3
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

SCHEMA = """
CREATE TABLE IF NOT EXISTS creators (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  platform TEXT NOT NULL,
  handle TEXT NOT NULL,
  url TEXT,
  name TEXT,
  bio TEXT,
  followers INTEGER,
  posts INTEGER,
  engagement REAL,
  email TEXT,
  email_status TEXT DEFAULT 'none',
  location TEXT,
  niche TEXT,
  language TEXT,
  score REAL DEFAULT 0,
  confidence REAL DEFAULT 0,
  source TEXT,
  stage TEXT DEFAULT 'new',
  first_seen REAL,
  last_seen REAL,
  removed_at REAL,
  UNIQUE(platform, handle)
);

CREATE TABLE IF NOT EXISTS snapshots (
  creator_id INTEGER NOT NULL,
  at REAL NOT NULL,
  followers INTEGER,
  posts INTEGER,
  engagement REAL,
  PRIMARY KEY (creator_id, at)
);

CREATE TABLE IF NOT EXISTS shortlist (
  creator_id INTEGER PRIMARY KEY,
  added_at REAL,
  status TEXT DEFAULT 'shortlisted',
  note TEXT
);

CREATE TABLE IF NOT EXISTS projects (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  brief TEXT NOT NULL,
  created_at REAL
);

CREATE TABLE IF NOT EXISTS sources (
  creator_id INTEGER NOT NULL,
  kind TEXT,
  url TEXT,
  fetched_at REAL
);

CREATE INDEX IF NOT EXISTS idx_creators_platform ON creators(platform);
CREATE INDEX IF NOT EXISTS idx_creators_score ON creators(score DESC);
"""


def home() -> Path:
    return Path(os.environ.get("CREATOROPS_HOME") or (Path.home() / ".creatorops"))


def db_path() -> Path:
    explicit = os.environ.get("CREATOROPS_DB")
    if explicit:
        return Path(explicit)
    return home() / "index.db"


def connect() -> sqlite3.Connection:
    path = db_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(path))
    conn.row_factory = sqlite3.Row
    conn.executescript(SCHEMA)
    cols = {row[1] for row in conn.execute("PRAGMA table_info(creators)")}
    if "stage" not in cols:
        conn.execute("ALTER TABLE creators ADD COLUMN stage TEXT DEFAULT 'new'")
    if "removed_at" not in cols:
        conn.execute("ALTER TABLE creators ADD COLUMN removed_at REAL")
    return conn


def _now() -> float:
    return time.time()


def upsert_creator(conn: sqlite3.Connection, c: Dict[str, Any]) -> int:
    """Insert or refresh one creator, keeping a snapshot when followers move."""
    now = _now()
    platform = (c.get("platform") or "web").lower()
    handle = (c.get("handle") or "").strip().lstrip("@")
    if not handle:
        raise ValueError("creator needs a handle")
    # These services treat handles as case insensitive. Keep arbitrary website
    # identities exact: a URL/path on another site can be case sensitive.
    collation = "COLLATE NOCASE" if platform in {
        "instagram", "tiktok", "x", "twitter", "youtube", "facebook", "linkedin"
    } else ""
    row = conn.execute(
        f"SELECT * FROM creators WHERE platform = ? AND handle = ? {collation} ORDER BY id LIMIT 1",
        (platform, handle)
    ).fetchone()
    email_status = c.get("email_status")
    if not email_status:
        if row is None:
            email_status = "unverified" if c.get("email") else "none"
        elif c.get("email") and c["email"] != row["email"]:
            email_status = "unverified"
    # Only these trusted column names participate in writes. Insert and refresh
    # share the mapping, so their column/value lists cannot drift apart.
    fields = {key: c.get(key) for key in (
        "url", "name", "bio", "followers", "posts", "engagement", "email",
        "location", "niche", "language", "source",
    )}
    fields.update(email_status=email_status,
                  score=float(c["score"]) if c.get("score") is not None else (None if row else 0),
                  confidence=float(c["confidence"]) if c.get("confidence") is not None else (None if row else 0))
    if row is None:
        inserted = {"platform": platform, "handle": handle, **fields, "first_seen": now, "last_seen": now}
        cur = conn.execute(
            f"INSERT INTO creators ({', '.join(inserted)}) VALUES ({', '.join('?' for _ in inserted)})",
            tuple(inserted.values()),
        )
        cid = int(cur.lastrowid)
    else:
        cid = int(row["id"])
        merged = {k: (v if v not in (None, "") else row[k]) for k, v in fields.items()}
        merged["followers"] = c.get("followers") if c.get("followers") is not None else row["followers"]
        # YouTube search knows nothing about a creator's city; clear stale guesses.
        if (c.get("source") or "").lower() == "youtube":
            merged["location"] = c.get("location")
        merged["last_seen"] = now
        conn.execute(
            "UPDATE creators SET " + ', '.join(key + '=?' for key in merged) + " WHERE id=?",
            (*merged.values(), cid),
        )
    if c.get("followers") is not None:
        conn.execute(
            "INSERT OR REPLACE INTO snapshots (creator_id, at, followers, posts, engagement) VALUES (?,?,?,?,?)",
            (cid, now, c.get("followers"), c.get("posts"), c.get("engagement")),
        )
    for src in c.get("sources") or []:
        conn.execute(
            "INSERT INTO sources (creator_id, kind, url, fetched_at) VALUES (?,?,?,?)",
            (cid, src.get("kind") or fields["source"], src.get("url"), now),
        )
    return cid


def query_creators(
    conn: sqlite3.Connection,
    q: str = "",
    platform: str = "",
    min_followers: int = 0,
    max_followers: int = 0,
    has_email: bool = False,
    shortlisted: Optional[bool] = None,
    limit: int = 200,
    offset: int = 0,
    ids: Optional[List[int]] = None,
) -> List[Dict[str, Any]]:
    clauses: List[str] = ["removed_at IS NULL"]
    args: List[Any] = []
    if ids is not None:
        if not ids:
            return []
        clauses.append("id IN (" + ",".join("?" for _ in ids) + ")")
        args.extend(ids)
    if q:
        clauses.append("(handle LIKE ? OR name LIKE ? OR bio LIKE ? OR niche LIKE ? OR location LIKE ?)")
        like = f"%{q}%"
        args += [like, like, like, like, like]
    if platform:
        clauses.append("platform = ?")
        args.append(platform)
    if min_followers:
        clauses.append("COALESCE(followers,0) >= ?")
        args.append(min_followers)
    if max_followers:
        clauses.append("COALESCE(followers,0) <= ?")
        args.append(max_followers)
    if has_email:
        clauses.append("email IS NOT NULL AND email != ''")
    if shortlisted is True:
        clauses.append("id IN (SELECT creator_id FROM shortlist)")
    if shortlisted is False:
        clauses.append("id NOT IN (SELECT creator_id FROM shortlist)")
    where = ("WHERE " + " AND ".join(clauses)) if clauses else ""
    sql = f"""SELECT c.*, (c.id IN (SELECT creator_id FROM shortlist)) AS shortlisted
              FROM creators c {where} ORDER BY score DESC, followers DESC, id ASC LIMIT ? OFFSET ?"""
    args.extend([limit, max(0, offset)])
    return [dict(r) for r in conn.execute(sql, args).fetchall()]


def stats(conn: sqlite3.Connection) -> Dict[str, Any]:
    total = conn.execute("SELECT COUNT(*) FROM creators WHERE removed_at IS NULL").fetchone()[0]
    emails = conn.execute("SELECT COUNT(*) FROM creators WHERE removed_at IS NULL AND email IS NOT NULL AND email != ''").fetchone()[0]
    short = conn.execute("SELECT COUNT(*) FROM shortlist WHERE creator_id IN (SELECT id FROM creators WHERE removed_at IS NULL)").fetchone()[0]
    platforms = {r[0]: r[1] for r in conn.execute("SELECT platform, COUNT(*) FROM creators WHERE removed_at IS NULL GROUP BY platform")}
    return {"creators": total, "with_email": emails, "shortlisted": short, "platforms": platforms}


def toggle_shortlist(conn: sqlite3.Connection, creator_id: int, on: bool) -> bool:
    if on:
        conn.execute(
            "INSERT OR REPLACE INTO shortlist (creator_id, added_at, status) VALUES (?,?, 'shortlisted')",
            (creator_id, _now()),
        )
    else:
        conn.execute("DELETE FROM shortlist WHERE creator_id = ?", (creator_id,))
    return on


def create_project(conn: sqlite3.Connection, brief: str) -> int:
    cur = conn.execute("INSERT INTO projects (brief, created_at) VALUES (?,?)", (brief, _now()))
    return int(cur.lastrowid)


def shortlist_rows(conn: sqlite3.Connection) -> List[Dict[str, Any]]:
    return [
        dict(r)
        for r in conn.execute(
            """SELECT c.*, s.added_at, s.status, s.note FROM shortlist s
               JOIN creators c ON c.id = s.creator_id WHERE c.removed_at IS NULL ORDER BY c.score DESC"""
        ).fetchall()
    ]


def set_stage(conn: sqlite3.Connection, creator_id: int, stage: str, *, from_stage: str | None = None) -> None:
    conn.execute("UPDATE creators SET stage = ? WHERE id = ? AND (? IS NULL OR stage = ?)",
                 (stage, creator_id, from_stage, from_stage))


def get_creators(conn: sqlite3.Connection, ids: List[int]) -> List[Dict[str, Any]]:
    if not ids:
        return []
    marks = ",".join("?" for _ in ids)
    rows = conn.execute(f"SELECT * FROM creators WHERE id IN ({marks})", list(ids)).fetchall()
    return [dict(r) for r in rows]


def set_removed(conn: sqlite3.Connection, creator_id: int, removed: bool) -> None:
    """Hide a rejected candidate without erasing snapshots or outreach references."""
    conn.execute('UPDATE creators SET removed_at=? WHERE id=?', (_now() if removed else None, creator_id))
