#!/usr/bin/env python3
"""Draft DMs or emails for known creators, without sending anything."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "lib"))

from creatorops import index as creator_index  # noqa: E402
from creatorops import outreach  # noqa: E402


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--handles", required=True, help="comma separated, @ optional")
    ap.add_argument("--channel", choices=["dm", "email"], default="dm")
    ap.add_argument("--brief", default="")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()

    handles = [h.strip().lstrip("@").lower() for h in args.handles.split(",") if h.strip()]
    conn = creator_index.connect()
    try:
        rows = []
        for h in handles:
            found = creator_index.query_creators(conn, q=h, limit=5)
            match = next((c for c in found if (c.get("handle") or "").lower() == h), None)
            if match:
                rows.append(match)
    finally:
        conn.close()

    missing = [h for h in handles if all((r.get("handle") or "").lower() != h for r in rows)]
    if args.channel == "dm":
        drafts = outreach.compose(rows, brief=args.brief)
    else:
        drafts = [outreach.email(c, brief=args.brief) for c in rows]

    if args.json:
        print(json.dumps({"drafts": drafts, "missing": missing}, ensure_ascii=False, indent=2))
        return

    for d in drafts:
        print(f"@{d.get('handle')}" + (f" <{d['to']}>" if d.get("to") else ""))
        if d.get("subject"):
            print(f"Subject: {d['subject']}")
        print(d["text"])
        print()
    if missing:
        print("not in the local index: " + ", ".join("@" + m for m in missing))


if __name__ == "__main__":
    main()
