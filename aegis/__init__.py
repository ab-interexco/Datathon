"""AEGIS MVP - anomaly detection, explanation, review and evidence on public BIS credit data.

An alert produced by AEGIS is a possible issue that needs human review, never a confirmed error.
"""
from aegis.version import AEGIS_VERSION

__version__ = AEGIS_VERSION
__all__ = ["AEGIS_VERSION", "__version__"]
