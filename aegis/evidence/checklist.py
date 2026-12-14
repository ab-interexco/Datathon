"""Evidence checklist: one item per field per record, completion %, exclusions, blockers.

SRS: FR-EVD-03 (versioned checklist, one item per field per record), FR-EVD-04 (completion =
100 x complete applicable items / applicable items; exclusions only with a reason; zeros written),
FR-EVD-05 (EV-01 >= threshold; EV-02 blockers; any missing required item -> INCOMPLETE),
FR-EXP-05 (an INCOMPLETE explanation counts as an evidence gap), FR-EVD-11 (retention from profile).
Settings: config/evidence_checklist_v1.0.yaml (technical design section 6.1).

Item status: COMPLETE, MISSING or EXCLUDED (with reason). Item IDs look like
``alerts.AN03-DE-CREDIT-2024Q2-M2.score`` or ``file_index.file.stage1_load.json``.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Optional

from aegis import io_utils
from aegis.config import ConfigError
from aegis.evidence.manifest import sha256_prefix
from aegis.evidence.runstate import RunState

COMPLETE = "COMPLETE"
MISSING = "MISSING"
EXCLUDED = "EXCLUDED"
PACK_COMPLETE = "COMPLETE"
PACK_INCOMPLETE = "INCOMPLETE"


# --------------------------------------------------------------------------- loading
def validate_checklist(data: dict, source: str = "evidence checklist") -> dict:
    """Minimal structure check of a checklist mapping; raises ConfigError with a plain message."""
    meta = data.get("checklist")
    if not isinstance(meta, dict) or not meta.get("version"):
        raise ConfigError(f"The {source} has no 'checklist.version'.")
    if not isinstance(data.get("sections"), list) or not data["sections"]:
        raise ConfigError(f"The {source} has no 'sections' list.")
    for s in data["sections"]:
        if not isinstance(s, dict) or not s.get("id") or not isinstance(s.get("items"), list):
            raise ConfigError(f"The {source} has a section without 'id' or 'items': {s!r}")
        for it in s["items"]:
            if not isinstance(it, dict) or not it.get("field"):
                raise ConfigError(f"The {source} section '{s.get('id')}' has an item without 'field'.")
    if not isinstance(data.get("blockers"), list):
        raise ConfigError(f"The {source} has no 'blockers' list (EV-02).")
    return data


def checklist_meta(data: dict) -> dict:
    meta = data.get("checklist") or {}
    return {
        "id": str(meta.get("id", "")),
        "version": str(meta.get("version", "")),
        "effective_date": str(meta.get("effective_date", "")),
    }


# --------------------------------------------------------------------------- helpers
def present(value: Any) -> bool:
    """A field is present when it is not None, not blank text and not an empty list/dict."""
    if value is None:
        return False
    if isinstance(value, str):
        return value.strip() != ""
    if isinstance(value, (list, dict, tuple)):
        return len(value) > 0
    return True


def method_code(method: Any) -> str:
    """'M2' from 'M2', 'M2_ROBUST_Z' or 'M2_ROBUST_Z v1.0'."""
    return str(method or "").split("_")[0].split(" ")[0]


def word_count(text: str) -> int:
    return len(str(text or "").split())


@dataclass
class Generated:
    """What the evidence builder has produced for this version (known before writing)."""

    evidence_version: int
    report_html: bool = False
    report_pdf: bool = False
    alerts_dataset: bool = False
    summary_metrics: bool = False
    reproduce_md: bool = False
    environment: Optional[dict] = None
    manifest_entries: list[dict] = field(default_factory=list)  # entries of existing run files
    missing_files: list[dict] = field(default_factory=list)  # expected but absent (rel, label)
    previous_manifests: dict[int, dict] = field(default_factory=dict)  # version -> manifest


# --------------------------------------------------------------------------- evaluator
class ChecklistEvaluator:
    """Evaluates every checklist item on a RunState (EV-01, EV-02)."""

    def __init__(self, checklist: dict, state: RunState, gen: Generated, threshold_pct: float,
                 max_words: Optional[int]):
        self.cl = checklist
        self.state = state
        self.gen = gen
        self.threshold = float(threshold_pct)
        self.max_words = max_words
        app = checklist.get("applicability") or {}
        self.random_methods = set(app.get("random_methods") or [])
        self.no_window = set(app.get("methods_without_history_window") or [])
        self.no_score = set(app.get("methods_without_score") or [])
        self.stages = list(app.get("logged_stages") or [])
        self.required_status = str(app.get("required_run_status") or "COMPLETED")
        self.review_base = list(app.get("review_base_fields") or [])
        self.review_specific = dict(app.get("review_status_fields") or {})
        self.formats_available = set(app.get("report_formats_available") or ["html"])
        self.reasons = dict(checklist.get("exclusion_reasons") or {})
        self.append_only = set(checklist.get("append_only_files") or [])
        self.items: list[dict] = []
        self.exclusions: list[dict] = []

    # ---- recording
    def _add(self, section: dict, record: str, item: dict, status: str, detail: str = "",
             field_name: Optional[str] = None) -> None:
        fname = field_name or item["field"]
        rec = {
            "item_id": f"{section['id']}.{record}.{fname}",
            "section": section["id"],
            "appendix_b": section.get("appendix_b", ""),
            "record": record,
            "field": fname,
            "label": item.get("label", fname),
            "status": status,
            "required": bool(item.get("required", True)),
            "blocker": item.get("blocker"),
            "detail": detail,
        }
        self.items.append(rec)
        if status == EXCLUDED:
            self.exclusions.append({k: rec[k] for k in ("item_id", "section", "record", "field")}
                                   | {"reason": detail})

    def _exclude(self, section: dict, record: str, item: dict, reason_key: str,
                 field_name: Optional[str] = None) -> None:
        self._add(section, record, item, EXCLUDED,
                  self.reasons.get(reason_key, reason_key), field_name)

    def _ok(self, section, record, item, ok: bool, detail_ok: str = "", detail_missing: str = "",
            field_name: Optional[str] = None) -> None:
        self._add(section, record, item, COMPLETE if ok else MISSING,
                  detail_ok if ok else detail_missing, field_name)

    def _source_missing_detail(self, rel: str) -> str:
        err = self.state.read_errors.get(rel)
        return f"{rel} {err}" if err else f"{rel} not found"

    # ---- main
    def run(self) -> None:
        for section in self.cl.get("sections", []):
            handler = getattr(self, f"_section_{section['id']}", None)
            if handler is None:
                self._generic_run_section(section)
            else:
                handler(section)

    # ---- run identity -------------------------------------------------------------------------
    def _section_run_identity(self, s: dict) -> None:
        rj = self.state.run_json
        for it in s["items"]:
            if not isinstance(rj, dict):
                self._add(s, "run", it, MISSING, self._source_missing_detail("run.json"))
                continue
            chk = it.get("check")
            f = it["field"]
            if chk == "run_completed":
                st = rj.get("status")
                self._ok(s, "run", it, st == self.required_status, f"Status {st}",
                         f"Run status is {st or 'not recorded'}, not {self.required_status}")
            elif chk == "retention_matches_profile":
                prof = self.state.profile
                want = None if prof is None else float(prof.evidence.retention_years)
                have = rj.get("retention_years")
                ok = have is not None and present(rj.get("retention_until")) and (
                    want is None or float(have) == want)
                self._ok(s, "run", it, ok,
                         f"{have} years, until {rj.get('retention_until')}",
                         f"Retention {have!r} does not match the profile value {want!r} or no end date")
            else:
                v = rj.get(f)
                self._ok(s, "run", it, present(v), str(v), f"'{f}' is empty in run.json")

    # ---- input ----------------------------------------------------------------------------------
    def _section_input(self, s: dict) -> None:
        st1 = self.state.stage1
        for it in s["items"]:
            if it.get("check") == "input_copy":
                ok, detail = self._check_input_copy()
                self._ok(s, "run", it, ok, detail, detail)
                continue
            if not isinstance(st1, dict):
                self._add(s, "run", it, MISSING, self._source_missing_detail("stage1_load.json"))
                continue
            v = st1.get(it["field"])
            self._ok(s, "run", it, present(v), _short(v), f"'{it['field']}' is empty in stage1_load.json")

    def _check_input_copy(self) -> tuple[bool, str]:
        st = self.state
        if not st.input_files:
            return False, "No saved copy of the input file in input/"
        problems = []
        for rel in st.input_files:
            p = st.run_dir / rel
            digest = io_utils.sha256_file(p)
            hp = p.with_name(p.name + ".sha256")
            if not hp.is_file():
                problems.append(f"{rel}: hash file missing")
                continue
            recorded = (hp.read_text(encoding="utf-8").split() or [""])[0]
            if recorded != digest:
                problems.append(f"{rel}: hash does not match its .sha256 file")
            s1 = (st.stage1 or {}).get("sha256") if isinstance(st.stage1, dict) else None
            if s1 and Path(rel).name == (st.stage1 or {}).get("file_name") and s1 != digest:
                problems.append(f"{rel}: hash differs from stage1_load.json")
        if problems:
            return False, "; ".join(problems)
        return True, f"{len(st.input_files)} input file(s) saved with matching SHA-256"

    # ---- configuration --------------------------------------------------------------------------
    def _section_configuration(self, s: dict) -> None:
        st = self.state
        sp = st.snapshot_profile
        sc = st.snapshot_catalogue
        rj = st.run_json if isinstance(st.run_json, dict) else {}
        no_prof = self._source_missing_detail(st.snapshot_files.get("profile") or "config_snapshot/profile_*.yaml")
        for it in s["items"]:
            chk = it.get("check")
            if chk == "profile_version":
                if sp is None:
                    self._add(s, "run", it, MISSING, no_prof)
                else:
                    ok = not rj.get("profile_version") or str(rj["profile_version"]) == sp.version
                    self._ok(s, "run", it, ok, f"{sp.id} v{sp.version}",
                             f"run.json says v{rj.get('profile_version')} but the copy is v{sp.version}")
            elif chk == "catalogue_version":
                if sc is None:
                    self._add(s, "run", it, MISSING, self._source_missing_detail(
                        st.snapshot_files.get("catalogue") or "config_snapshot/control_catalogue_*.yaml"))
                else:
                    ok = not rj.get("catalogue_version") or str(rj["catalogue_version"]) == sc.version
                    self._ok(s, "run", it, ok, f"v{sc.version}",
                             f"run.json says v{rj.get('catalogue_version')} but the copy is v{sc.version}")
            elif chk == "checklist_version":
                v = rj.get("checklist_version")
                ok = present(v) and bool(st.snapshot_files.get("checklist"))
                self._ok(s, "run", it, ok, f"v{v}",
                         "Checklist version not recorded in run.json or no checklist copy in config_snapshot/")
            elif chk == "thresholds":
                if sp is None:
                    self._add(s, "run", it, MISSING, no_prof)
                else:
                    d = sp.detection
                    detail = (f"robust z {d.robust_z.threshold}, shift {d.changepoint.min_relative_shift}, "
                              f"peers {d.peers.threshold}, stale {d.rules.stale.min_identical}, "
                              f"implied GDP {d.rules.cross_series.max_implied_gdp_change_pct}%, "
                              f"evidence {sp.evidence.completion_threshold_pct}%")
                    self._add(s, "run", it, COMPLETE, detail)
            elif chk == "countries":
                self._ok(s, "run", it, sp is not None and present(sp.countries),
                         ", ".join(sp.countries) if sp else "", no_prof)
            elif chk == "series":
                self._ok(s, "run", it, sp is not None and present(sp.series),
                         ", ".join(sp.series) if sp else "", no_prof)
            elif chk == "config_snapshot":
                ok = sp is not None and sc is not None
                self._ok(s, "run", it, ok,
                         f"{st.snapshot_files.get('profile')}, {st.snapshot_files.get('catalogue')}",
                         "Profile and/or control catalogue copy missing or invalid in config_snapshot/")
            else:
                self._add(s, "run", it, MISSING, f"Unknown check '{chk}'")

    # ---- model (per method) ---------------------------------------------------------------------
    def _expected_methods(self) -> list[str]:
        prof = self.state.snapshot_profile or self.state.profile
        if prof is None:
            return []
        out = ["M1", "M2", "M3", "M4"]
        if getattr(prof.detection.iforest, "enabled", False):
            out.append("M5")
        return out

    def _section_model(self, s: dict) -> None:
        me = self.state.model_evidence
        if me is None:
            self._add(s, "source", {"field": "model_evidence", "label": "Model evidence file"},
                      MISSING, self._source_missing_detail("model_evidence.json"))
            return
        seen = set()
        for i, rec in enumerate(me):
            if not isinstance(rec, dict):
                continue
            code = method_code(rec.get("method"))
            seen.add(code)
            record = code or f"entry{i + 1}"
            if record in {x["record"] for x in self.items if x["section"] == s["id"]}:
                record = f"{record}#{i + 1}"
            for it in s["items"]:
                f = it["field"]
                v = rec.get(f)
                excl = it.get("exclude_if")
                if not present(v) and excl == "history_window_rule" and code in self.no_window:
                    self._exclude(s, record, it, excl)
                elif not present(v) and excl == "seed_not_random" and code not in self.random_methods:
                    self._exclude(s, record, it, excl)
                else:
                    self._ok(s, record, it, present(v), _short(v), f"'{f}' missing for method {record}")
        for code in self._expected_methods():
            if code not in seen:
                self._add(s, code, {"field": "record", "label": "Method evidence record"}, MISSING,
                          f"Method {code} is enabled in the profile but has no entry in model_evidence.json")

    # ---- execution ------------------------------------------------------------------------------
    def _section_execution(self, s: dict) -> None:
        st = self.state
        log = st.log
        for it in s["items"]:
            chk = it.get("check")
            if chk == "step_log":
                for stage in self.stages:
                    if log is None:
                        self._add(s, stage, it, MISSING, self._source_missing_detail("execution_log.jsonl"))
                        continue
                    ev = {r.get("event") for r in log if isinstance(r, dict) and r.get("stage") == stage}
                    ok = "start" in ev and ("end" in ev or "failure" in ev)
                    self._ok(s, stage, it, ok, "start and " + ("end" if "end" in ev else "failure") + " logged",
                             f"Stage '{stage}' has no start/end record in execution_log.jsonl")
            elif chk == "row_counts_load":
                v = (st.stage1 or {}).get("row_count") if isinstance(st.stage1, dict) else None
                self._ok(s, "run", it, isinstance(v, int), f"{v} rows",
                         self._source_missing_detail("stage1_load.json") if st.stage1 is None
                         else "row_count missing in stage1_load.json")
            elif chk == "row_counts_quality":
                c = (st.stage2 or {}).get("counts") if isinstance(st.stage2, dict) else None
                keys = ("rows_in", "rows_excluded", "rows_passed")
                ok = isinstance(c, dict) and all(isinstance(c.get(k), int) for k in keys)
                self._ok(s, "run", it, ok,
                         ", ".join(f"{k} {c.get(k)}" for k in keys) if ok else "",
                         self._source_missing_detail("stage2_quality.json") if st.stage2 is None
                         else "counts rows_in / rows_excluded / rows_passed missing")
            elif chk in ("control_results_load", "control_results_quality"):
                src = st.stage1 if chk.endswith("load") else st.stage2
                rel = "stage1_load.json" if chk.endswith("load") else "stage2_quality.json"
                checks = (src or {}).get("checks") if isinstance(src, dict) else None
                ok = isinstance(checks, list) and len(checks) > 0 and all(
                    isinstance(c, dict) and c.get("control_id") and c.get("result") for c in checks)
                self._ok(s, "run", it, ok, f"{len(checks or [])} control results",
                         self._source_missing_detail(rel) if src is None else "no control results recorded")
            elif chk == "control_results_detect":
                st3 = st.stage3
                ok = isinstance(st3, dict) and present(st3.get("methods_run")) and isinstance(
                    st3.get("skipped", []), list)
                self._ok(s, "run", it, ok,
                         f"methods run {st3.get('methods_run')}, skipped {len(st3.get('skipped') or [])}"
                         if ok else "",
                         self._source_missing_detail("stage3_detect.json") if st3 is None
                         else "methods_run / skipped missing in stage3_detect.json")
            elif chk == "control_results_explain":
                st4 = st.stage4
                ok = isinstance(st4, dict) and present(st4.get("ex01"))
                self._ok(s, "run", it, ok, _short((st4 or {}).get("ex01") if ok else ""),
                         self._source_missing_detail("stage4_alerts.json") if st4 is None
                         else "EX-01 result (ex01) missing in stage4_alerts.json")
            elif chk in ("warnings_list", "failures_list"):
                event = "warning" if chk == "warnings_list" else "failure"
                if log is None:
                    self._add(s, "run", it, MISSING, self._source_missing_detail("execution_log.jsonl"))
                else:
                    n = sum(1 for r in log if isinstance(r, dict) and r.get("event") == event)
                    self._add(s, "run", it, COMPLETE, f"{n} {event}(s) recorded")
            else:
                self._add(s, "run", it, MISSING, f"Unknown check '{chk}'")

    # ---- alerts (per alert) ---------------------------------------------------------------------
    def _section_alerts(self, s: dict) -> None:
        st4 = self.state.stage4
        if not isinstance(st4, dict) or not isinstance(st4.get("alerts"), list):
            self._add(s, "source", {"field": "stage4_alerts", "label": "Alerts file"}, MISSING,
                      self._source_missing_detail("stage4_alerts.json") if st4 is None
                      else "stage4_alerts.json has no 'alerts' list")
            return
        for i, a in enumerate(self.state.alerts):
            record = str(a.get("alert_id") or f"alert{i + 1}")
            code = method_code(a.get("method"))
            for it in s["items"]:
                f = it["field"]
                v = a.get(f)
                if it.get("check") == "summary":
                    words = word_count(v)
                    exp_ok = a.get("explanation_status", "COMPLETE") == "COMPLETE"
                    limit_ok = self.max_words is None or words <= self.max_words
                    problems = []
                    if not present(v):
                        problems.append("summary empty")
                    if not limit_ok:
                        problems.append(f"{words} words, above {self.max_words}")
                    if not exp_ok:
                        problems.append("explanation_status INCOMPLETE (EX-01)")
                    self._ok(s, record, it, not problems, f"{words} words", "; ".join(problems))
                elif not present(v) and it.get("exclude_if") == "score_quality_rule" and code in self.no_score:
                    self._exclude(s, record, it, "score_quality_rule")
                else:
                    self._ok(s, record, it, present(v), _short(v), f"'{f}' missing")

    # ---- review (per decision) ------------------------------------------------------------------
    def _section_review(self, s: dict) -> None:
        st = self.state
        decisions = [d for d in (st.reviews or []) if isinstance(d, dict)]
        decided = set()
        labels = set(st.profile.review.feedback_labels) if st.profile is not None else set()
        for i, d in enumerate(decisions):
            aid = str(d.get("alert_id") or f"decision{i + 1}")
            decided.add(aid)
            record = f"{aid}#v{d.get('version', i + 1)}"
            status = d.get("status")
            for it in s["items"]:
                f = it["field"]
                if it.get("check") == "status_specific":
                    needed = self.review_specific.get(status)
                    if status not in self.review_specific:
                        self._add(s, record, it, MISSING, f"Unknown review status '{status}'")
                        continue
                    lacking = [x for x in needed if not present(d.get(x))]
                    if status == "False positive" and labels and present(d.get("feedback_label")) \
                            and d.get("feedback_label") not in labels:
                        lacking.append(f"feedback_label '{d.get('feedback_label')}' not allowed")
                    self._ok(s, record, it, not lacking, ", ".join(needed),
                             "missing: " + ", ".join(lacking))
                else:
                    v = d.get(f)
                    self._ok(s, record, it, present(v), _short(v), f"'{f}' missing in the decision")
        for a in st.alerts:
            aid = str(a.get("alert_id", ""))
            if aid and aid not in decided:
                self.exclusions.append({
                    "item_id": f"{s['id']}.{aid}.*", "section": s["id"], "record": aid, "field": "*",
                    "reason": self.reasons.get("review_alert_new", "Alert still New"),
                })

    # ---- output / reproducibility / file index (per run) -----------------------------------------
    def _section_output(self, s: dict) -> None:
        prof = self.state.profile
        wanted = set(prof.evidence.report_formats) if prof is not None else {"html"}
        for it in s["items"]:
            chk = it.get("check")
            f = it["field"]
            if chk == "report_pdf":
                if "pdf" not in wanted:
                    self._add(s, "run", it, EXCLUDED, "PDF report not requested by the profile.")
                elif self.gen.report_pdf:
                    self._add(s, "run", it, COMPLETE, "report.pdf")
                elif "pdf" not in self.formats_available:
                    self._exclude(s, "run", it, "pdf_not_available")
                else:
                    self._add(s, "run", it, MISSING, "report.pdf was not produced")
            else:
                ok = bool(getattr(self.gen, f, False))
                self._ok(s, "run", it, ok, "generated", f"{f} could not be generated")

    def _section_reproducibility(self, s: dict) -> None:
        for it in s["items"]:
            chk = it.get("check")
            if chk == "environment":
                env = self.gen.environment or {}
                ok = present(env.get("python_version")) and present(env.get("packages"))
                self._ok(s, "run", it, ok, f"Python {env.get('python_version', '')[:7]}, "
                         f"{len(env.get('packages') or [])} packages",
                         "environment.json could not be built")
            elif chk == "replay":
                reps = self.state.replays
                if reps:
                    names = ", ".join(n for n, _ in reps)
                    self._add(s, "run", it, COMPLETE, names)
                else:
                    self._exclude(s, "run", it, "replay_not_done")
            else:
                ok = bool(getattr(self.gen, it["field"], False))
                self._ok(s, "run", it, ok, "generated", f"{it['field']} could not be generated")

    def _section_file_index(self, s: dict) -> None:
        entries = self.gen.manifest_entries
        missing = self.gen.missing_files
        for it in s["items"]:
            chk = it.get("check")
            if chk == "manifest":
                ok = len(entries) > 0 and all(e.get("sha256") for e in entries)
                self._ok(s, "run", it, ok, f"{len(entries)} run files hashed", "No file could be hashed")
            elif chk == "all_files_hashed":
                self._ok(s, "run", it, not missing, "All expected files present",
                         f"{len(missing)} expected file(s) missing: "
                         + ", ".join(m["path"] for m in missing))
            elif chk == "file":
                for e in entries:
                    ok, detail = self._check_file(e)
                    self._ok(s, e["path"], it, ok, detail, detail)
                for m in missing:
                    self._add(s, m["path"], it, MISSING, m.get("note") or "Expected file not found")

    def _check_file(self, e: dict) -> tuple[bool, str]:
        """A run file is consistent when its hash was computed and, if a hash of it was recorded
        earlier (input .sha256 file, an earlier evidence manifest), it still matches."""
        rel = e["path"]
        if not e.get("sha256"):
            return False, "hash could not be computed"
        if rel in self.state.read_errors:
            return False, f"{rel} {self.state.read_errors[rel]}"
        parts = rel.split("/")
        if parts[0] == "input" and not rel.endswith(".sha256"):
            hp = self.state.run_dir / (rel + ".sha256")
            if hp.is_file():
                rec = (hp.read_text(encoding="utf-8").split() or [""])[0]
                if rec != e["sha256"]:
                    return False, "differs from its recorded .sha256"
        # files listed by an earlier manifest (run files): append-only logs may grow
        for v, man in sorted(self.gen.previous_manifests.items()):
            old = {x.get("path"): x for x in man.get("files", [])}.get(rel)
            if old is None or not old.get("sha256") or old["sha256"] == e["sha256"]:
                continue
            if Path(rel).name in self.append_only:
                size = old.get("size_bytes")
                if isinstance(size, int) and sha256_prefix(self.state.run_dir / rel, size) == old["sha256"]:
                    continue
            return False, f"changed since evidence v{v} was built"
        return True, "hashed"

    def _generic_run_section(self, s: dict) -> None:
        for it in s["items"]:
            self._add(s, "run", it, MISSING, f"No evaluation rule for section '{s['id']}'")

    # ---- result ---------------------------------------------------------------------------------
    def result(self) -> dict:
        applicable = [i for i in self.items if i["status"] != EXCLUDED]
        complete = [i for i in applicable if i["status"] == COMPLETE]
        missing = [i for i in applicable if i["status"] == MISSING]
        num, den = len(complete), len(applicable)
        pct_raw = (100.0 * num / den) if den else 0.0
        missing_required = [i for i in missing if i["required"]]

        blockers_cfg = self.cl.get("blockers") or []
        blocker_checks, blockers = [], []
        for b in blockers_cfg:
            rel = [i for i in self.items if i.get("blocker") == b["id"]]
            ok = bool(rel) and all(i["status"] == COMPLETE for i in rel)
            detail = "; ".join(i["detail"] for i in rel if i["status"] != COMPLETE) or (
                "present" if ok else "not evaluated")
            blocker_checks.append({"id": b["id"], "label": b.get("label", b["id"]), "ok": ok,
                                   "detail": detail})
            if not ok:
                blockers.append({"id": b["id"], "label": b.get("label", b["id"]), "detail": detail})

        reasons = []
        if pct_raw < self.threshold:
            reasons.append(f"completion {pct_raw:.2f}% is below the {self.threshold:g}% threshold (EV-01)")
        if missing_required:
            reasons.append(f"{len(missing_required)} required item(s) missing")
        if blockers:
            reasons.append(f"{len(blockers)} blocker(s) missing (EV-02): "
                           + ", ".join(b["label"] for b in blockers))
        status = PACK_INCOMPLETE if reasons else PACK_COMPLETE
        status_reason = ("All required evidence is present: " if not reasons else "Incomplete: ") + (
            "; ".join(reasons) if reasons else
            f"{num} of {den} applicable items complete ({pct_raw:.2f}%), no blocker missing.")

        sections: dict[str, dict] = {}
        for sec in self.cl.get("sections", []):
            sid = sec["id"]
            its = [i for i in self.items if i["section"] == sid]
            app_ = [i for i in its if i["status"] != EXCLUDED]
            c = sum(1 for i in app_ if i["status"] == COMPLETE)
            sections[sid] = {
                "appendix_b": sec.get("appendix_b", ""),
                "numerator": c,
                "denominator": len(app_),
                "pct": round(100.0 * c / len(app_), 2) if app_ else 0.0,
                "excluded": sum(1 for e in self.exclusions if e["section"] == sid),
                "missing": len(app_) - c,
            }

        return {
            "numerator": num,
            "denominator": den,
            "pct": round(pct_raw, 2),
            "threshold_pct": self.threshold,
            "status": status,
            "status_reason": status_reason,
            "items_total": len(self.items),
            "excluded_count": len(self.exclusions),
            "missing_count": len(missing),
            "missing_required_count": len(missing_required),
            "missing": [{k: i[k] for k in ("item_id", "section", "record", "field", "label",
                                            "required", "detail")} for i in missing],
            "exclusions": self.exclusions,
            "blockers": blockers,
            "blocker_checks": blocker_checks,
            "sections": sections,
            "items": self.items,
        }


def _short(v: Any, n: int = 120) -> str:
    """Short text form of a value for the item detail."""
    if v is None:
        return ""
    if isinstance(v, (list, tuple)):
        t = f"{len(v)} item(s)"
    elif isinstance(v, dict):
        t = f"{len(v)} field(s)"
    else:
        t = str(v)
    return t if len(t) <= n else t[: n - 3] + "..."


def evaluate_checklist(checklist: dict, state: RunState, gen: Generated, threshold_pct: float,
                       max_words: Optional[int]) -> dict:
    """Evaluate all items and return the completeness result (FR-EVD-04, FR-EVD-05)."""
    ev = ChecklistEvaluator(checklist, state, gen, threshold_pct, max_words)
    ev.run()
    return ev.result()


__all__ = [
    "COMPLETE",
    "MISSING",
    "EXCLUDED",
    "PACK_COMPLETE",
    "PACK_INCOMPLETE",
    "Generated",
    "evaluate_checklist",
    "validate_checklist",
    "checklist_meta",
    "present",
    "word_count",
]
