"""AEGIS web API - a thin FastAPI layer over the existing ``aegis`` package (docs/05_UI_REDESIGN.md §3).

The API holds no business logic: every answer comes from an existing ``aegis`` function
(pipeline.runs, pipeline.review, evidence, evaluation, governance). It serves the React interface
built in ``web/dist`` and listens on this PC only (127.0.0.1, decision D-037/D-040).
"""

API_VERSION = "1.0"

__all__ = ["API_VERSION"]
