"""Start the API with a FAKE Anthropic client (for tests/browser/ai_smoke.py only). Owner: qa-tester.

    python ai_fake_server.py --port <free port>     (cwd and PYTHONPATH = a scratch git-archive copy)

``api.assist.make_client`` is replaced before the app starts, so no request ever leaves this computer:
the fake returns a fixed, valid suggestion. ANTHROPIC_BASE_URL is also pointed at a closed local port by
the caller, as a second safety net. The real secrets.local.env is never read (the caller sets the key
variable to a fake value and the settings copy names a scratch secrets file).
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
from pathlib import Path
from types import SimpleNamespace

ROOT = Path.cwd().resolve()
sys.path.insert(0, str(ROOT))

ANSWER = {"suggested_status": "Expected movement",
          "reason_draft": "The change matches a known break in the series; compare with the BIS release notes.",
          "feedback_label": None, "confidence": "medium",
          "what_to_check": ["Read the BIS release notes for this quarter", "Compare with nearby countries"]}


class FakeAnthropic:
    def __init__(self) -> None:
        self.beta = SimpleNamespace(messages=SimpleNamespace(create=self._create))

    def _create(self, **kw):
        time.sleep(float(os.environ.get("QA_FAKE_AI_DELAY", "1.5")))
        text = json.dumps(ANSWER)
        d = {"id": "msg_qa_fake", "type": "message", "role": "assistant", "model": kw["model"],
             "stop_reason": "end_turn", "content": [{"type": "text", "text": text}],
             "usage": {"input_tokens": 900, "output_tokens": 120}}
        return SimpleNamespace(content=[SimpleNamespace(type="text", text=text)], stop_reason="end_turn",
                               usage=SimpleNamespace(to_dict=lambda: dict(d["usage"])), model=kw["model"],
                               _request_id="req_qa_fake", to_dict=lambda: d)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, required=True)
    a = ap.parse_args()
    from api import assist
    from api.main import app

    assert Path(assist.__file__).resolve().is_relative_to(ROOT), "not the scratch copy's api"
    assist.make_client = lambda api_key, s: FakeAnthropic()
    import uvicorn

    uvicorn.run(app, host="127.0.0.1", port=a.port, log_level="info")


if __name__ == "__main__":
    main()
