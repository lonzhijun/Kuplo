"""Local workspace config: who is sending, from where, with what offer."""
from __future__ import annotations

import json
import os
from pathlib import Path

DEFAULTS = {
    "brand": "",
    "category": "",
    "goals": "",
    "persona": "",
    "target_audience": "",
    "city": "",
    "sender": "",
    "offer": "",
    "language": "en",
}


def path() -> Path:
    home = Path(os.environ.get("CREATOROPS_HOME") or (Path.home() / ".creatorops"))
    return Path(os.environ.get("CREATOROPS_CONFIG") or (home / "config.json"))


def exists() -> bool:
    return path().exists()


def load() -> dict:
    cfg = dict(DEFAULTS)
    try:
        cfg.update(json.loads(path().read_text()))
    except Exception:
        pass
    return cfg


def save(patch: dict) -> dict:
    cfg = load()
    for key in DEFAULTS:
        if key in patch and isinstance(patch[key], str) :
            cfg[key] = patch[key].strip()
    p = path()
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(cfg, ensure_ascii=False, indent=2))
    return cfg
