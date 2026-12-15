"""Read a secret (an access key) without ever logging or returning it (decisions D-070, D-074, D-075).

Generic loader: the value of the environment variable ``env_name`` if it is set (this is how a
container gets it), else the line ``env_name=value`` of the git-ignored ``secrets_file`` in the project
folder (only on the team PC). The file is read only when the variable is unset; nothing else in it is
used, and nothing is printed or logged. Returns None when the key is not found.
"""
from __future__ import annotations

import os
from typing import Optional

from aegis.config import resolve_path


def read_secret(env_name: str, secrets_file: Optional[str]) -> Optional[str]:
    name = str(env_name)
    val = os.environ.get(name, "").strip()
    if val:
        return val
    if not secrets_file:
        return None
    f = resolve_path(str(secrets_file))
    if not f.is_file():
        return None
    try:
        for line in f.read_text(encoding="utf-8-sig").splitlines():
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            if k.strip() == name:
                v = v.strip().strip('"').strip("'")
                return v or None
    except OSError:
        return None
    return None


__all__ = ["read_secret"]
