"""French display text of an alert explanation and French control names (decision D-086).

DISPLAY ONLY. The official explanation is the English ``summary`` written by stage 4 (FR-EXP-03,
aegis/pipeline/explain.py) and saved in stage4_alerts.json (hashed, replayed). ``summary_fr`` is
computed on demand by the API from the same saved alert fields (reference_values, country, series,
period, score, threshold, reason_code ...) and is never written to a run file, an evidence pack, a
manifest or a CSV. Pure and deterministic: the same alert gives the same French text.

Settings (country / series names, number and quarter format, forbidden words, control names) come only
from config/french_texts_v1.0.yaml (NFR-01), optional override AEGIS_FRENCH_TEXTS. A missing or broken
file, a missing French name or any unexpected alert shape gives None (the screen then shows English);
this module never raises to its callers.

One French template per reason code of explain.TEMPLATES (FR-EXP-03), sentence by sentence, plus the
fallback and the extra consolidation clause (decision D-027). Same word limit as the English
(explanation.max_words, words counted the same way). An alert is a possible issue to review, never a
confirmed error (CLAUDE.md rule 5).
"""
from __future__ import annotations

import os
import re
import threading
from pathlib import Path
from typing import Any, Callable, Optional

import yaml

from aegis.config import resolve_path
from aegis.pipeline.explain import _RV, fmt_score, fmt_threshold, forbidden_found, word_count
from aegis.pipeline.quality import plain_number

DEFAULT_FILE = "config/french_texts_v1.0.yaml"
ENV_VAR = "AEGIS_FRENCH_TEXTS"
_REQUIRED = ("max_words", "number_format", "quarter_format", "countries", "series", "units", "methods",
             "forbidden_words", "controls")


class FrenchTextsError(ValueError):
    """The French texts file cannot be used (plain message)."""


class _Missing(Exception):
    """A French name the template needs is not in the settings: no French text for this alert."""


# --------------------------------------------------------------------------- settings
_cache: dict[tuple, Optional[dict]] = {}
_lock = threading.Lock()


def settings_path() -> Path:
    return resolve_path(os.environ.get(ENV_VAR) or DEFAULT_FILE)


def _validate(doc: Any, path: Path) -> dict:
    if not isinstance(doc, dict) or not isinstance(doc.get("french_texts"), dict):
        raise FrenchTextsError(f"{path.name} has no 'french_texts' section.")
    s = doc["french_texts"]
    missing = [k for k in _REQUIRED if k not in s]
    if missing:
        raise FrenchTextsError(f"{path.name} is missing: {', '.join(missing)}.")
    for k in ("number_format", "countries", "series", "units", "methods", "controls"):
        if not isinstance(s[k], dict):
            raise FrenchTextsError(f"In {path.name}, {k} must be a mapping.")
    nf = s["number_format"]
    for k in ("decimal_separator", "thousands_separator", "unit_space", "punctuation_space"):
        if not isinstance(nf.get(k), str):
            raise FrenchTextsError(f"In {path.name}, number_format.{k} must be text.")
    for code, c in s["countries"].items():
        if not isinstance(c, dict) or not all(isinstance(c.get(k), str) and c.get(k)
                                              for k in ("name", "the", "of", "for")):
            raise FrenchTextsError(f"In {path.name}, country {code} needs name, the, of and for.")
    for code, c in s["series"].items():
        if not isinstance(c, dict) or not all(isinstance(c.get(k), str) and c.get(k) for k in ("label", "of")):
            raise FrenchTextsError(f"In {path.name}, series {code} needs label and of.")
    if not isinstance(s["forbidden_words"], list) or not all(isinstance(w, str) for w in s["forbidden_words"]):
        raise FrenchTextsError(f"In {path.name}, forbidden_words must be a list of words.")
    if "{q}" not in str(s["quarter_format"]) or "{year}" not in str(s["quarter_format"]):
        raise FrenchTextsError(f"In {path.name}, quarter_format needs {{q}} and {{year}}.")
    try:
        if int(s["max_words"]) < 1:
            raise ValueError
    except (TypeError, ValueError):
        raise FrenchTextsError(f"In {path.name}, max_words must be a positive whole number.") from None
    for k in ("stages", "controls_en_extra"):
        if s.get(k) is not None and not isinstance(s[k], dict):
            raise FrenchTextsError(f"In {path.name}, {k} must be a mapping.")
    s = dict(s)
    s["controls"] = {str(k): str(v) for k, v in s["controls"].items() if v}
    s["controls_en_extra"] = {str(k): str(v) for k, v in (s.get("controls_en_extra") or {}).items() if v}
    s["stages"] = {str(k): v for k, v in (s.get("stages") or {}).items() if isinstance(v, dict)}
    s["source_path"] = str(path)
    return s


def load_french_texts(path: str | Path | None = None) -> dict:
    """The validated settings (raises FrenchTextsError / OSError). Not cached."""
    p = resolve_path(path) if path is not None else settings_path()
    with open(p, "r", encoding="utf-8") as fh:
        try:
            doc = yaml.safe_load(fh)
        except yaml.YAMLError as exc:
            raise FrenchTextsError(f"{p.name} is not valid YAML: {exc}") from None
    return _validate(doc, p)


def get_french_texts() -> Optional[dict]:
    """Cached settings (per file path and modification time), or None if the file cannot be used."""
    p = settings_path()
    try:
        key = (str(p), p.stat().st_mtime_ns)
    except OSError:
        return None
    with _lock:
        if key not in _cache:
            try:
                _cache.clear()
                _cache[key] = load_french_texts(p)
            except Exception:  # noqa: BLE001 - broken file: no French, never a crash
                _cache[key] = None
        return _cache[key]


def control_name_fr(control_id: Any, fr: Optional[dict] = None) -> Optional[str]:
    """French name of a control ID (e.g. 'DT-03' -> 'Cohérence entre séries'), or None."""
    try:
        fr = fr if fr is not None else get_french_texts()
        if not fr or not control_id:
            return None
        return fr["controls"].get(str(control_id).strip().upper())
    except Exception:  # noqa: BLE001
        return None


def control_names_fr(fr: Optional[dict] = None) -> dict[str, str]:
    """{control_id: French name} (empty when the settings cannot be used)."""
    fr = fr if fr is not None else get_french_texts()
    return dict(fr["controls"]) if fr else {}


def control_display(control_id: Any, catalogue: Any = None, fr: Optional[dict] = None) -> dict:
    """{control_name_en, control_name_fr, stage_en, stage_fr} of a control ID, for showing a control
    named by a model in the screen's language. English name: the catalogue ``name`` (the 22 AEGIS
    controls), else ``controls_en_extra`` of the settings (the 9 others); French name: ``controls``;
    stages: the catalogue ``stage`` (e.g. "3 Detect") written as in ``stages`` ("3. Detection" /
    "3. Détection"); None for anything unknown. Never raises."""
    out: dict[str, Optional[str]] = {"control_name_en": None, "control_name_fr": None, "stage_en": None,
                                     "stage_fr": None}
    try:
        cid = str(control_id or "").strip().upper()
        if not cid:
            return out
        fr = fr if fr is not None else get_french_texts()
        ctl = None
        for c in getattr(catalogue, "controls", None) or []:
            if str(getattr(c, "id", "")).upper() == cid:
                ctl = c
                break
        if ctl is not None and getattr(ctl, "name", None):
            out["control_name_en"] = str(ctl.name)
        elif fr:
            out["control_name_en"] = fr["controls_en_extra"].get(cid)
        if fr:
            out["control_name_fr"] = fr["controls"].get(cid)
            st = fr["stages"].get(str(getattr(ctl, "stage", "") or "")) if ctl is not None else None
            if st:
                out["stage_en"] = str(st.get("en")) if st.get("en") else None
                out["stage_fr"] = str(st.get("fr")) if st.get("fr") else None
    except Exception:  # noqa: BLE001 - display only
        pass
    return out


# --------------------------------------------------------------------------- formatting
class _Fmt:
    """French formatting from the settings. Numbers are first formatted exactly like the English text
    (same rounding), then written the French way: 4288.51 -> 4 288,51."""

    def __init__(self, fr: dict, profile: Any):
        self.fr = fr
        self.profile = profile
        nf = fr["number_format"]
        self.dec, self.th = nf["decimal_separator"], nf["thousands_separator"]
        self.us, self.ps = nf["unit_space"], nf["punctuation_space"]
        self.pct = fr["units"].get("percent", "%")
        self.pts = fr["units"].get("points", "points")

    # numbers
    def num_text(self, s: str) -> str:
        m = re.fullmatch(r"([+-]?)(\d+)(?:\.(\d+))?", s)
        if not m:
            if re.fullmatch(r"[+-]?\d+(?:\.\d+)?[eE][+-]?\d+", s):
                return self.num_text(plain_number(float(s)))
            return s
        sign, ip, dp = m.groups()
        groups = []
        while len(ip) > 3:
            groups.insert(0, ip[-3:])
            ip = ip[:-3]
        groups.insert(0, ip)
        return sign + self.th.join(groups) + (self.dec + dp if dp else "")

    def n2(self, x: Any) -> str:
        return self.num_text(format(float(x), ".2f"))

    def signed(self, x: Any) -> str:
        return self.num_text(f"{float(x):+.2f}")

    def plain(self, x: Any) -> str:
        return self.num_text(plain_number(float(x)))

    def score(self, x: Any) -> str:
        return self.num_text(fmt_score(x))

    def thr(self, x: Any) -> str:
        return self.num_text(fmt_threshold(x))

    def p(self, text: str) -> str:
        """French punctuation spacing: ' :' / ' ;' with the configured space."""
        return text.replace(" :", self.ps + ":").replace(" ;", self.ps + ";")

    def percent(self, s: str) -> str:
        return f"{s}{self.us}{self.pct}"

    def unit(self, series: str, rv: Optional[dict] = None) -> str:
        """Unit after a quarterly change (with its space): ' %' for log changes, ' points' otherwise."""
        kind = (rv or {}).get("change_kind")
        if kind is None:
            spec = self.profile.series.get(series)
            kind = spec.change if spec is not None else "diff"
        return f"{self.us}{self.pct}" if kind == "log_pct" else f"{self.us}{self.pts}"

    # names
    def quarter(self, period: Any) -> str:
        m = re.fullmatch(r"(\d{4})-Q([1-4])", str(period or ""))
        if not m:
            return str(period or "")
        return str(self.fr["quarter_format"]).format(q=m.group(2), year=m.group(1))

    def country(self, code: Any, form: str) -> str:
        c = self.fr["countries"].get(str(code or ""))
        if c is None:
            # same behaviour as the English: a code without a profile name is shown as the code
            if str(code or "") in (self.profile.countries or {}):
                raise _Missing(f"country {code}")
            return str(code or "")
        return c[form]

    def series(self, code: Any, form: str = "label") -> str:
        s = self.fr["series"].get(str(code or ""))
        if s is None:
            raise _Missing(f"series {code}")
        return s[form]

    def who(self, a: dict, cap: bool = False) -> str:
        """'le crédit ... (% du PIB) de la France' (series label + country)."""
        s = f"{self.series(a.get('series'))} {self.country(a.get('country'), 'of')}"
        return _cap(s) if cap else s


def _cap(s: str) -> str:
    return s[:1].upper() + s[1:] if s else s


REVIEW = "Ce point doit être revu."


# --------------------------------------------------------------------------- templates
def _score_clause(a: dict, f: _Fmt, lead: str) -> str:
    if a.get("score") is None or a.get("threshold") is None:
        return ""
    return f" {lead} {f.score(a['score'])}, au-dessus de la limite d'alerte de {f.thr(a['threshold'])}."


def _t_missing_period(a: dict, rv: _RV, f: _Fmt) -> str:
    latest = " C'est le dernier trimestre requis." if a.get("severity") == "High" else ""
    avail, exp = rv.need("available_periods_count"), rv.need("expected_periods_count")
    count = (f" ({f.plain(avail)} trimestres présents sur {f.plain(exp)} attendus)"
             if avail is not None and exp is not None else "")
    return (f"{f.who(a, True)} n'a aucune ligne pour le {f.quarter(a.get('period'))} : ce trimestre est absent "
            f"du fichier{count}.{latest} La détection n'a pas pu vérifier ce trimestre. Il peut s'agir d'un "
            f"manque dans l'extraction ; ce point doit être revu.")


def _t_missing_value(a: dict, rv: _RV, f: _Fmt) -> str:
    latest = " C'est le dernier trimestre requis." if a.get("severity") == "High" else ""
    return (f"{f.who(a, True)} a une ligne pour le {f.quarter(a.get('period'))}, mais sa valeur est vide."
            f"{latest} Cette valeur vide a été écartée : la détection n'a donc pas pu vérifier ce trimestre. "
            f"Il peut s'agir d'un manque dans la source ou dans l'extraction ; ce point doit être revu.")


def _t_duplicate(a: dict, rv: _RV, f: _Fmt) -> str:
    rows = rv.opt("duplicate_rows", []) or []
    n = rv.need("duplicate_count")
    vals = ", ".join("vide" if (r or {}).get("value") is None else f.plain(r["value"])
                     for r in rows if isinstance(r, dict))
    if rv.opt("identical_values") is True:
        same = ", avec la même valeur"
    elif vals:
        same = f", avec des valeurs différentes ({vals})"
    else:
        same = ""
    count = f"{f.plain(n)} lignes" if n is not None else "plusieurs lignes"
    return (f"{f.who(a, True)} a {count} pour le {f.quarter(a.get('period'))} alors qu'une seule est "
            f"attendue{same}. La première ligne a été gardée pour la détection et les autres ont été écartées. "
            f"Il peut s'agir d'un enregistrement en double ; ce point doit être revu.")


def _t_out_of_limits(a: dict, rv: _RV, f: _Fmt) -> str:
    lim = rv.need("limits") or {}
    v = a.get("observed_value")
    lo, hi = lim.get("min"), lim.get("max")
    if v is not None and lo is not None and v < lo:
        side = f", sous le minimum de {f.plain(lo)} fixé dans le profil"
    elif v is not None and hi is not None and v > hi:
        side = f", au-dessus du maximum de {f.plain(hi)} fixé dans le profil"
    else:
        side = ", hors des limites fixées dans le profil"
    shown = f.plain(v) if v is not None else "une valeur"
    return (f"Au {f.quarter(a.get('period'))}, {f.who(a)} vaut {shown}{side}. Cette valeur est hors de la "
            f"plage plausible ; elle a donc été écartée de la détection. Il peut s'agir d'un problème de "
            f"données ; ce point doit être revu.")


def _t_point(a: dict, rv: _RV, f: _Fmt) -> str:
    u = f.unit(a.get("series", ""), rv.rv)
    change, median, spread = rv.num("change"), rv.num("median"), rv.num("spread")
    window = rv.opt("window_used")
    q = f.quarter(a.get("period"))
    if change is not None:
        move = "a augmenté" if change >= 0 else "a baissé"
        s1 = (f"{f.who(a, True)} {move} au {q} : variation de {f.signed(change)}{u} par rapport au "
              f"trimestre précédent.")
    else:
        s1 = f"{f.who(a, True)} a varié de façon inhabituelle au {q} par rapport au trimestre précédent."
    s2 = ""
    if median is not None:
        over = f"Sur les {f.plain(window)} derniers trimestres," if window is not None else "Récemment,"
        sp = f" (dispersion habituelle {f.n2(spread)})" if spread is not None else ""
        s2 = f" {over} les variations tournaient autour de {f.signed(median)}{u}{sp}."
    return (s1 + s2 + _score_clause(a, f, "Cette variation a un score de") +
            " Problème de données ou mouvement réel possible ; ce point doit être revu.")


def _t_shift(a: dict, rv: _RV, f: _Fmt) -> str:
    """PERSISTENT_SHIFT (M3, D-026): same numbers as the English (level expected from the usual trend,
    signed % or standardised shift, level before)."""
    before, after = rv.num("before_mean"), rv.num("after_mean")

    def _f(v: Any) -> Optional[float]:
        try:
            return None if v is None else float(v)
        except (TypeError, ValueError):
            return None

    expected = _f(rv.opt("expected_after_mean"))
    signed_rel = _f(rv.opt("signed_relative_shift"))
    rel = _f(rv.opt("relative_shift"))
    abs_shift = _f(rv.opt("shift"))
    direction = _f(rv.opt("direction"))
    if signed_rel is None and rel is not None:
        sign = (1 if direction > 0 else -1) if direction else (1 if (abs_shift or 0) >= 0 else -1)
        signed_rel = abs(rel) * sign
    nb, na = rv.opt("before_periods"), rv.opt("after_periods")
    nb = len(nb) if isinstance(nb, list) else nb
    na = len(na) if isinstance(na, list) else na
    when = rv.opt("change_period") or a.get("period")
    nxt = f"les {f.plain(na)} trimestres suivants" if na is not None else "les trimestres suivants"
    s = f"Dès le {f.quarter(when)}, {f.who(a)} change de niveau"
    if after is not None and expected is not None:
        s += f" : {f.n2(after)} en moyenne sur {nxt}, contre environ {f.n2(expected)} selon sa tendance"
        if signed_rel is not None:
            s += f" ({f.percent(f.num_text(format(100 * signed_rel, '+.0f')))})"
        elif abs_shift is not None and rv.opt("shift_measure") == "standardised":
            s += f" (décalage de {f.signed(abs_shift)})"
        if before is not None:
            prv = f"les {f.plain(nb)} trimestres précédents" if nb is not None else "la période précédente"
            s += f", et {f.n2(before)} sur {prv}"
    elif after is not None and before is not None:
        prv = f"les {f.plain(nb)} précédents" if nb is not None else "les trimestres précédents"
        s += f" : {f.n2(after)} en moyenne sur {nxt}, contre {f.n2(before)} sur {prv}"
    s += "."
    dur = rv.opt("duration_quarters")
    if dur is not None:
        s += f" Le nouveau niveau a duré {f.plain(dur)} trimestres."
    if a.get("score") is not None and a.get("threshold") is not None:
        s += f" Score {f.score(a['score'])} (limite {f.thr(a['threshold'])})."
    return s + " Rupture, révision ou problème de données possible ; ce point doit être revu."


def _t_peer(a: dict, rv: _RV, f: _Fmt) -> str:
    u = f.unit(a.get("series", ""), rv.rv)
    change, peer_median, dev = rv.num("change"), rv.num("peer_median"), rv.num("deviation")
    peers = rv.opt("peer_values") or {}
    n = len(peers) if isinstance(peers, dict) and peers else len(a.get("comparison_group") or [])
    who = f"{n} pays comparables" if n else "pays comparables"
    q = f.quarter(a.get("period"))
    if change is not None and peer_median is not None:
        s = (f"Au {q}, {f.who(a)} a varié de {f.signed(change)}{u}, alors que la médiane de {who} a varié "
             f"de {f.signed(peer_median)}{u}.")
    else:
        s = f"Au {q}, {f.who(a)} a évolué autrement que {'les ' + who if n else 'les pays comparables'}."
    window = rv.opt("window_used")
    if a.get("score") is not None and a.get("threshold") is not None:
        gap = f"La différence de {f.signed(dev)}" if dev is not None else "La différence"
        usual = (f" face aux différences habituelles des {f.plain(window)} derniers trimestres"
                 if window is not None else "")
        s += f" {gap} a un score de {f.score(a['score'])}{usual} (limite d'alerte {f.thr(a['threshold'])})."
    return s + " Problème de données propre au pays ou mouvement local réel possible ; ce point doit être revu."


def _t_stale(a: dict, rv: _RV, f: _Fmt) -> str:
    periods = rv.opt("repeated_periods") or [a.get("period")]
    v = rv.num("repeated_value")
    value = f" {f.plain(v)}" if v is not None else ""
    s = f"{f.who(a, True)} affiche la même valeur{value}"
    if a.get("score") is not None:
        s += f" pendant {f.score(a['score'])} trimestres consécutifs"
    s += f", du {f.quarter(periods[0])} au {f.quarter(periods[-1])}."
    if a.get("threshold") is not None:
        s += f" La limite d'alerte est de {f.thr(a['threshold'])} trimestres identiques."
    return s + (" Une valeur qui ne bouge pas peut signifier que la série n'a pas été mise à jour ; ce point "
                "doit être revu.")


def _t_cross(a: dict, rv: _RV, f: _Fmt) -> str:
    other = rv.opt("other_series_id") or "la série du ratio"
    cp, cc = rv.num("credit_prev"), rv.num("credit_curr")
    rp, rc = rv.num("ratio_prev"), rv.num("ratio_curr")
    chg = rv.num("implied_gdp_change_pct")
    s = f"{_cap(f.country(a.get('country'), 'for'))} au {f.quarter(a.get('period'))},"
    if None not in (cp, cc, rp, rc):
        s += (f" {a.get('series_id')} est passé de {f.n2(cp)} à {f.n2(cc)} et {other} de {f.n2(rp)} à "
              f"{f.n2(rc)}.")
    else:
        s += f" {a.get('series_id')} et {other} ont évolué de façon différente."
    if chg is not None:
        s += f" Ensemble, ils impliquent une variation du PIB de {f.percent(f.signed(chg))} en un trimestre."
    if a.get("score") is not None and a.get("threshold") is not None:
        s += (f" Une variation de {f.percent(f.score(a['score']))} dépasse la limite de "
              f"{f.percent(f.thr(a['threshold']))}, les deux séries ne sont donc peut-être pas cohérentes.")
    return s + " " + REVIEW


def _t_evidence_gap(a: dict, rv: _RV, f: _Fmt) -> str:
    """Both shapes: the run-level AN08 alert of the evidence pack (aegis.evidence.pack.make_an08_alert,
    reference_values with completion_pct) and the stage-4 template shape (missing / missing_items)."""
    r = rv.rv
    if r.get("completion_pct") is not None and r.get("threshold_pct") is not None:
        k = r.get("evidence_version")
        pct = f.percent(f.num_text(format(float(r["completion_pct"]), ".2f")))
        thr = f.percent(f.num_text(format(float(r["threshold_pct"]), "g")))
        n_req = r.get("missing_required_count")
        blockers = r.get("blockers") or []
        blk = (f" Éléments bloquants manquants : {', '.join(str(b) for b in blockers)}." if blockers else "")
        ver = f"La version {f.plain(k)} du dossier de preuves" if k is not None else "Le dossier de preuves"
        n_txt = f"{f.plain(n_req)} élément(s) requis manquent" if n_req is not None else "des éléments requis manquent"
        return (f"{ver} de cette vérification est incomplète : {pct} des éléments applicables sont présents "
                f"(limite {thr}) et {n_txt}.{blk} Les résultats de cette vérification ne doivent pas être "
                f"utilisés tant que les preuves manquantes ne sont pas produites dans une nouvelle version. "
                f"La liste complète figure dans completeness.json.")
    missing = rv.opt("missing") or rv.opt("missing_items") or rv.need("missing") or []
    missing = missing if isinstance(missing, list) else [missing]
    shown = ", ".join(str(m) for m in missing[:3])
    more = f" et {len(missing) - 3} autre(s)" if len(missing) > 3 else ""
    return (f"Il manque {len(missing)} élément(s) requis dans le dossier de preuves de cette vérification"
            f"{' : ' + shown + more if shown else ''}. Le dossier reste marqué incomplet tant qu'ils ne sont "
            f"pas fournis. Ce point doit être revu avant de s'appuyer sur les résultats.")


def _t_combination(a: dict, rv: _RV, f: _Fmt) -> str:
    """UNUSUAL_COMBINATION (M5 isolation forest, D-067): the movement that stands out most, with its
    usual range."""
    feats = rv.need("features")
    feats = feats if isinstance(feats, dict) else {}
    key = rv.need("standout_feature")
    ft = feats.get(key) if isinstance(key, str) else None
    s = (f"Au {f.quarter(a.get('period'))}, les variations trimestrielles {f.country(a.get('country'), 'of')} "
         f"forment une combinaison inhabituelle pour ce pays ({len(feats) or 'plusieurs'} mesures sur ses "
         f"séries et les pays comparables).")
    if isinstance(ft, dict) and None not in (ft.get("value"), ft.get("usual_low"), ft.get("usual_high")):
        u = f"{f.us}{f.pct}" if ft.get("unit_label") == "%" else f"{f.us}{f.pts}"
        what = f"la variation {f.series(ft.get('series'), 'of')}"
        if ft.get("kind") == "peer_deviation":
            what += " par rapport à la médiane des pays comparables"
        s += (f" Le plus marquant : {what}, {f.signed(ft['value'])}{u} (habituellement entre "
              f"{f.signed(ft['usual_low'])} et {f.signed(ft['usual_high'])}{u}).")
    if a.get("score") is not None and a.get("threshold") is not None:
        s += f" Score de la combinaison {f.score(a['score'])} (limite d'alerte {f.thr(a['threshold'])})."
    return s + " Problème de données ou mouvement réel possible ; ce point doit être revu."


TEMPLATES_FR: dict[str, Callable[[dict, _RV, _Fmt], str]] = {
    "UNUSUAL_COMBINATION": _t_combination,
    "MISSING_PERIOD": _t_missing_period,
    "MISSING_VALUE": _t_missing_value,
    "DUPLICATE": _t_duplicate,
    "OUT_OF_LIMITS": _t_out_of_limits,
    "POINT_SPIKE": _t_point,
    "POINT_DROP": _t_point,
    "PERSISTENT_SHIFT": _t_shift,
    "STALE_SERIES": _t_stale,
    "PEER_DIVERGENCE": _t_peer,
    "CROSS_SERIES_INCONSISTENCY": _t_cross,
    "EVIDENCE_GAP": _t_evidence_gap,
}


def _fallback(a: dict, f: _Fmt) -> str:
    method = f.fr["methods"].get(a.get("method", "")) or a.get("method") or "un contrôle"
    score = (f" Score {f.score(a['score'])}, limite {f.thr(a['threshold'])}."
             if a.get("score") is not None and a.get("threshold") is not None else "")
    return (f"{f.who(a, True)} au {f.quarter(a.get('period'))} a été signalé par {method}.{score} "
            f"{REVIEW}")


def _extra_clause(rv: dict) -> str:
    """French version of explain._extra_clause (decision D-027)."""
    if rv.get("also_flagged"):
        return "D'autres contrôles ont aussi signalé cet épisode."
    if rv.get("moved_back_next_quarter"):
        return "Le trimestre suivant revient en arrière : valeur peut-être ponctuelle."
    return ""


def max_words(profile: Any, fr: dict) -> int:
    try:
        pm = int(profile.explanation.max_words)
    except Exception:  # noqa: BLE001
        pm = None
    return min(int(fr["max_words"]), pm) if pm else int(fr["max_words"])


def summary_fr(alert: dict, profile: Any, fr_settings: Optional[dict] = None) -> Optional[str]:
    """French display text of one saved alert, or None (no template, missing French name, broken
    settings, a forbidden word, anything unexpected). Never raises; never changes ``alert``."""
    try:
        fr = fr_settings if fr_settings is not None else get_french_texts()
        if not fr or not isinstance(alert, dict) or profile is None:
            return None
        f = _Fmt(fr, profile)
        a = dict(alert)
        rv = a.get("reference_values") if isinstance(a.get("reference_values"), dict) else {}
        template = TEMPLATES_FR.get(a.get("reason_code") or "")
        text = template(a, _RV(rv), f) if template else _fallback(a, f)
        limit = max_words(profile, fr)
        if template:
            extra = _extra_clause(rv)
            if extra and word_count(f.p(text)) + word_count(f.p(extra)) <= limit:
                text = f"{text} {extra}"
        text = f.p(text)
        words = text.split()
        if len(words) > limit:  # like the English: shortened to the limit
            text = " ".join(words[:limit])
        if forbidden_found(text, list(fr["forbidden_words"])):
            return None
        return text
    except Exception:  # noqa: BLE001 - display only: the screen shows the English text
        return None


__all__ = ["summary_fr", "control_name_fr", "control_names_fr", "control_display", "get_french_texts", "load_french_texts",
           "settings_path", "TEMPLATES_FR", "FrenchTextsError", "ENV_VAR", "DEFAULT_FILE"]
