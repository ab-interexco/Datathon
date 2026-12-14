"""Start the AEGIS app (API + React interface) on this PC only: ``python -m api [--port 8501]``.

Same as run_app.bat (decision D-040). The host is always 127.0.0.1 (local only, D-037, NFR-07).
"""
from __future__ import annotations

import argparse


def main() -> None:
    import uvicorn

    parser = argparse.ArgumentParser(prog="python -m api", description="Start the AEGIS app locally.")
    parser.add_argument("--port", type=int, default=8501, help="port (default 8501)")
    args = parser.parse_args()
    print(f"AEGIS is starting at http://localhost:{args.port}  (stop it with Ctrl+C)")
    uvicorn.run("api.main:app", host="127.0.0.1", port=args.port, log_level="info")


if __name__ == "__main__":
    main()
