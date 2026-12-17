#!/usr/bin/env python3
"""Own the local service: one process per Kuplo home, clean startup and exit."""
import fcntl
import os
from pathlib import Path
import signal
import sys
import threading
import time

from app_home import home_path, prepare


def _sources(core):
    """Python modules whose edits should restart the service during development."""
    for root in (core / "console", core / "lib"):
        if not root.is_dir():
            continue
        for path in root.rglob("*.py"):
            if "__pycache__" in path.parts or "tests" in path.parts:
                continue
            yield path


def _watch(core):
    """Dev only: re-exec the service when source changes, keeping this PID run alive."""
    seen = {path: path.stat().st_mtime_ns for path in _sources(core)}
    while True:
        time.sleep(0.4)
        changed = None
        for path in _sources(core):
            try:
                stamp = path.stat().st_mtime_ns
            except OSError:
                continue
            if seen.get(path) != stamp and changed is None:
                changed = path
            seen[path] = stamp
        if changed is None:
            continue
        time.sleep(0.25)
        print(f"\n[dev] 源码已更新：{changed.name}，重启服务…", flush=True)
        os.execv(sys.executable, [sys.executable, str(Path(__file__).resolve())] + sys.argv[1:])


def main():
    os.umask(0o077)
    home = home_path()
    home.mkdir(mode=0o700, parents=True, exist_ok=True)
    with (home / '.service.lock').open('a') as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise SystemExit('Kuplo 已在运行，请打开已有的应用窗口。')
        paths = prepare(Path(__file__).resolve().parents[1])
        ready = Path(os.environ.get('KUPLO_READY_FILE') or paths.home / 'service.json')
        os.environ['KUPLO_READY_FILE'] = str(ready)
        ready.unlink(missing_ok=True)
        def stop(signum, frame):
            raise KeyboardInterrupt
        signal.signal(signal.SIGTERM, stop)
        if os.environ.get("KUPLO_DEV") == "1":
            print("[dev] 监听源码变化，保存后自动重启服务", flush=True)
            threading.Thread(target=_watch, args=(Path(__file__).resolve().parents[1],), daemon=True).start()
        try:
            import server
            server.main()
        except KeyboardInterrupt:
            pass
        finally:
            ready.unlink(missing_ok=True)


if __name__ == '__main__':
    main()
