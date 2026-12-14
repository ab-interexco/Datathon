"""Open the browser on the AEGIS app once the local server answers (used by run_app.bat, D-040).

``python -m api.open_browser [port]``: polls http://127.0.0.1:<port>/api/health for up to 60 seconds,
then opens http://localhost:<port>. Exits silently if the server never answers (run_app.bat then shows
the server's own message).
"""
from __future__ import annotations

import sys
import time
import urllib.request
import webbrowser


def main(argv: list[str]) -> int:
    port = int(argv[0]) if argv else 8501
    deadline = time.monotonic() + 60
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))  # never via a proxy
    while time.monotonic() < deadline:
        try:
            with opener.open(f"http://127.0.0.1:{port}/api/health", timeout=2) as r:
                if r.status == 200:
                    webbrowser.open(f"http://localhost:{port}")
                    return 0
        except OSError:
            pass
        time.sleep(0.5)
    return 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
