#!/usr/bin/env python3
"""Own the local service: one process per Kuplo home, clean startup and exit."""
import fcntl
import os
from pathlib import Path
import signal

from app_home import home_path, prepare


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
        try:
            import server
            server.main()
        except KeyboardInterrupt:
            pass
        finally:
            ready.unlink(missing_ok=True)


if __name__ == '__main__':
    main()
