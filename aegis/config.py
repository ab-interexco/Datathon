"""Load and validate AEGIS settings files (YAML) with pydantic models.

SRS: NFR-01 (settings never in code), FR-GOV-01 (control catalogue), FR-GOV-02 (versions recorded),
FR-EVD-11 (retention from the profile). Decisions D-004 (API) and D-005 (app settings file).

Public API (shared contract, decision D-004):
    load_profile(path) -> Profile
    load_catalogue(path) -> Catalogue
    load_all(profile_path=None, catalogue_path=None) -> tuple[Profile, Catalogue]
    load_app_settings(path=None) -> AppSettings
    ConfigError                      # plain message naming the file and the field

Every loaded object remembers its source file and SHA-256 (``.source_path``, ``.sha256``).
"""
from __future__ import annotations

import os
import re
from datetime import date
from pathlib import Path
from typing import Annotated, Any, Literal, Optional
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import yaml
from pydantic import (
    BaseModel,
    BeforeValidator,
    ConfigDict,
    Field,
    PrivateAttr,
    ValidationError,
    field_validator,
    model_validator,
)

from aegis.io_utils import sha256_file
from aegis.models import SRS_REVIEW_STATUSES

PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_APP_SETTINGS = PROJECT_ROOT / "config" / "app_settings_v1.0.yaml"

PERIOD_RE = re.compile(r"^(\d{4})-Q([1-4])$")

REQUIRED_CONTROL_IDS = (
    "LD-01", "LD-02", "LD-03", "LD-04", "LD-05",
    "DQ-01", "DQ-02", "DQ-03", "DQ-04", "DQ-05",
    "DT-01", "DT-02", "DT-03", "DT-04",
    "EX-01",
    "RV-01", "RV-02", "RV-03",
    "EV-01", "EV-02", "EV-03", "EV-04",
)
CONTROL_FIELDS = (
    "id", "name", "objective", "type", "stage", "data", "fields", "rule", "parameters", "threshold",
    "severity_on_fail", "frequency", "owner", "reviewer_role", "output", "evidence", "on_failure",
    "resolution", "version", "effective_date",
)


class ConfigError(Exception):
    """A settings file is missing, unreadable or invalid. The message names the file and the field."""


# --------------------------------------------------------------------------- helpers
def resolve_path(path: str | Path) -> Path:
    """Resolve a path from a settings file: relative paths are relative to the project root."""
    p = Path(path)
    return p if p.is_absolute() else (PROJECT_ROOT / p)


def period_to_index(period: str) -> int:
    """'2010-Q1' -> 2010*4 + 0. Raises ValueError for a bad period."""
    m = PERIOD_RE.match(str(period))
    if not m:
        raise ValueError(f"'{period}' is not a quarter in the form YYYY-Qn (for example 2024-Q2)")
    return int(m.group(1)) * 4 + int(m.group(2)) - 1


def index_to_period(idx: int) -> str:
    """Inverse of period_to_index: 8040 -> '2010-Q1'."""
    return f"{idx // 4}-Q{idx % 4 + 1}"


def quarter_range(first: str, last: str) -> list[str]:
    """All quarters from first to last inclusive, e.g. ['2010-Q1', ..., '2026-Q2']."""
    a, b = period_to_index(first), period_to_index(last)
    return [index_to_period(i) for i in range(a, b + 1)]


def _to_str(v: Any) -> Any:
    """YAML may read 3.5, 2026-12-14 or 400 as numbers/dates; catalogue text fields keep them as text."""
    if v is None or isinstance(v, str):
        return v
    if isinstance(v, (int, float, date)) and not isinstance(v, bool):
        return v.isoformat() if isinstance(v, date) else str(v)
    return v


# A text setting that YAML may have read as a number or a date (e.g. version: 1.0, date: 2026-12-14).
Text = Annotated[str, BeforeValidator(_to_str)]


class _Cfg(BaseModel):
    """Base for settings sections. Unknown keys are kept (extra='allow') so newer profile versions
    can add parameters without breaking older code; known keys are strictly validated."""

    model_config = ConfigDict(extra="allow", frozen=False)


class _Source(BaseModel):
    """Mixin storing where a settings object was loaded from."""

    _source_path: Optional[Path] = PrivateAttr(default=None)
    _sha256: Optional[str] = PrivateAttr(default=None)
    _raw: Optional[dict] = PrivateAttr(default=None)

    @property
    def source_path(self) -> Optional[Path]:
        return self._source_path

    @property
    def sha256(self) -> Optional[str]:
        return self._sha256

    @property
    def raw(self) -> Optional[dict]:
        """The YAML content as loaded (plain dict), useful for snapshots and reports."""
        return self._raw


# --------------------------------------------------------------------------- profile models
Sev = Literal["High", "Medium", "Low"]


class ProfileMeta(_Cfg):
    id: str = Field(min_length=1)
    version: Text = Field(min_length=1)
    effective_date: Text
    owner_role: str
    description: str = ""



class SourceSpec(_Cfg):
    dataset: str = Field(min_length=1)
    file: str
    member: str
    url: str
    sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    download_date: Text



class Limits(_Cfg):
    min: Optional[float] = None
    max: Optional[float] = None

    @model_validator(mode="after")
    def _min_le_max(self) -> "Limits":
        if self.min is not None and self.max is not None and self.min > self.max:
            raise ValueError(f"min ({self.min}) must not be greater than max ({self.max})")
        return self


class SeriesSpec(_Cfg):
    dataset: str = Field(min_length=1)
    filters: dict[str, str] = Field(min_length=1)
    unit: str = Field(min_length=1)
    label: str = ""
    change: Literal["log_pct", "diff"]
    decimals: int = Field(ge=0, le=12)
    limits: Limits = Field(default_factory=Limits)

    @field_validator("filters", mode="before")
    @classmethod
    def _filters_as_text(cls, v: Any) -> Any:
        if isinstance(v, dict):
            return {str(k): _to_str(val) for k, val in v.items()}
        return v


class Periods(_Cfg):
    first: str
    last: str
    expected_quarters_per_series: int = Field(gt=0)

    @field_validator("first", "last")
    @classmethod
    def _period_format(cls, v: str) -> str:
        period_to_index(v)
        return v

    @model_validator(mode="after")
    def _consistent(self) -> "Periods":
        a, b = period_to_index(self.first), period_to_index(self.last)
        if a > b:
            raise ValueError(f"first period {self.first} is after last period {self.last}")
        n = b - a + 1
        if n != self.expected_quarters_per_series:
            raise ValueError(
                f"expected_quarters_per_series is {self.expected_quarters_per_series} but "
                f"{self.first} to {self.last} contains {n} quarters"
            )
        return self


class LoadSettings(_Cfg):
    required_columns: list[str] = Field(min_length=1)
    period_pattern: str
    expected_rows: int = Field(gt=0)
    row_tolerance_pct: float = Field(ge=0, le=100)
    max_data_age_days: int = Field(gt=0)

    @field_validator("period_pattern")
    @classmethod
    def _regex_ok(cls, v: str) -> str:
        try:
            re.compile(v)
        except re.error as exc:
            raise ValueError(f"not a valid regular expression ({exc})") from exc
        return v


class QualitySettings(_Cfg):
    stop_if_excluded_pct_above: float = Field(ge=0, le=100)


class StaleRule(_Cfg):
    control_id: str
    min_identical: int = Field(ge=2)
    severity: Sev


class CrossSeriesRule(_Cfg):
    control_id: str
    max_implied_gdp_change_pct: float = Field(gt=0)
    severity: Sev


class RuleSettings(_Cfg):
    stale: StaleRule
    cross_series: CrossSeriesRule


class _Windowed(_Cfg):
    window: int = Field(gt=0)
    min_history: int = Field(gt=0)

    @model_validator(mode="after")
    def _window_ge_min(self):
        if self.window < self.min_history:
            raise ValueError(f"window ({self.window}) must be at least min_history ({self.min_history})")
        return self


class RobustZSettings(_Windowed):
    control_id: str
    version: Text
    threshold: float = Field(gt=0)
    high_if_score_at_least: float = Field(gt=0)


    @model_validator(mode="after")
    def _high_ge_threshold(self) -> "RobustZSettings":
        if self.high_if_score_at_least < self.threshold:
            raise ValueError(
                f"high_if_score_at_least ({self.high_if_score_at_least}) must be at least "
                f"threshold ({self.threshold})"
            )
        return self


class ChangepointSettings(_Cfg):
    control_id: str
    version: Text
    algorithm: Literal["pelt", "cusum"]
    model: str = Field(min_length=1)
    penalty: float = Field(gt=0)
    min_size: int = Field(ge=1)
    compare_quarters: int = Field(ge=1)
    min_relative_shift: float = Field(gt=0)
    min_duration_quarters: int = Field(ge=1)
    severity: Sev



class PeerSettings(_Windowed):
    control_id: str
    version: Text
    threshold: float = Field(gt=0)
    severity: Sev



class IForestSettings(_Cfg):
    enabled: bool = False
    version: Text
    n_estimators: int = Field(gt=0)
    contamination: float = Field(gt=0, le=0.5)
    random_seed: int
    # Added for M5 (profile v1.1, detection-scientist, decision D-067). Defaults keep v1.0 loadable;
    # profile v1.1 sets every one of them explicitly.
    control_id: str = "DT-01"
    max_samples: int = Field(default=256, ge=2)        # subsample size per tree (psi)
    score_threshold: Optional[float] = Field(default=None, gt=0, lt=1)  # None -> contamination rule
    severity: Sev = "Low"
    min_history: int = Field(default=12, gt=0)          # complete quarters needed per country
    feature_series: list[str] = Field(default_factory=lambda: ["CREDIT", "RATIO", "GAP"], min_length=1)
    peer_series: Optional[str] = "CREDIT"               # series whose peer deviation is a feature
    usual_range_spreads: float = Field(default=2.0, gt=0)  # usual range = median +/- k x spread



class DetectionSettings(_Cfg):
    rules: RuleSettings
    robust_z: RobustZSettings
    changepoint: ChangepointSettings
    peers: PeerSettings
    iforest: IForestSettings


class RankingSettings(_Cfg):
    severity_weight: dict[str, float]

    @field_validator("severity_weight")
    @classmethod
    def _all_severities(cls, v: dict[str, float]) -> dict[str, float]:
        missing = [s for s in ("High", "Medium", "Low") if s not in v]
        if missing:
            raise ValueError(f"missing weight for severity {', '.join(missing)}")
        return v


class ExplanationSettings(_Cfg):
    max_words: int = Field(gt=0)
    forbidden_words: list[str] = Field(default_factory=list)
    history_quarters_shown: int = Field(ge=0)
    next_quarters_shown: int = Field(ge=0)


class ReviewSettings(_Cfg):
    statuses: list[str]
    feedback_labels: list[str] = Field(min_length=1)
    deferred_escalation_days: int = Field(ge=0)
    timezone: str

    @field_validator("statuses")
    @classmethod
    def _five_statuses(cls, v: list[str]) -> list[str]:
        if len(v) != len(SRS_REVIEW_STATUSES) or set(v) != set(SRS_REVIEW_STATUSES):
            raise ValueError(
                "must list exactly the 5 review statuses: " + ", ".join(SRS_REVIEW_STATUSES)
            )
        return v

    @field_validator("timezone")
    @classmethod
    def _tz_ok(cls, v: str) -> str:
        try:
            ZoneInfo(v)
        except (ZoneInfoNotFoundError, ValueError) as exc:
            raise ValueError(
                f"unknown time zone '{v}' (on Windows install the 'tzdata' package)"
            ) from exc
        return v


class EvidenceSettings(_Cfg):
    completion_threshold_pct: float = Field(ge=0, le=100)
    retention_years: float = Field(gt=0)
    replay_score_tolerance: float = Field(ge=0)
    report_formats: list[str] = Field(default_factory=lambda: ["html"])


class Profile(_Cfg, _Source):
    """The use-case profile (config/profile_bis_credit_v*.yaml)."""

    profile: ProfileMeta
    sources: list[SourceSpec] = Field(min_length=1)
    series: dict[str, SeriesSpec] = Field(min_length=1)
    countries: dict[str, str] = Field(min_length=1)
    periods: Periods
    load: LoadSettings
    quality: QualitySettings
    detection: DetectionSettings
    ranking: RankingSettings
    explanation: ExplanationSettings
    review: ReviewSettings
    evidence: EvidenceSettings
    random_seed: int

    @model_validator(mode="after")
    def _series_datasets_known(self) -> "Profile":
        known = {s.dataset for s in self.sources}
        for name, spec in self.series.items():
            if spec.dataset not in known:
                raise ValueError(
                    f"series {name} uses dataset '{spec.dataset}' which is not listed in sources "
                    f"({', '.join(sorted(known))})"
                )
        return self

    # convenience
    @property
    def version(self) -> str:
        return self.profile.version

    @property
    def id(self) -> str:  # noqa: A003 - mirrors the YAML field
        return self.profile.id

    def expected_periods(self) -> list[str]:
        return quarter_range(self.periods.first, self.periods.last)


# --------------------------------------------------------------------------- catalogue models
class CatalogueMeta(_Cfg):
    version: Text = Field(min_length=1)
    effective_date: Text
    owner_role: str



class Control(_Cfg):
    """One control, with all fields of brief Appendix C.2."""

    id: str = Field(pattern=r"^[A-Z]{2}-\d{2}$")
    name: str
    objective: str
    type: str
    stage: str
    data: str
    fields: str
    rule: str
    parameters: str
    threshold: str
    severity_on_fail: str
    frequency: str
    owner: str
    reviewer_role: str
    output: str
    evidence: str
    on_failure: str
    resolution: str
    version: str
    effective_date: str

    @field_validator(*CONTROL_FIELDS, mode="before")
    @classmethod
    def _as_text(cls, v: Any) -> Any:
        return _to_str(v)

    @model_validator(mode="before")
    @classmethod
    def _no_stray_keys(cls, data: Any) -> Any:
        """Decision D-010: a key that is not an Appendix C.2 field is refused. It usually means an
        unquoted comma split a text value (e.g. 'evidence: a, b, threshold' in a YAML flow map)."""
        if isinstance(data, dict):
            stray = [str(k) for k in data if k not in CONTROL_FIELDS]
            if stray:
                cid = data.get("id", "(no id)")
                raise ValueError(
                    f"control {cid} has unknown field(s) {', '.join(repr(k) for k in stray)}; "
                    "check for unquoted commas in its text values (put the text in quotes)"
                )
        return data


class Catalogue(_Cfg, _Source):
    """The control catalogue (config/control_catalogue_v*.yaml)."""

    catalogue: CatalogueMeta
    severity_levels: dict[str, str] = Field(default_factory=dict)
    controls: list[Control] = Field(min_length=1)

    @field_validator("controls")
    @classmethod
    def _ids(cls, controls: list[Control]) -> list[Control]:
        ids = [c.id for c in controls]
        dups = sorted({i for i in ids if ids.count(i) > 1})
        if dups:
            raise ValueError(f"control IDs must be unique; duplicated: {', '.join(dups)}")
        missing = [i for i in REQUIRED_CONTROL_IDS if i not in ids]
        if missing:
            raise ValueError(f"required controls missing: {', '.join(missing)}")
        return controls

    @property
    def version(self) -> str:
        return self.catalogue.version

    @property
    def warnings(self) -> list[str]:
        """Plain notes about suspicious but accepted content (none today: stray keys are errors)."""
        return []

    def control(self, control_id: str) -> Control:
        for c in self.controls:
            if c.id == control_id:
                return c
        raise KeyError(f"Control {control_id} is not in catalogue v{self.version}")


# --------------------------------------------------------------------------- app settings
class DatasetEntry(_Cfg):
    file: str
    meta: str


class AppSettings(_Cfg, _Source):
    """Application paths (config/app_settings_v1.0.yaml, decision D-005). No sealed paths (D-008)."""

    datasets: dict[str, DatasetEntry] = Field(min_length=1)
    default_profile: str
    catalogue: str
    evidence_checklist: str
    matching_rule: str
    runs_dir: str

    @model_validator(mode="after")
    def _no_sealed_paths(self) -> "AppSettings":
        texts = [self.default_profile, self.catalogue, self.evidence_checklist, self.matching_rule,
                 self.runs_dir]
        for d in self.datasets.values():
            texts += [d.file, d.meta]
        for t in texts:
            parts = {p.lower() for p in Path(t).parts}
            if "sealed" in parts:
                raise ValueError(f"path '{t}' points into the sealed folder; this is not allowed")
        return self

    # resolved paths
    def dataset_file(self, dataset: str) -> Path:
        return resolve_path(self._dataset(dataset).file)

    def dataset_meta(self, dataset: str) -> Path:
        return resolve_path(self._dataset(dataset).meta)

    def _dataset(self, dataset: str) -> DatasetEntry:
        if dataset not in self.datasets:
            raise ConfigError(
                f"Unknown dataset '{dataset}'. Choose one of: {', '.join(self.datasets)} "
                f"(file {self.source_path})"
            )
        return self.datasets[dataset]

    @property
    def runs_path(self) -> Path:
        return resolve_path(self.runs_dir)

    @property
    def profile_path(self) -> Path:
        return resolve_path(self.default_profile)

    @property
    def catalogue_path(self) -> Path:
        return resolve_path(self.catalogue)

    @property
    def checklist_path(self) -> Path:
        return resolve_path(self.evidence_checklist)

    @property
    def matching_rule_path(self) -> Path:
        return resolve_path(self.matching_rule)


# --------------------------------------------------------------------------- loading
def _read_yaml(path: Path, kind: str) -> dict:
    if not path.exists():
        raise ConfigError(f"The {kind} file was not found: {path}")
    if not path.is_file():
        raise ConfigError(f"The {kind} path is not a file: {path}")
    try:
        text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        raise ConfigError(f"The {kind} file {path} could not be read: {exc}") from exc
    try:
        data = yaml.safe_load(text)
    except yaml.YAMLError as exc:
        where = ""
        mark = getattr(exc, "problem_mark", None)
        if mark is not None:
            where = f" (line {mark.line + 1}, column {mark.column + 1})"
        raise ConfigError(f"The {kind} file {path} is not valid YAML{where}: {exc}") from exc
    if not isinstance(data, dict):
        raise ConfigError(f"The {kind} file {path} must contain a set of named settings (a mapping).")
    return data


def _field_path(loc: tuple) -> str:
    out = ""
    for part in loc:
        if isinstance(part, int):
            out += f"[{part}]"
        else:
            out += ("." if out else "") + str(part)
    return out or "(whole file)"


def _format_validation(exc: ValidationError, path: Path, kind: str) -> str:
    lines = [f"The {kind} file {path} has {exc.error_count()} invalid setting(s):"]
    for err in exc.errors():
        field = _field_path(tuple(err.get("loc", ())))
        msg = err.get("msg", "invalid value")
        if msg.startswith("Value error, "):
            msg = msg[len("Value error, "):]
        detail = f"  - field '{field}': {msg}"
        if err.get("type") != "missing" and "input" in err:
            inp = err["input"]
            if not isinstance(inp, (dict, list)):
                detail += f" (found: {inp!r})"
        lines.append(detail)
    return "\n".join(lines)


def _build(model: type[BaseModel], data: dict, path: Path, kind: str):
    try:
        obj = model.model_validate(data)
    except ValidationError as exc:
        raise ConfigError(_format_validation(exc, path, kind)) from exc
    obj._source_path = path
    obj._sha256 = sha256_file(path)
    obj._raw = data
    return obj


def load_profile(path: str | Path) -> Profile:
    """Load and validate a use-case profile. Raises ConfigError with a plain message."""
    p = resolve_path(path)
    return _build(Profile, _read_yaml(p, "profile"), p, "profile")


def load_catalogue(path: str | Path) -> Catalogue:
    """Load and validate a control catalogue. Raises ConfigError with a plain message."""
    p = resolve_path(path)
    return _build(Catalogue, _read_yaml(p, "control catalogue"), p, "control catalogue")


ENV_APP_SETTINGS = "AEGIS_APP_SETTINGS"
ENV_RUNS_DIR = "AEGIS_RUNS_DIR"


def _env(name: str) -> Optional[str]:
    v = os.environ.get(name)
    return v.strip() if v and v.strip() else None


def load_app_settings(path: str | Path | None = None) -> AppSettings:
    """Load the application settings (dataset files, default config files, runs folder).

    Which file (NFR-05, QA defect D-03): ``path`` if given, else the file named by the environment
    variable AEGIS_APP_SETTINGS (absolute or relative to the project root), else
    config/app_settings_v1.0.yaml. Then, if AEGIS_RUNS_DIR is set, it replaces ``runs_dir`` (absolute
    or relative to the project root) whatever the file says. Empty variables are ignored.
    """
    env_file = _env(ENV_APP_SETTINGS)
    if path is not None:
        p = resolve_path(path)
    elif env_file:
        p = resolve_path(env_file)
        if not p.is_file():
            raise ConfigError(
                f"The environment variable {ENV_APP_SETTINGS} points to {p}, which is not a file."
            )
    else:
        p = DEFAULT_APP_SETTINGS
    data = _read_yaml(p, "application settings")
    runs_override = _env(ENV_RUNS_DIR)
    if runs_override:
        data = {**data, "runs_dir": runs_override}
    try:
        return _build(AppSettings, data, p, "application settings")
    except ConfigError as exc:
        if runs_override:
            raise ConfigError(f"{exc}\n  (runs_dir comes from the environment variable "
                              f"{ENV_RUNS_DIR}={runs_override!r})") from exc
        raise


def load_all(
    profile_path: str | Path | None = None, catalogue_path: str | Path | None = None
) -> tuple[Profile, Catalogue]:
    """Load the profile and catalogue; missing paths fall back to the defaults in app settings."""
    if profile_path is None or catalogue_path is None:
        app = load_app_settings()
        profile_path = profile_path if profile_path is not None else app.profile_path
        catalogue_path = catalogue_path if catalogue_path is not None else app.catalogue_path
    return load_profile(profile_path), load_catalogue(catalogue_path)


def load_yaml_version(path: str | Path, section: str | None = None) -> Optional[str]:
    """Read the 'version' of a YAML settings file that has no dedicated model yet (checklist,
    matching rule). Looks at ``<section>.version`` then the top-level ``version``. None if absent."""
    p = resolve_path(path)
    if not p.exists():
        return None
    data = _read_yaml(p, "settings")
    candidates = []
    if section and isinstance(data.get(section), dict):
        candidates.append(data[section].get("version"))
    for v in data.values():
        if isinstance(v, dict) and "version" in v:
            candidates.append(v.get("version"))
    candidates.append(data.get("version"))
    for c in candidates:
        if c is not None:
            return str(c)
    return None


def profile_hash(profile: Profile) -> Optional[str]:
    """SHA-256 of the profile file the object was loaded from."""
    return profile.sha256


def catalogue_hash(catalogue: Catalogue) -> Optional[str]:
    """SHA-256 of the catalogue file the object was loaded from."""
    return catalogue.sha256


__all__ = [
    "PROJECT_ROOT",
    "ConfigError",
    "Profile",
    "Catalogue",
    "Control",
    "AppSettings",
    "load_profile",
    "load_catalogue",
    "load_all",
    "load_app_settings",
    "ENV_APP_SETTINGS",
    "ENV_RUNS_DIR",
    "load_yaml_version",
    "profile_hash",
    "catalogue_hash",
    "resolve_path",
    "quarter_range",
    "period_to_index",
    "index_to_period",
]
