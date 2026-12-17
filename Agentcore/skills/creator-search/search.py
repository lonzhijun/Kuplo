#!/usr/bin/env python3
"""Kuplo discovery CLI.

Examples:
  python3 search.py --brief "帮我找 20 位墨尔本做护肤的博主，1-10 万粉" --json
  python3 search.py --brief "fitness creators in Sydney" --providers seed,youtube --limit 8
  python3 search.py --list --limit 30
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

CORE = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(CORE / "lib"))

from creatorops import engine, index  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--brief", default="", help="natural-language search brief")
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--providers", default="", help="comma list: seed,youtube,browser,apify,modash")
    ap.add_argument("--platform", default="")
    ap.add_argument("--llm", action="store_true", help="let DeepSeek extract the query plan")
    ap.add_argument("--no-store", action="store_true")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--list", action="store_true", help="list indexed creators instead of searching")
    ap.add_argument("--shortlist", action="store_true", help="with --list: only shortlisted")
    ap.add_argument("--mode",choices=["accounts","viral","instagram"],default="accounts")
    ap.add_argument("--budget",default="0.10")
    ap.add_argument("--query",help="Public Monid keyword or username")
    ap.add_argument("--location",default="")
    ap.add_argument("--min-followers",type=int,default=0)
    ap.add_argument("--max-followers",type=int,default=0)
    ap.add_argument("--min-views",type=int,default=0)
    args = ap.parse_args()
    if args.providers=="monid":
        if not args.query or args.no_store:
            ap.error("Monid requires --query and stores results locally")
        import runpy
        run = runpy.run_path(str(CORE/"skills/creator-outreach/workflow.py"))["run"]
        print(json.dumps(run("research",{k:vars(args)[k] for k in (
            "query","mode","budget","location","min_followers","max_followers","min_views")}),ensure_ascii=False))
        return 0

    if args.list:
        conn = index.connect()
        try:
            rows = index.query_creators(conn, shortlisted=True if args.shortlist else None,
                                        limit=args.limit or 50)
            stats = index.stats(conn)
        finally:
            conn.close()
        if args.json:
            print(json.dumps({"stats": stats, "creators": rows}, ensure_ascii=False, indent=2))
        else:
            print(f"索引：{stats['creators']} 位创作者，{stats['with_email']} 位有邮箱，短名单 {stats['shortlisted']}")
            for r in rows:
                print(f"  {r['score']:>5}  @{r['handle']:<22} {r['platform']:<9} "
                      f"{(r['followers'] or 0):>7}  {r.get('location') or '-'}  {r.get('niche') or '-'}")
        return 0

    if not args.brief:
        ap.error("need --brief or --list")

    providers = [p.strip() for p in args.providers.split(",") if p.strip()] or None
    result = engine.search(args.brief, limit=args.limit, providers=providers,
                           platform=args.platform, llm=args.llm, store=not args.no_store)
    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0

    plan = result["plan"]
    print(f"计划：platform={plan.get('platform') or 'any'} · niche={plan.get('niche') or '-'} · "
          f"location={plan.get('location') or '-'} · followers={plan.get('min_followers') or 0}-"
          f"{plan.get('max_followers') or '∞'} · 目标 {plan.get('count')}")
    for err in result["errors"]:
        print(f"  ! {err['provider']}: {err['error']}")
    for r in result["results"]:
        email = r.get("email") or "-"
        print(f"  {r['score']:>5}  @{r['handle']:<22} {r['platform']:<9} "
              f"{(r['followers'] or 0):>7}  {r.get('engagement') or '-':>4}  "
              f"{r.get('location') or '-':<12} {email:<28} [{r['source']}]")
    print(f"共 {len(result['results'])} 位" + (f"，已写入本地索引（project {result['project_id']}）" if result["stored"] else ""))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
