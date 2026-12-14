"""Shared code of the AEGIS Streamlit interface (owner: ui-ux-designer).

Makes the project root importable so pages can use the ``aegis`` package whatever the start folder.
"""
from __future__ import annotations

import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))
