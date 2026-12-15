"""Start the AEGIS app (API + React interface): ``python -m api [--port 8501]``.

On the team PC (default): same as run_app.bat (decision D-040), host always 127.0.0.1 (local only,
D-037, NFR-07). In public mode (AEGIS_PUBLIC_MODE=1, decision D-064) the address and port come from
config/deploy_settings_v1.1.yaml (bind_host, overridable by AEGIS_BIND_HOST; port from $PORT), and
uvicorn trusts the forwarded headers of the local proxy only (FORWARDED_ALLOW_IPS, default 127.0.0.1).
"""
from __future__ import annotations

import argparse
import os


def main() -> None:
    import uvicorn

    from api import public_mode

    parser = argparse.ArgumentParser(prog="python -m api", description="Start the AEGIS app.")
    parser.add_argument("--port", type=int, default=None, help="port (default 8501; public mode: $PORT)")
    args = parser.parse_args()
    if public_mode.is_public():
        s = public_mode.load_settings()
        host = os.environ.get(s.get("bind_host_env") or "", "") or str(s.get("bind_host") or "127.0.0.1")
        port = args.port or int(os.environ.get(s.get("port_env") or "PORT", "") or s.get("default_port") or 8000)
        print(f"AEGIS online demo (public mode) is starting on {host}:{port}  (stop it with Ctrl+C)")
        # D-25: uvicorn trusts forwarded headers only from the proxies in FORWARDED_ALLOW_IPS (its default:
        # 127.0.0.1, i.e. the local Cloudflare tunnel), never "*" - with "*" the client address would be the
        # left-most X-Forwarded-For entry, which the client writes itself.
        uvicorn.run("api.main:app", host=host, port=port, log_level="info", proxy_headers=True)
        return
    port = args.port or 8501
    print(f"AEGIS is starting at http://localhost:{port}  (stop it with Ctrl+C)")
    uvicorn.run("api.main:app", host="127.0.0.1", port=port, log_level="info")


if __name__ == "__main__":
    main()
