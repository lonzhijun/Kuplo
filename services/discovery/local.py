"""Single request local pilot backend. Install separately, outside the app."""

from pathlib import Path
import io
import json
import os
import sys

root = Path(__file__).resolve().parent
sys.path.insert(0, str(root))
from gateway import application


def main():
    os.umask(0o077)
    access = json.loads((root / "local-access.json").read_text())
    os.environ.update(
        TIKHUB_API_KEY=(root / "tikhub.key").read_text().strip(),
        DISCOVERY_DB=str(root / "attempts.sqlite"),
        DISCOVERY_ACCESS_HASHES=",".join(access),
        DISCOVERY_DAILY_TOTAL="30",
        DISCOVERY_DAILY_USER="20",
        DISCOVERY_MODES="accounts,viral,zhihu,douyin,xigua",
    )
    data = json.load(sys.stdin)
    body = json.dumps(data["body"]).encode()
    status = []
    result = application(
        {
            "REQUEST_METHOD": "POST",
            "PATH_INFO": "/v1/discover",
            "HTTP_AUTHORIZATION": "Bearer " + data["token"],
            "CONTENT_LENGTH": str(len(body)),
            "CONTENT_TYPE": "application/json",
            "wsgi.input": io.BytesIO(body),
        },
        lambda s, h: status.append(int(s[:3])),
    )
    print(json.dumps([status[0], json.loads(result[0])]))


if __name__ == "__main__":
    main()
