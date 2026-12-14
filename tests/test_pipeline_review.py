"""Stage 5 Review (FR-REV-01..03, RV-01) - validation per status and append-only decisions.

Decisions are recorded in a small synthetic run folder in tmp_path (never in a real run).
"""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from conftest import PROFILE_FILE

RUN_ID = "RUN-20261214-150000-qa-abcd"
ALERT_A = "AN03-DE-CREDIT-2024Q2-M2"
ALERT_B = "AN01-FR-RATIO-2016Q2-M0"
DECIDED = "2026-12-14T15:30:00+01:00"

VALID = {
    "Confirmed anomaly": {"proposed_action": "Ask the data provider to check the quarter"},
    "Expected movement": {"why_valid": "Known methodological break announced by the source"},
    "False positive": {"feedback_label": "genuine_economic_event"},
    "Deferred": {"information_needed": "Revised figure from the source", "follow_up_owner": "Analyst A",
                 "target_review_date": "2026-12-20"},
}
COMMON = {"reviewer_id": "R1", "reason": "Checked against the published release",
          "decided_at": DECIDED}


def _profile():
    from aegis.config import load_profile
    return load_profile(PROFILE_FILE)


def _decision(status: str, alert_id: str = ALERT_A, **over) -> dict:
    d = {"alert_id": alert_id, "status": status, **COMMON, **VALID.get(status, {})}
    d.update(over)
    return {k: v for k, v in d.items() if v is not None}


@pytest.fixture
def run_dir(tmp_path: Path) -> Path:
    d = tmp_path / RUN_ID
    d.mkdir()
    (d / "run.json").write_text(json.dumps({"run_id": RUN_ID, "status": "COMPLETED"}), encoding="utf-8")
    (d / "stage4_alerts.json").write_text(json.dumps({
        "run_id": RUN_ID,
        "alerts": [{"alert_id": ALERT_A, "method": "M2"}, {"alert_id": ALERT_B, "method": "M0"}],
        "groups": []}), encoding="utf-8")
    return d


# ------------------------------------------------------------------ FR-REV-01 / 02 (validation)

def test_FR_REV_01_profile_statuses() -> None:
    assert list(_profile().review.statuses) == ["New", "Confirmed anomaly", "Expected movement",
                                                "False positive", "Deferred"]


@pytest.mark.parametrize("status", list(VALID))
def test_FR_REV_02_complete_decision_is_valid(status: str) -> None:
    from aegis.pipeline.review import validate_decision

    assert validate_decision(_decision(status), _profile()) == []


def _required_cases():
    for status, fields in VALID.items():
        for f in ["reviewer_id", "reason", *fields]:
            yield status, f


@pytest.mark.parametrize("status,field", list(_required_cases()))
def test_FR_REV_02_missing_required_field_refused(status: str, field: str) -> None:
    from aegis.pipeline.review import FIELD_LABELS, validate_decision

    for empty in (None, "", "   "):
        errors = validate_decision(_decision(status, **{field: empty}), _profile())
        assert errors, f"{status}: decision without {field}={empty!r} was accepted"
        assert any(FIELD_LABELS[field] in e for e in errors), f"message does not name {field}: {errors}"


def test_FR_REV_02_status_new_refused() -> None:
    from aegis.pipeline.review import validate_decision

    errors = validate_decision(_decision("New"), _profile())
    assert errors and any("New" in e for e in errors)


def test_FR_REV_02_unknown_status_refused() -> None:
    from aegis.pipeline.review import validate_decision

    assert validate_decision(_decision("Confirmed error"), _profile())
    assert validate_decision(_decision(""), _profile())


def test_FR_REV_02_bad_feedback_label_refused() -> None:
    from aegis.pipeline.review import validate_decision

    errors = validate_decision(_decision("False positive", feedback_label="looks_fine"), _profile())
    assert errors and any("threshold_too_low" in e for e in errors), errors


def test_FR_REV_02_target_date_before_decision_refused() -> None:
    from aegis.pipeline.review import validate_decision

    errors = validate_decision(_decision("Deferred", target_review_date="2026-12-01"), _profile())
    assert errors and any("before" in e.lower() for e in errors), errors
    errors = validate_decision(_decision("Deferred", target_review_date="20/12/2026"), _profile())
    assert errors, "a badly formatted target date was accepted"


def test_FR_REV_02_decided_at_needs_timezone() -> None:
    from aegis.pipeline.review import validate_decision

    assert validate_decision(_decision("Confirmed anomaly", decided_at="2026-12-14T15:30:00"), _profile())
    assert validate_decision(_decision("Confirmed anomaly", decided_at="yesterday"), _profile())


def test_FR_REV_02_record_refuses_incomplete_and_alert_stays_new(run_dir: Path) -> None:
    from aegis.pipeline.review import ReviewValidationError, current_status, record_decision

    for status, fields in VALID.items():
        missing = next(iter(fields))
        with pytest.raises(ReviewValidationError) as exc:
            record_decision(run_dir, _decision(status, **{missing: None}), _profile())
        assert exc.value.errors and str(exc.value).startswith("The decision was not saved")
    assert not (run_dir / "reviews.jsonl").exists() or (run_dir / "reviews.jsonl").read_text() == ""
    assert current_status(run_dir) == {ALERT_A: "New", ALERT_B: "New"}


def test_FR_REV_02_record_refuses_unknown_alert(run_dir: Path) -> None:
    from aegis.pipeline.review import ReviewValidationError, record_decision

    with pytest.raises(ReviewValidationError) as exc:
        record_decision(run_dir, _decision("Confirmed anomaly", alert_id="AN03-XX-CREDIT-2024Q2-M2"),
                        _profile())
    assert any("not part of this run" in e for e in exc.value.errors)


# ------------------------------------------------------------------ FR-REV-03 (append-only)

def test_FR_REV_03_append_only_versions(run_dir: Path) -> None:
    from aegis.pipeline.review import current_status, decision_history, record_decision

    log = run_dir / "reviews.jsonl"
    r1 = record_decision(run_dir, _decision("Deferred"), _profile())
    assert r1.version == 1 and r1.run_id == RUN_ID
    first = log.read_bytes()
    assert current_status(run_dir)[ALERT_A] == "Deferred"

    r2 = record_decision(run_dir, _decision("Confirmed anomaly", decided_at="2026-12-15T09:00:00+01:00"),
                         _profile())
    assert r2.version == 2
    second = log.read_bytes()
    assert second.startswith(first), "the first decision line was rewritten"
    assert len(second.splitlines()) == 2

    rb = record_decision(run_dir, _decision("False positive", alert_id=ALERT_B), _profile())
    assert rb.version == 1, "version numbers are per alert"
    assert log.read_bytes().startswith(second)

    st = current_status(run_dir)
    assert st == {ALERT_A: "Confirmed anomaly", ALERT_B: "False positive"}
    hist = decision_history(run_dir, ALERT_A)
    assert [h["version"] for h in hist] == [1, 2]
    assert [h["status"] for h in hist] == ["Deferred", "Confirmed anomaly"]


def test_FR_REV_03_decided_at_defaults_to_paris_time(run_dir: Path) -> None:
    from aegis.pipeline.review import record_decision

    d = _decision("Expected movement")
    d.pop("decided_at")
    rec = record_decision(run_dir, d, _profile())
    assert rec.decided_at[-6:] in ("+01:00", "+02:00"), rec.decided_at


def test_FR_REV_05_overdue_deferred_reminder(run_dir: Path) -> None:
    from datetime import date

    from aegis.pipeline.review import record_decision, review_reminders

    record_decision(run_dir, _decision("Deferred"), _profile())  # target 2026-12-20
    assert review_reminders(run_dir, _profile(), today=date(2026, 12, 19)) == []
    r = review_reminders(run_dir, _profile(), today=date(2026, 12, 25))
    assert len(r) == 1 and r[0]["days_overdue"] == 5 and r[0]["escalate"] is False
    r = review_reminders(run_dir, _profile(), today=date(2027, 1, 10))
    assert r[0]["escalate"] is True  # > 14 days overdue


def test_FR_REV_06_feedback_csv(run_dir: Path) -> None:
    from aegis.pipeline.review import feedback_csv_text, record_decision

    record_decision(run_dir, _decision("False positive"), _profile())
    text = feedback_csv_text(run_dir)
    lines = text.strip().splitlines()
    assert lines[0] == "alert_id,method,status,feedback_label"
    assert lines[1] == f"{ALERT_A},M2,False positive,genuine_economic_event"
