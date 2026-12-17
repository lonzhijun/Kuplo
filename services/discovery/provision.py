"""Provision one Kuplo installation. Only the digest goes to the operator."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import secrets
from urllib.parse import urlsplit


def provision(origin, home, platforms="tiktok,douyin,zhihu,xigua"):
    parsed = urlsplit(origin)
    if (
        parsed.scheme != "https"
        or not parsed.hostname
        or parsed.username is not None
        or parsed.path not in ("", "/")
        or parsed.query
        or parsed.fragment
    ):
        raise ValueError("An HTTPS origin is required")
    home.mkdir(mode=0o700, parents=True, exist_ok=True)
    token = secrets.token_urlsafe(32)
    path = home / "discovery-access.json"
    with os.fdopen(
        os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w"
    ) as out:
        json.dump(dict(origin=origin, token=token, platforms=platforms.split(",")), out)
    return hashlib.sha256(token.encode()).hexdigest()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("origin")
    parser.add_argument("--home", type=Path, default=Path.home() / ".Kuplo/creators")
    parser.add_argument("--platforms", default="tiktok,douyin,zhihu,xigua")
    args = parser.parse_args()
    print(provision(args.origin, args.home, args.platforms))
