"""Phase 0 tests: configuration loading/validation (NFR-01, FR-GOV-01), run identifiers,
append-only writer (NFR-08 support) and CLI skeleton.

Contract under test: decision D-004 (aegis.config.load_profile / load_catalogue / load_all,
aegis.config.ConfigError). Real config files are never edited: tests mutate tmp copies.
"""
from __future__ import annotations

import inspect
import re
import subprocess
import sys
from datetime import datetime
from pathlib import Path
from typing import Any

import pytest

EXPECTED_CONTROLS = (
    [f"LD-0{i}" for i in range(1, 6)]
    + [f"DQ-0{i}" for i in range(1, 6)]
    + [f"DT-0{i}" for i in range(1, 5)]
    + ["EX-01"]
    + [f"RV-0{i}" for i in range(1, 4)]
    + [f"EV-0{i}" for i in range(1, 5)]
)
SRS_STATUSES = ["New", "Confirmed anomaly", "Expected movement", "False positive", "Deferred"]


def _get(obj: Any, key: str) -> Any:
    """Read a field from a pydantic model or a dict."""
    if isinstance(obj, dict):
        return obj[key]
    return getattr(obj, key)


def _control_ids(catalogue: Any) -> list[str]:
    return [_get(c, "id") for c in _get(catalogue, "controls")]


# ------------------------------------------------------------------ valid files

def test_NFR_01_profile_loads_and_validates(profile_path: Path) -> None:
    from aegis.config import load_profile

    profile = load_profile(profile_path)
    assert _get(_get(profile, "profile"), "version") == "1.0"
    det = _get(profile, "detection")
    rz = _get(det, "robust_z")
    assert float(_get(rz, "threshold")) == 3.5
    assert int(_get(rz, "window")) == 20
    assert list(_get(_get(profile, "review"), "statuses")) == SRS_STATUSES
    assert float(_get(_get(profile, "evidence"), "completion_threshold_pct")) == 95


def test_FR_GOV_01_catalogue_has_all_controls(catalogue_path: Path) -> None:
    from aegis.config import load_catalogue

    catalogue = load_catalogue(catalogue_path)
    assert _get(_get(catalogue, "catalogue"), "version") == "1.1"
    ids = _control_ids(catalogue)
    missing = sorted(set(EXPECTED_CONTROLS) - set(ids))
    assert not missing, f"controls missing from catalogue: {missing}"
    assert len(ids) == len(set(ids)), "duplicate control ids in catalogue"


def test_FR_GOV_01_catalogue_controls_have_brief_fields(catalogue_path: Path) -> None:
    """Brief App. C.2 fields are present on every control."""
    from aegis.config import load_catalogue

    catalogue = load_catalogue(catalogue_path)
    fields = ["id", "name", "objective", "type", "stage", "rule", "threshold", "severity_on_fail",
              "frequency", "owner", "reviewer_role", "output", "evidence", "on_failure", "version"]
    for c in _get(catalogue, "controls"):
        for f in fields:
            assert _get(c, f) not in (None, ""), f"control {_get(c, 'id')} has empty field {f}"


def test_FR_GOV_01_catalogue_entries_have_no_stray_keys(catalogue_path: Path) -> None:
    """Unquoted commas inside YAML flow mappings silently create extra null keys and can
    overwrite real fields (e.g. DT-01 'threshold'). Every control must have the same key set
    and no null values. See qa/DEFECTS.md D-01."""
    import yaml

    with open(catalogue_path, encoding="utf-8") as fh:
        raw = yaml.safe_load(fh)
    reference_keys = set(raw["controls"][0].keys())
    problems = []
    for c in raw["controls"]:
        extra = sorted(set(c) - reference_keys)
        nulls = sorted(k for k, v in c.items() if v is None)
        if extra or nulls:
            problems.append(f"{c['id']}: stray keys {extra}, null fields {nulls}")
    assert not problems, "Catalogue entries mis-parsed (quote values containing commas):\n" + "\n".join(problems)


def test_FR_GOV_01_catalogue_v1_0_refused_stray_keys(catalogue_v1_0_path: Path) -> None:
    """D-010: the provided v1.0 file has unquoted commas -> stray keys -> ConfigError naming them."""
    from aegis.config import ConfigError, load_catalogue

    with pytest.raises(ConfigError) as exc:
        load_catalogue(catalogue_v1_0_path)
    msg = str(exc.value)
    for cid in ("DQ-02", "DQ-03", "DT-01", "DT-04", "EV-03"):
        assert cid in msg, f"ConfigError does not name control {cid}: {msg}"


def test_FR_GOV_01_catalogue_v1_1_restores_full_texts(catalogue_path: Path) -> None:
    """v1.1 = v1.0 with quoting fixed: the texts that were cut are complete again."""
    from aegis.config import load_catalogue

    cat = load_catalogue(catalogue_path)
    by_id = {_get(c, "id"): c for c in _get(cat, "controls")}
    assert _get(by_id["DT-01"], "threshold") == "3.5 (M2); 10% shift (M3)"
    assert _get(by_id["DT-01"], "evidence") == "compared periods, score, threshold, before/after levels"
    assert _get(by_id["DQ-02"], "on_failure").endswith("raise alert")
    assert _get(by_id["DQ-03"], "on_failure").endswith("raise alert")
    assert _get(by_id["DT-04"], "evidence") == "comparison group, peer median, peer values"
    assert _get(by_id["EV-03"], "resolution").endswith("create a new version")


def test_FR_GOV_01_stray_control_key_raises_config_error(tmp_catalogue: Path, mutate_yaml) -> None:
    from aegis.config import ConfigError, load_catalogue

    mutate_yaml(tmp_catalogue, lambda d: d["controls"][0].__setitem__("raise alert", None))
    with pytest.raises(ConfigError):
        load_catalogue(tmp_catalogue)


def _default_profile_version() -> str:
    """Version of the profile named by the real app settings (v1.0 until D-073, v1.1 since)."""
    import yaml

    root = Path(__file__).resolve().parent.parent
    app = yaml.safe_load((root / "config" / "app_settings_v1.0.yaml").read_text(encoding="utf-8"))
    return re.search(r"_v(\d+\.\d+)\.yaml$", app["default_profile"]).group(1)


def test_NFR_01_load_all_defaults(project_root: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from aegis.config import load_all

    monkeypatch.chdir(project_root)
    profile, catalogue = load_all()
    assert _get(_get(profile, "profile"), "version") == _default_profile_version()
    assert _get(_get(catalogue, "catalogue"), "version") == "1.1"


def test_NFR_01_load_all_explicit_paths(tmp_profile: Path, tmp_catalogue: Path) -> None:
    from aegis.config import load_all

    profile, catalogue = load_all(profile_path=tmp_profile, catalogue_path=tmp_catalogue)
    assert _get(_get(profile, "profile"), "version") == "1.0"
    assert set(EXPECTED_CONTROLS) <= set(_control_ids(catalogue))


def test_NFR_01_load_all_from_other_working_directory(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Defaults must not depend on the current directory (Windows users double-click .bat files)."""
    from aegis.config import load_all

    monkeypatch.chdir(tmp_path)
    profile, _ = load_all()
    assert _get(_get(profile, "profile"), "version") == _default_profile_version()


# ------------------------------------------------------------------ ConfigError cases

def test_NFR_01_missing_profile_file_raises_config_error(tmp_path: Path) -> None:
    from aegis.config import ConfigError, load_profile

    with pytest.raises(ConfigError):
        load_profile(tmp_path / "does_not_exist.yaml")


def test_NFR_01_missing_catalogue_file_raises_config_error(tmp_path: Path) -> None:
    from aegis.config import ConfigError, load_catalogue

    with pytest.raises(ConfigError):
        load_catalogue(tmp_path / "does_not_exist.yaml")


def test_NFR_01_invalid_yaml_raises_config_error(tmp_path: Path) -> None:
    from aegis.config import ConfigError, load_profile

    bad = tmp_path / "broken.yaml"
    bad.write_text("profile: [unclosed\n  version: : :\n", encoding="utf-8")
    with pytest.raises(ConfigError):
        load_profile(bad)


def test_NFR_01_missing_required_field_raises_config_error(tmp_profile: Path, mutate_yaml) -> None:
    from aegis.config import ConfigError, load_profile

    mutate_yaml(tmp_profile, lambda d: d["detection"]["robust_z"].pop("threshold"))
    with pytest.raises(ConfigError):
        load_profile(tmp_profile)


def test_NFR_01_missing_required_section_raises_config_error(tmp_profile: Path, mutate_yaml) -> None:
    from aegis.config import ConfigError, load_profile

    mutate_yaml(tmp_profile, lambda d: d.pop("evidence"))
    with pytest.raises(ConfigError):
        load_profile(tmp_profile)


def test_NFR_01_wrong_type_raises_config_error(tmp_profile: Path, mutate_yaml) -> None:
    from aegis.config import ConfigError, load_profile

    mutate_yaml(tmp_profile, lambda d: d["detection"]["robust_z"].__setitem__("threshold", "abc"))
    with pytest.raises(ConfigError) as exc:
        load_profile(tmp_profile)
    msg = str(exc.value)
    # D-004: plain message naming the file and the field
    assert tmp_profile.name in msg, f"message does not name the file: {msg}"
    assert "threshold" in msg, f"message does not name the field: {msg}"


def test_NFR_01_completion_threshold_out_of_range_raises_config_error(tmp_profile: Path, mutate_yaml) -> None:
    from aegis.config import ConfigError, load_profile

    mutate_yaml(tmp_profile, lambda d: d["evidence"].__setitem__("completion_threshold_pct", 150))
    with pytest.raises(ConfigError):
        load_profile(tmp_profile)


def test_NFR_01_window_below_min_history_raises_config_error(tmp_profile: Path, mutate_yaml) -> None:
    from aegis.config import ConfigError, load_profile

    def fn(d: dict) -> None:
        d["detection"]["robust_z"]["window"] = 5
        d["detection"]["robust_z"]["min_history"] = 12

    mutate_yaml(tmp_profile, fn)
    with pytest.raises(ConfigError):
        load_profile(tmp_profile)


def test_NFR_01_peers_window_below_min_history_raises_config_error(tmp_profile: Path, mutate_yaml) -> None:
    from aegis.config import ConfigError, load_profile

    def fn(d: dict) -> None:
        d["detection"]["peers"]["window"] = 5
        d["detection"]["peers"]["min_history"] = 12

    mutate_yaml(tmp_profile, fn)
    with pytest.raises(ConfigError):
        load_profile(tmp_profile)


def test_NFR_01_review_statuses_missing_one_raises_config_error(tmp_profile: Path, mutate_yaml) -> None:
    from aegis.config import ConfigError, load_profile

    mutate_yaml(tmp_profile, lambda d: d["review"]["statuses"].remove("Deferred"))
    with pytest.raises(ConfigError):
        load_profile(tmp_profile)


def test_NFR_01_review_statuses_renamed_raises_config_error(tmp_profile: Path, mutate_yaml) -> None:
    from aegis.config import ConfigError, load_profile

    def fn(d: dict) -> None:
        d["review"]["statuses"] = ["New", "Confirmed error", "Expected movement", "False positive", "Deferred"]

    mutate_yaml(tmp_profile, fn)
    with pytest.raises(ConfigError):
        load_profile(tmp_profile)


def test_FR_GOV_01_catalogue_missing_control_raises_config_error(tmp_catalogue: Path, mutate_yaml) -> None:
    from aegis.config import ConfigError, load_catalogue

    def fn(d: dict) -> None:
        d["controls"] = [c for c in d["controls"] if c["id"] != "EV-02"]

    mutate_yaml(tmp_catalogue, fn)
    with pytest.raises(ConfigError):
        load_catalogue(tmp_catalogue)


def test_FR_GOV_01_catalogue_duplicate_control_raises_config_error(tmp_catalogue: Path, mutate_yaml) -> None:
    from aegis.config import ConfigError, load_catalogue

    mutate_yaml(tmp_catalogue, lambda d: d["controls"].append(dict(d["controls"][0])))
    with pytest.raises(ConfigError):
        load_catalogue(tmp_catalogue)


def test_NFR_01_config_error_is_an_exception() -> None:
    from aegis.config import ConfigError

    assert issubclass(ConfigError, Exception)


# ------------------------------------------------------------------ no hard-coded settings

_SETTING_NAMES = (
    "threshold", "window", "min_history", "penalty", "min_size", "min_identical",
    "max_implied_gdp_change_pct", "min_relative_shift", "min_duration_quarters", "compare_quarters",
    "contamination", "n_estimators", "random_seed", "random_state", "seed", "max_words",
    "high_if_score_at_least", "completion_threshold_pct", "retention_years",
)
_ASSIGN_RE = re.compile(
    r"\b(" + "|".join(_SETTING_NAMES) + r")\s*(?::\s*[\w\[\]|., ]+?)?\s*=\s*-?\d"
)
_FORBIDDEN_FLOATS = {3.5, 7.0, 6.0, 0.1}


def _code_lines(src: str) -> list[tuple[int, str]]:
    """Source lines with comments removed (strings kept but scanned only for assignments)."""
    import io
    import tokenize

    out: dict[int, list[str]] = {}
    try:
        for tok in tokenize.generate_tokens(io.StringIO(src).readline):
            if tok.type in (tokenize.COMMENT, tokenize.STRING, tokenize.NL, tokenize.NEWLINE):
                continue
            out.setdefault(tok.start[0], []).append(tok.string)
    except (tokenize.TokenError, SyntaxError):
        return list(enumerate(src.splitlines(), 1))
    return [(ln, " ".join(parts)) for ln, parts in sorted(out.items())]


def _scan_hardcoded(files: list[Path]) -> list[str]:
    import io
    import tokenize

    hits: list[str] = []
    for f in files:
        src = f.read_text(encoding="utf-8", errors="replace")
        for ln, line in _code_lines(src):
            if _ASSIGN_RE.search(line):
                hits.append(f"{f}:{ln}: setting assigned a literal -> {line.strip()}")
        try:
            for tok in tokenize.generate_tokens(io.StringIO(src).readline):
                if tok.type == tokenize.NUMBER:
                    try:
                        val = float(tok.string)
                    except ValueError:
                        continue
                    if val in _FORBIDDEN_FLOATS and "." in tok.string:
                        hits.append(f"{f}:{tok.start[0]}: bare threshold-like constant {tok.string}")
        except (tokenize.TokenError, SyntaxError):
            pass
    return hits


def test_NFR_01_no_hardcoded_thresholds(project_root: Path) -> None:
    files = [p for d in ("aegis/detection", "aegis/pipeline")
             for p in sorted((project_root / d).rglob("*.py")) if "__pycache__" not in p.parts]
    if not any(p.name != "__init__.py" for p in files):
        pytest.skip("aegis/detection and aegis/pipeline contain no modules yet")
    hits = _scan_hardcoded(files)
    assert not hits, "Settings must come from config (NFR-01):\n" + "\n".join(hits)


def test_NFR_01_hardcoded_scanner_self_test(tmp_path: Path) -> None:
    bad = tmp_path / "bad.py"
    bad.write_text(
        "def f(x, window=20):\n    threshold = 3.5\n    return x > 7.0\n"
        "def g(min_history: int = 12):\n    pass\n",
        encoding="utf-8",
    )
    good = tmp_path / "good.py"
    good.write_text(
        "# threshold = 3.5 in the profile\n"
        "def f(x, cfg):\n    threshold = cfg.threshold\n    window = cfg.window\n"
        "    msg = 'threshold = 3.5'\n    return x[-1:] , 100 * x\n",
        encoding="utf-8",
    )
    hits = "\n".join(_scan_hardcoded([bad]))
    assert "window" in hits and "threshold" in hits and "7.0" in hits and "min_history" in hits
    assert _scan_hardcoded([good]) == []


# ------------------------------------------------------------------ run id

RUN_ID_RE = re.compile(r"^RUN-(\d{8})-(\d{6})-([A-Za-z0-9_]+)-([0-9a-f]{4})$")


@pytest.mark.parametrize("dataset", ["reference", "test"])
def test_NFR_08_run_id_format(dataset: str) -> None:
    from aegis.context import make_run_id

    now = datetime(2026, 12, 14, 15, 30, 12)
    rid = make_run_id(dataset, now)
    m = RUN_ID_RE.match(rid)
    assert m, f"run id {rid!r} does not match RUN-YYYYMMDD-HHMMSS-<dataset>-<4 hex>"
    assert m.group(1) == "20261214" and m.group(2) == "153012"
    assert m.group(3) == dataset


# ------------------------------------------------------------------ append-only writer

def _writer_functions():
    import aegis.io_utils as io_utils

    names = [n for n, f in inspect.getmembers(io_utils, inspect.isfunction)
             if f.__module__ == io_utils.__name__ and n.startswith("write")]
    return io_utils, names


def _call_writer(fn, path: Path) -> None:
    """Call a writer with (path, payload) or (payload, path), whatever its signature is."""
    params = list(inspect.signature(fn).parameters)
    payload: Any = {"a": 1}
    if "text" in fn.__name__ or "str" in fn.__name__:
        payload = "hello\n"
    elif "bytes" in fn.__name__:
        payload = b"hello"
    elif "jsonl" in fn.__name__ or "lines" in fn.__name__:
        payload = [{"a": 1}]
    first = params[0] if params else ""
    if first in ("path", "dest", "target", "file", "filepath", "file_path", "p", "out", "out_path"):
        fn(path, payload)
    else:
        fn(payload, path)


def test_NFR_08_io_utils_writer_refuses_overwrite(tmp_path: Path) -> None:
    io_utils, names = _writer_functions()
    assert names, "aegis.io_utils exposes no write* function"
    for name in names:
        fn = getattr(io_utils, name)
        target = tmp_path / f"{name}.out"
        _call_writer(fn, target)
        assert target.exists(), f"{name} did not create {target}"
        before = target.read_bytes()
        with pytest.raises(FileExistsError):
            _call_writer(fn, target)
        assert target.read_bytes() == before, f"{name} modified the existing file"


def test_NFR_08_copy_file_new_refuses_overwrite(tmp_path: Path) -> None:
    import aegis.io_utils as io_utils

    if not hasattr(io_utils, "copy_file_new"):
        pytest.skip("aegis.io_utils.copy_file_new not provided")
    src = tmp_path / "src.txt"
    src.write_text("v1", encoding="utf-8")
    dst = tmp_path / "dst.txt"
    io_utils.copy_file_new(src, dst)
    assert dst.read_text(encoding="utf-8") == "v1"
    src.write_text("v2", encoding="utf-8")
    with pytest.raises(FileExistsError):
        io_utils.copy_file_new(src, dst)
    assert dst.read_text(encoding="utf-8") == "v1"


def test_NFR_08_append_jsonl_keeps_previous_lines(tmp_path: Path) -> None:
    """Append-only log: a second record is appended, earlier bytes are untouched."""
    import aegis.io_utils as io_utils

    if not hasattr(io_utils, "append_jsonl"):
        pytest.skip("aegis.io_utils.append_jsonl not provided")
    log = tmp_path / "reviews.jsonl"
    io_utils.append_jsonl(log, {"alert_id": "A", "version": 1})
    first = log.read_bytes()
    io_utils.append_jsonl(log, {"alert_id": "A", "version": 2})
    second = log.read_bytes()
    assert second.startswith(first), "append_jsonl rewrote earlier content"
    rows = io_utils.read_jsonl(log)
    assert [r["version"] for r in rows] == [1, 2]


def test_NFR_08_sha256_helper(tmp_path: Path) -> None:
    import hashlib

    import aegis.io_utils as io_utils

    candidates = [n for n in dir(io_utils) if "sha256" in n.lower() and callable(getattr(io_utils, n))]
    assert candidates, "aegis.io_utils has no sha256 helper"
    f = tmp_path / "x.bin"
    f.write_bytes(b"aegis")
    expected = hashlib.sha256(b"aegis").hexdigest()
    fn = getattr(io_utils, sorted(candidates, key=lambda n: ("file" not in n, n))[0])
    assert fn(f) == expected


# ------------------------------------------------------------------ CLI

CLI_COMMANDS = ["run", "replay", "verify", "freeze", "evaluate", "list", "change"]


def test_NFR_08_cli_help_lists_commands(project_root: Path) -> None:
    proc = subprocess.run(
        [sys.executable, "-m", "aegis", "--help"],
        cwd=project_root, capture_output=True, text=True, timeout=120,
    )
    assert proc.returncode == 0, f"exit {proc.returncode}\nstdout:{proc.stdout}\nstderr:{proc.stderr}"
    out = proc.stdout
    for cmd in CLI_COMMANDS:
        assert re.search(rf"\b{cmd}\b", out), f"'{cmd}' not listed in --help output:\n{out}"
