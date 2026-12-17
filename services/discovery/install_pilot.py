"""Install the private single-Mac pilot backend, never the upstream key."""

import hashlib
import json
import os
from pathlib import Path
import secrets
import shutil


def install(home):
    root = home / "Library/Application Support/Kuplo/Discovery"
    secret = root / "tikhub.key"
    if not secret.is_file() or secret.is_symlink() or secret.stat().st_mode & 0o077:
        raise ValueError("Missing private TikHub credential")
    sources = Path(__file__).resolve().parent
    package = root / "creatorops/providers"
    package.mkdir(parents=True, exist_ok=True)
    for f in ["gateway.py", "local.py"]:
        shutil.copyfile(sources / f, root / f)
    for f in ["social.py", "tiktok_data.py", "tikhub.py"]:
        shutil.copyfile(
            sources.parents[1] / "Agentcore/lib/creatorops/providers" / f, package / f
        )
    digests = []
    for folder in [".KuploDev", ".Kuplo"]:
        target = home / folder / "creators/discovery-access.json"
        target.parent.mkdir(parents=True, exist_ok=True)
        if target.exists():
            access = json.loads(target.read_text())
            if access["origin"] != "local":
                raise ValueError("An existing cloud enrollment must be retained")
            token = access["token"]
        else:
            token = secrets.token_urlsafe(32)
            with target.open("x") as out:
                json.dump(dict(origin="local", token=token), out)
        digests.append(hashlib.sha256(token.encode()).hexdigest())
    (root / "local-access.json").write_text(json.dumps(digests))


if __name__ == "__main__":
    os.umask(0o077)
    install(Path.home())
