"""AEGIS data contracts (technical design section 5).

All stages, the evidence pack, the CLI and the UI exchange these pydantic v2 models.
Every model round-trips through JSON: ``Model.model_validate(m.model_dump(mode="json")) == m``.

SRS: NFR-02 (typed stage inputs/outputs), FR-EXP-01 (alert fields), FR-REV-01/02 (review decision),
FR-DET-08 (alert groups, decision D-006), FR-EVD-11 / FR-GOV-02 (run identity).

Reminder: an Alert is a possible issue that needs review, never a confirmed error.

The lists of review statuses and feedback labels used to VALIDATE decisions come from the profile
(``review.statuses`` / ``review.feedback_labels``); the constants below only name the codes.
"""
from __future__ import annotations

from datetime import date
from typing import Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator

# --------------------------------------------------------------------------- constants
# Check results
CHECK_RESULTS = ("PASS", "WARN", "FAIL")
CheckResultValue = Literal["PASS", "WARN", "FAIL"]

# Severities
SEVERITIES = ("High", "Medium", "Low")
Severity = Literal["High", "Medium", "Low"]

# Run statuses (FR-LOAD-04, FR-EVD-12)
RUN_RUNNING = "RUNNING"
RUN_COMPLETED = "COMPLETED"
RUN_FAILED_LOAD = "FAILED_LOAD"
RUN_FAILED_QUALITY = "FAILED_QUALITY"
RUN_FAILED_DETECT = "FAILED_DETECT"
RUN_FAILED_EXPLAIN = "FAILED_EXPLAIN"
RUN_FAILED_EVIDENCE = "FAILED_EVIDENCE"
RUN_STATUSES = (
    RUN_RUNNING,
    RUN_COMPLETED,
    RUN_FAILED_LOAD,
    RUN_FAILED_QUALITY,
    RUN_FAILED_DETECT,
    RUN_FAILED_EXPLAIN,
    RUN_FAILED_EVIDENCE,
)
RunStatus = Literal[
    "RUNNING",
    "COMPLETED",
    "FAILED_LOAD",
    "FAILED_QUALITY",
    "FAILED_DETECT",
    "FAILED_EXPLAIN",
    "FAILED_EVIDENCE",
]
# Stage name -> failure status
STAGE_FAILURE_STATUS = {
    "load": RUN_FAILED_LOAD,
    "quality": RUN_FAILED_QUALITY,
    "detect": RUN_FAILED_DETECT,
    "explain": RUN_FAILED_EXPLAIN,
    "evidence": RUN_FAILED_EVIDENCE,
}

# Evidence pack status (FR-EVD-05)
EVIDENCE_COMPLETE = "COMPLETE"
EVIDENCE_INCOMPLETE = "INCOMPLETE"
EVIDENCE_STATUSES = (EVIDENCE_COMPLETE, EVIDENCE_INCOMPLETE)

# Explanation status (FR-EXP-05)
EXPLANATION_STATUSES = ("COMPLETE", "INCOMPLETE")

# Anomaly codes (brief Appendix A)
ANOMALY_CODES: dict[str, str] = {
    "AN01": "Missing data",
    "AN02": "Duplicate record",
    "AN03": "Unusual single value (spike, drop or out of limits)",
    "AN04": "Persistent level shift",
    "AN05": "Stale series",
    "AN06": "Peer divergence",
    "AN07": "Cross-series inconsistency",
    "AN08": "Evidence gap",
}

# Reason codes (technical design section 5)
REASON_MISSING_PERIOD = "MISSING_PERIOD"
REASON_MISSING_VALUE = "MISSING_VALUE"
REASON_DUPLICATE = "DUPLICATE"
REASON_OUT_OF_LIMITS = "OUT_OF_LIMITS"
REASON_POINT_SPIKE = "POINT_SPIKE"
REASON_POINT_DROP = "POINT_DROP"
REASON_PERSISTENT_SHIFT = "PERSISTENT_SHIFT"
REASON_STALE_SERIES = "STALE_SERIES"
REASON_PEER_DIVERGENCE = "PEER_DIVERGENCE"
REASON_CROSS_SERIES = "CROSS_SERIES_INCONSISTENCY"
REASON_EVIDENCE_GAP = "EVIDENCE_GAP"
# M5 isolation forest (decision D-067): an unusual combination of a country's quarterly movements.
REASON_UNUSUAL_COMBINATION = "UNUSUAL_COMBINATION"
REASON_CODES = (
    REASON_MISSING_PERIOD,
    REASON_MISSING_VALUE,
    REASON_DUPLICATE,
    REASON_OUT_OF_LIMITS,
    REASON_POINT_SPIKE,
    REASON_POINT_DROP,
    REASON_PERSISTENT_SHIFT,
    REASON_STALE_SERIES,
    REASON_PEER_DIVERGENCE,
    REASON_CROSS_SERIES,
    REASON_EVIDENCE_GAP,
    REASON_UNUSUAL_COMBINATION,
)
# Reason code -> anomaly code. Appendix A has no own code for an out-of-limits value (DQ-03); it is an
# unusual single value, so it is filed under AN03 with its own reason code OUT_OF_LIMITS.
REASON_TO_ANOMALY: dict[str, str] = {
    REASON_MISSING_PERIOD: "AN01",
    REASON_MISSING_VALUE: "AN01",
    REASON_DUPLICATE: "AN02",
    REASON_OUT_OF_LIMITS: "AN03",
    REASON_POINT_SPIKE: "AN03",
    REASON_POINT_DROP: "AN03",
    REASON_PERSISTENT_SHIFT: "AN04",
    REASON_STALE_SERIES: "AN05",
    REASON_PEER_DIVERGENCE: "AN06",
    REASON_CROSS_SERIES: "AN07",
    REASON_EVIDENCE_GAP: "AN08",
    # M5 (D-067): filed under AN03 "unusual single value" of control DT-01 "Unusual change": the
    # country-quarter is unusual as a whole, the alert sits on the series that stands out most.
    REASON_UNUSUAL_COMBINATION: "AN03",
}

# Method codes (technical design section 4)
METHOD_CODES: dict[str, str] = {
    "M0": "Data-quality rules",
    "M1": "Rule checks (stale series, cross-series)",
    "M2": "Robust z-score",
    "M3": "Change-point (PELT)",
    "M4": "Peer divergence",
    "M5": "Isolation forest (optional)",
    "EV": "Evidence checks",
}

# Review statuses as named in the SRS (FR-REV-01). Validation uses profile.review.statuses.
REVIEW_STATUS_NEW = "New"
REVIEW_STATUS_CONFIRMED = "Confirmed anomaly"
REVIEW_STATUS_EXPECTED = "Expected movement"
REVIEW_STATUS_FALSE_POSITIVE = "False positive"
REVIEW_STATUS_DEFERRED = "Deferred"
SRS_REVIEW_STATUSES = (
    REVIEW_STATUS_NEW,
    REVIEW_STATUS_CONFIRMED,
    REVIEW_STATUS_EXPECTED,
    REVIEW_STATUS_FALSE_POSITIVE,
    REVIEW_STATUS_DEFERRED,
)
ReviewStatus = Literal["New", "Confirmed anomaly", "Expected movement", "False positive", "Deferred"]

# Run-level alert identity for AN08 (decision D-007)
RUN_LEVEL_SERIES_ID = "RUN.EVIDENCE"
RUN_LEVEL_COUNTRY = "RUN"
RUN_LEVEL_SERIES = "EVIDENCE"
RUN_LEVEL_PERIOD = "N/A"


# --------------------------------------------------------------------------- identifiers
def period_nodash(period: str) -> str:
    """'2024-Q2' -> '2024Q2' (used in alert and group IDs, FR-EXP-02)."""
    return period.replace("-", "")


def make_alert_id(anomaly_code: str, country: str, series: str, period: str, method: str) -> str:
    """Deterministic, run-independent alert ID: ``AN03-DE-CREDIT-2024Q2-M2`` (FR-EXP-02)."""
    return f"{anomaly_code}-{country}-{series}-{period_nodash(period)}-{method}"


def make_group_id(country: str, series: str, period: str) -> str:
    """Alert group ID: ``G-DE-CREDIT-2024Q2`` (FR-EXP-02, FR-DET-08)."""
    return f"G-{country}-{series}-{period_nodash(period)}"


# --------------------------------------------------------------------------- models
class _Model(BaseModel):
    model_config = ConfigDict(extra="forbid", validate_assignment=True)


class CheckResult(_Model):
    """Result of one control (LD-*, DQ-*, DT-*, EX-01, EV-*): PASS / WARN / FAIL with a plain detail."""

    control_id: str
    name: str
    result: CheckResultValue
    detail: str
    affected: list[dict] = Field(default_factory=list)


class Observation(_Model):
    """One data point shown as support for an alert (FR-EXP-04)."""

    series_id: str
    period: str
    value: Optional[float] = None


class Alert(_Model):
    """A possible issue found by a check or a method (FR-EXP-01). Never a confirmed error."""

    alert_id: str
    group_id: str
    run_id: str
    series_id: str
    country: str
    series: str
    period: str
    observed_value: Optional[float] = None
    method: str
    method_version: str
    control_id: str
    anomaly_code: str  # AN01..AN08
    reason_code: str  # one of REASON_CODES
    score: Optional[float] = None
    threshold: Optional[float] = None
    severity: Severity
    rank: Optional[int] = None
    expected_range: Optional[tuple[float, float]] = None
    comparison_group: Optional[list[str]] = None
    reference_values: Optional[dict] = None
    supporting_observations: list[Observation]
    triggering_factors: list[str]
    summary: str  # <= profile.explanation.max_words words
    explanation_status: Literal["COMPLETE", "INCOMPLETE"] = "COMPLETE"
    review_status: ReviewStatus = "New"


class AlertGroup(_Model):
    """Alerts on the same series_id + period, ranked together (FR-DET-08, decision D-006)."""

    group_id: str
    series_id: str
    country: str
    series: str
    period: str
    rank: int
    severity: Severity
    max_norm_score: Optional[float] = None  # max(score / threshold) over the group's alerts
    methods: list[str]
    alert_ids: list[str]


class ReviewDecision(_Model):
    """One human review decision, appended to reviews.jsonl (FR-REV-02, FR-REV-03).

    Required fields per status are checked by ``aegis.pipeline.review.validate_decision`` using the
    profile's review settings, not by this model.
    """

    alert_id: str
    run_id: str
    version: int = Field(ge=1)
    status: str
    reviewer_id: str
    decided_at: str  # ISO 8601 timestamp, Europe/Paris
    reason: str
    proposed_action: Optional[str] = None
    why_valid: Optional[str] = None
    feedback_label: Optional[str] = None
    information_needed: Optional[str] = None
    follow_up_owner: Optional[str] = None
    target_review_date: Optional[str] = None


class RunRequest(_Model):
    """What to run (used by the UI, the CLI and replay; NFR-02)."""

    dataset: str  # key of app_settings.datasets: "reference" or "test"
    profile_path: Optional[str] = None
    catalogue_path: Optional[str] = None
    run_by: str = "cli"
    input_path: Optional[str] = None  # override of the dataset file (replay uses the saved input copy)
    meta_path: Optional[str] = None  # dataset meta (LD-03/LD-05); default: <stem>.meta.json next to
    #                                  input_path, else the meta of the dataset in app settings
    config_dir: Optional[str] = None  # replay: folder holding a config_snapshot
    replay_of: Optional[str] = None  # replay: run_id of the original run
    runs_dir: Optional[str] = None  # folder where the new run folder is created (default: app
    #                                 settings runs folder; replay passes the original run's parent)


class RunIdentity(_Model):
    """Content of runs/<run_id>/run.json (brief App. B 'Run identity'; FR-EVD-11, FR-GOV-02)."""

    run_id: str
    started_at: str  # ISO 8601, profile timezone
    ended_at: Optional[str] = None
    run_by: str
    dataset: str
    dataset_file: str
    status: RunStatus
    profile_id: str
    profile_version: str
    catalogue_version: str
    checklist_version: Optional[str] = None
    aegis_version: str
    retention_years: float
    retention_until: date
    replay_of: Optional[str] = None


def _zero_severity_counts() -> dict[str, int]:
    return {s: 0 for s in SEVERITIES}


class RunResult(_Model):
    """What run(request) returns to the UI and the CLI. Zero counts are written as 0 (FR-EVD-04)."""

    run_id: str
    status: RunStatus
    run_dir: str
    rows_loaded: int = 0
    checks_passed: int = 0
    checks_warned: int = 0
    checks_failed: int = 0
    alerts_total: int = 0
    alerts_by_severity: dict[str, int] = Field(default_factory=_zero_severity_counts)
    evidence_version: Optional[int] = None
    completion_pct: Optional[float] = None
    evidence_status: Optional[Literal["COMPLETE", "INCOMPLETE"]] = None
    message: str = ""

    @field_validator("alerts_by_severity")
    @classmethod
    def _fill_zero_severities(cls, v: dict[str, int]) -> dict[str, int]:
        out = _zero_severity_counts()
        out.update({k: int(n) for k, n in v.items()})
        return out


__all__ = [
    "CheckResult",
    "Observation",
    "Alert",
    "AlertGroup",
    "ReviewDecision",
    "RunRequest",
    "RunIdentity",
    "RunResult",
    "make_alert_id",
    "make_group_id",
    "period_nodash",
]
