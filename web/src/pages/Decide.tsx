import { RecordedAs, useIdentity } from "../lib/identity";
import { LockMark, useEditGate } from "../lib/session";
import { useCallback, useEffect, useMemo, useRef, useState, type FormEvent } from "react";
import { Link, useNavigate } from "react-router-dom";
import { PageHeader } from "../components/PageHeader";
import { ErrorBox, Loading } from "../components/States";
import { DecisionChip, ImportanceChip } from "../components/Chips";
import { alertPath, decidePath } from "../components/AlertDetail";
import { Reminders } from "../components/Reminders";
import { useAlertIdParam } from "./Alerts";
import {
  ApiError,
  closeReview,
  getEvidence,
  getReviews,
  getAlert,
  getReviewRules,
  listAlerts,
  saveDecision,
  type AlertDetailAnswer,
  type AlertsAnswer,
  type CloseReviewAnswer,
  type Decision,
  type ReviewRules,
} from "../lib/api";
import { useRole, useRuns } from "../lib/state";
import { useT } from "../lib/i18n";
import { OriginalText } from "../components/OriginalText";
import { AiSuggestionBox } from "../components/AiSuggestion";
import type { AiSuggestion } from "../lib/api";

const REVIEWER_KEY = "aegis.reviewerId";

/** Colours of the 4 choices (05 §4: kept different so they are easy to tell apart). */
const CHOICE_STYLE: Record<string, { color: string; tint: string }> = {
  "Confirmed anomaly": { color: "#B42318", tint: "#FDECEC" },
  "Expected movement": { color: "#067647", tint: "#E7F6EE" },
  "False positive": { color: "#1D44B8", tint: "#EEF2FD" },
  Deferred: { color: "#B54708", tint: "#FEF0E1" },
};

const LONG_TEXT = new Set(["reason", "proposed_action", "why_valid", "information_needed"]);

function readName(): string {
  try {
    return window.localStorage.getItem(REVIEWER_KEY) ?? window.localStorage.getItem("aegis.runBy")?.replace(/^"|"$/g, "") ?? "";
  } catch {
    return "";
  }
}

/* ------------------------------------------------------------------ toast */
function Toast({ text, onDone }: { text: string; onDone: () => void }) {
  useEffect(() => {
    const t = window.setTimeout(onDone, 5000);
    return () => window.clearTimeout(t);
  }, [text, onDone]);
  return (
    <div
      role="status"
      aria-live="polite"
      className="fixed bottom-6 right-6 z-50 flex items-center gap-3 rounded-xl bg-ink px-5 py-4 text-[15px] font-semibold text-white shadow-lg"
    >
      <span className="flex h-6 w-6 items-center justify-center rounded-full bg-done text-sm" aria-hidden="true">
        ✓
      </span>
      {text}
    </div>
  );
}

/* --------------------------------------------------------- close the review */
function CloseReviewCard({ runId, defaultName, onClosed, open = 0 }: { runId: string; defaultName: string; onClosed: () => void; open?: number }) {
  const { guard } = useEditGate();
  const { t, tn, tr, text, fmt } = useT();
  const { email } = useIdentity();
  const { role, canDecide } = useRole();
  const [name, setName] = useState(defaultName);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [fieldError, setFieldError] = useState<string | null>(null);
  const [result, setResult] = useState<CloseReviewAnswer | null>(null);
  useEffect(() => setName((n) => n || defaultName), [defaultName]);

  // D-052: does the latest proof folder already hold every decision saved so far? (API data only:
  // the newest decision time versus the time the latest proof folder version was made.)
  const [already, setAlready] = useState<{ version: number; at: string; decisions: number } | null>(null);
  useEffect(() => {
    const ctrl = new AbortController();
    Promise.all([getReviews(runId, ctrl.signal), getEvidence(runId, null, ctrl.signal)])
      .then(([rv, ev]) => {
        const times = rv.decisions.map((d) => Date.parse(d.decided_at)).filter((t) => !Number.isNaN(t));
        const made = Date.parse(ev.created_at ?? "");
        if (times.length && !Number.isNaN(made) && ev.trigger === "review" && Math.max(...times) <= made)
          setAlready({ version: ev.version, at: ev.created_at ?? "", decisions: rv.counts?.decisions_recorded ?? rv.decisions.length });
        else setAlready(null);
      })
      .catch(() => setAlready(null));
    return () => ctrl.abort();
  }, [runId]);

  async function submit(e: FormEvent) {
    e.preventDefault();
    if (guard()) return;
    setError(null);
    setFieldError(null);
    setBusy(true);
    try {
      const out = await closeReview(runId, (email ?? name).trim(), role);
      setResult(out);
      onClosed();
    } catch (err) {
      if (err instanceof ApiError) {
        if (err.fields.closed_by) setFieldError(err.fields.closed_by);
        else setError(err.message);
      } else setError(text("genericError"));
    } finally {
      setBusy(false);
    }
  }

  if (result) {
    const complete = result.status === "COMPLETE";
    return (
      <section className="panel flex flex-col gap-3 border-l-4 border-l-done" role="status" aria-labelledby="closed-title">
        <h2 id="closed-title" className="m-0 text-2xl font-extrabold">
          {t("The proof folder is updated")}
        </h2>
        <p className="m-0 text-[15px]">
          {tr("Your decisions are now saved in {version} of the proof folder", { version: <b>{t("version {v}", { v: result.evidence_version ?? "—" })}</b> })}
          {result.previous_version ? t(" (version {v} is kept unchanged)", { v: result.previous_version }) : ""}{t(". It is")}{" "}
          <b className={complete ? "text-done" : "text-accent"}>
            {complete ? t("{pct} complete", { pct: fmt.pct(result.completion_pct) }) : t("{pct} — incomplete", { pct: fmt.pct(result.completion_pct) })}
          </b>
          .
        </p>
        {!complete && result.status_reason && <OriginalText block className="m-0 text-sm text-accent">{result.status_reason}</OriginalText>}
        <div>
          <Link to="/proof" className="btn-primary">
            {t("Open the proof folder →")}
          </Link>
        </div>
        <span className="auditor">
          {text("auditorPrefix")} {t("evidence pack v{v} · {status} · closed by {name}", { v: result.evidence_version, status: result.status, name: result.closed_by })}
        </span>
      </section>
    );
  }

  return (
    <section className={`panel flex flex-col gap-4 border-l-4 ${open > 0 ? "border-l-line" : "border-l-done"}`} aria-labelledby="close-title">
      <div className="flex flex-col gap-1">
        <h2 id="close-title" className="m-0 text-2xl font-extrabold">
          {open > 0 ? t("Close the review") : t("Every alert has a decision")}
        </h2>
        <p className="m-0 text-[15px] text-ink-muted">
          {t("Close the review to add your decisions to the proof folder. AEGIS makes a new version of the folder; the earlier one is kept.")}
        </p>
        {open > 0 && (
          <p className="m-0 text-[15px] font-semibold text-soon">
            {tn(open, "{n} alert is still not decided: it will stay ‘not decided’ in the new proof folder version.", "{n} alerts are still not decided: they will stay ‘not decided’ in the new proof folder version.")}
          </p>
        )}
      </div>
      {already && (
        <p className="m-0 rounded-xl bg-chip px-4 py-3 text-[15px]" role="note">
          {tn(
            already.decisions,
            "Version {v} of the proof folder (made {when}) already contains these {n} decision: nothing has changed since. Closing again makes a new version with the same decisions.",
            "Version {v} of the proof folder (made {when}) already contains these {n} decisions: nothing has changed since. Closing again makes a new version with the same decisions.",
            { v: already.version, when: fmt.when(already.at) },
          )}{" "}
          <Link to="/proof">{t("Open the proof folder")}</Link>
        </p>
      )}
      <form onSubmit={submit} className="flex flex-wrap items-start gap-3.5" noValidate>
        {email ? (
          <div className="flex min-w-0 flex-[1_1_260px] flex-col gap-1 pt-[26px]">
            <RecordedAs email={email} />
            {fieldError && (
              <span role="alert" className="text-[13px] font-semibold text-accent">
                {fieldError}
              </span>
            )}
          </div>
        ) : (
        <fieldset disabled={!canDecide || busy} className="m-0 flex min-w-0 flex-[1_1_260px] flex-col gap-1.5 border-0 p-0">
          <label htmlFor="closed-by" className="text-sm font-semibold">
            {t("Your name or ID")}
          </label>
          <input
            id="closed-by"
            value={name}
            onChange={(e) => setName(e.target.value)}
            aria-invalid={fieldError ? true : undefined}
            aria-describedby={fieldError ? "closed-by-error" : undefined}
            className={`min-h-[44px] rounded-[10px] border px-3.5 py-3 text-base disabled:bg-page ${fieldError ? "border-accent" : "border-field"}`}
          />
          {fieldError && (
            <span id="closed-by-error" role="alert" className="text-[13px] font-semibold text-accent">
              {fieldError}
            </span>
          )}
        </fieldset>
        )}
        <div className="pt-[26px]">
          <button type="submit" className="btn-primary disabled:cursor-not-allowed disabled:opacity-60" disabled={!canDecide || busy}>
            {busy ? t("Updating the proof folder…") : (
              <>
                <LockMark />
                {t("Close the review and update the proof folder")}
              </>
            )}
          </button>
        </div>
      </form>
      {!canDecide && <p className="m-0 text-sm text-ink-muted">{t("Only a Reviewer can close the review.")}</p>}
      {error && <ErrorBox message={error} />}
    </section>
  );
}

/* ------------------------------------------------------------------ history */
function History({ history }: { history: Decision[] }) {
  const sorted = [...history].sort((a, b) => b.version - a.version);
  const { t, label, fmt } = useT();
  const extra = ["proposed_action", "why_valid", "feedback_label", "information_needed", "follow_up_owner", "target_review_date"];
  return (
    <section className="panel flex flex-col gap-4" aria-labelledby="history-title">
      <div className="flex flex-col gap-1">
        <h2 id="history-title" className="m-0 text-[22px] font-extrabold">
          {t("Decision history")}
        </h2>
        <p className="m-0 text-sm text-ink-muted">{t("Every decision is kept as a new version. Nothing is erased.")}</p>
      </div>
      {sorted.length === 0 ? (
        <p className="m-0 text-[15px] text-ink-muted">{t("No decision yet. Yours will be version 1.")}</p>
      ) : (
        <ol className="m-0 flex list-none flex-col gap-3 p-0">
          {sorted.map((d, i) => (
            <li key={d.version} className={`flex flex-col gap-1.5 rounded-xl p-4 ${i === 0 ? "bg-page" : "border border-line"}`}>
              <div className="flex flex-wrap items-center gap-2">
                <b className="text-[15px]">{t("Version {v}", { v: d.version })}</b>
                <DecisionChip status={d.status} />
                {i === 0 && <span className="text-xs font-semibold text-done">{t("Current")}</span>}
                <span className="text-[13px] text-ink-muted">
                  {t("by {name} · {when}", { name: d.reviewer_id, when: fmt.when(d.decided_at) })}
                </span>
              </div>
              <p className="m-0 text-[15px]">
                <span className="text-ink-muted">{label("field", "reason")} </span>
                {d.reason}
              </p>
              {extra
                .filter((f) => d[f])
                .map((f) => (
                  <p key={f} className="m-0 text-sm">
                    <span className="text-ink-muted">{label("field", f)} </span>
                    {f === "feedback_label" ? label("feedback", String(d[f])) : String(d[f])}
                  </p>
                ))}
            </li>
          ))}
        </ol>
      )}
    </section>
  );
}

/* --------------------------------------------------------------------- page */
export default function Decide() {
  const { guard } = useEditGate();
  const { t, tr, label, official, help, text, role: roleName, screen, apiMsg, fmt } = useT();
  const formatNumber = fmt.number;
  const { email } = useIdentity();
  const { selected, selectedDetail, loading: runsLoading, error: runsError, reload, refreshSelected } = useRuns();
  const { role, canDecide } = useRole();
  const alertId = useAlertIdParam();
  const navigate = useNavigate();
  const runId = selected?.run_id;

  const [list, setList] = useState<AlertsAnswer | null>(null);
  const [rules, setRules] = useState<ReviewRules | null>(null);
  const [detail, setDetail] = useState<AlertDetailAnswer | null>(null);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [tick, setTick] = useState(0);

  const [status, setStatus] = useState<string>("");
  const [values, setValues] = useState<Record<string, string>>({});
  const [reviewer, setReviewer] = useState<string>(readName);
  const [fieldErrors, setFieldErrors] = useState<Record<string, string>>({});
  const [summary, setSummary] = useState<{ title: string; messages: string[] } | null>(null);
  const [saving, setSaving] = useState(false);
  const [toast, setToast] = useState<string | null>(null);
  // AI suggestion (D-070). The decision body carries no AI field: when the decision is saved, the server
  // links it to the latest suggestion on this alert and works out accepted unchanged / edited / rejected.
  const [, setAiSuggestion] = useState<AiSuggestion | null>(null);
  const [aiRound, setAiRound] = useState(0);
  const summaryRef = useRef<HTMLDivElement>(null);

  /* list (order, progress, next) + rules */
  useEffect(() => {
    if (!runId) return;
    const ctrl = new AbortController();
    listAlerts(runId, {}, ctrl.signal)
      .then(setList)
      .catch((e) => {
        if ((e as Error)?.name !== "AbortError") setLoadError(e instanceof ApiError ? e.message : text("genericError"));
      });
    return () => ctrl.abort();
  }, [runId, tick]);
  useEffect(() => {
    if (!runId) return;
    const ctrl = new AbortController();
    getReviewRules(runId, ctrl.signal)
      .then(setRules)
      .catch((e) => {
        if ((e as Error)?.name !== "AbortError") setLoadError(e instanceof ApiError ? e.message : text("genericError"));
      });
    return () => ctrl.abort();
  }, [runId]);

  /* the alert */
  useEffect(() => {
    if (!runId || !alertId) return;
    const ctrl = new AbortController();
    setLoadError(null);
    getAlert(runId, alertId, ctrl.signal)
      .then(setDetail)
      .catch((e) => {
        if ((e as Error)?.name === "AbortError") return;
        setLoadError(
          e instanceof ApiError && e.status === 404
            ? t("This alert is not part of the check you are looking at.")
            : e instanceof ApiError
              ? e.message
              : text("genericError"),
        );
      });
    return () => ctrl.abort();
  }, [runId, alertId, tick]);

  /* a new alert: empty form */
  useEffect(() => {
    setStatus("");
    setValues({});
    setFieldErrors({});
    setSummary(null);
    setAiSuggestion(null);
  }, [alertId, runId]);

  const rows = list?.alerts ?? [];
  const index = alertId ? rows.findIndex((r) => r.alert_id === alertId) : -1;
  const nextUndecided = useMemo(() => {
    if (!rows.length) return null;
    const start = index < 0 ? 0 : index + 1;
    for (let k = 0; k < rows.length; k++) {
      const r = rows[(start + k) % rows.length]!;
      if (r.alert_id !== alertId && (r.review_status ?? "New") === "New") return r.alert_id;
    }
    return null;
  }, [rows, index, alertId]);
  const allDecided = !!list && list.total > 0 && (list.counts?.open ?? 1) === 0;

  /* /decide without an alert: go to the first undecided one */
  useEffect(() => {
    if (alertId || !list) return;
    const first = list.alerts.find((r) => (r.review_status ?? "New") === "New");
    if (first) navigate(decidePath(first.alert_id), { replace: true });
  }, [alertId, list, navigate]);

  const afterChange = useCallback(() => {
    setTick((t) => t + 1);
    refreshSelected();
  }, [refreshSelected]);

  const choosable = rules?.choosable_statuses ?? [];
  const extraFields = status ? (rules?.extra_by_status?.[status] ?? []) : [];
  const commonFields = (rules?.common_required ?? ["reviewer_id", "reason"]).filter((f) => f !== "reviewer_id");

  async function submit(e: FormEvent) {
    e.preventDefault();
    if (!runId || !alertId || !canDecide || saving) return;
    if (guard()) return;
    setSaving(true);
    setFieldErrors({});
    setSummary(null);
    const body: Record<string, string | undefined> = {
      alert_id: alertId,
      status: status || undefined,
      reviewer_id: (email ?? reviewer).trim() || undefined,
      role,
    };
    for (const f of [...commonFields, ...extraFields]) body[f] = values[f]?.trim() || undefined;
    try {
      const out = await saveDecision(runId, body);
      try {
        if (!email) window.localStorage.setItem(REVIEWER_KEY, reviewer.trim());
      } catch {
        /* ignore */
      }
      setToast(t("Saved as version {v}", { v: out.decision.version }));
      setStatus("");
      setValues({});
      setAiSuggestion(null);
      setAiRound((n) => n + 1);
      afterChange();
    } catch (err) {
      if (err instanceof ApiError) {
        const fields = { ...err.fields };
        setFieldErrors(fields);
        const msgs = err.messages.length ? err.messages : [err.message];
        setSummary({
          title: err.status === 403 ? err.message : apiMsg((err.detail as { detail?: string })?.detail ?? err.message),
          messages: err.status === 403 ? [] : msgs,
        });
      } else setSummary({ title: text("genericError"), messages: [] });
      window.setTimeout(() => summaryRef.current?.focus(), 0);
    } finally {
      setSaving(false);
    }
  }

  function focusField(field: string | null) {
    if (!field) return;
    const el = document.getElementById(`f-${field}`) ?? document.querySelector<HTMLElement>(`[name="status"]`);
    el?.focus();
  }

  /* ---------------------------------------------------------- empty states */
  const header = (
    <PageHeader
      step={3}
      title={screen("decide")}
      purpose={t("Look at the alert, choose what it means, and say why. Your decision is saved in the proof folder and never erased.")}
      note={text("alertNote")}
      aside={
        alertId ? (
          <div className="flex flex-wrap gap-2">
            <Link to={alertPath(alertId)} className="btn-secondary min-h-[44px] px-3.5 py-2.5 text-[15px]">
              {t("← Back to the list")}
            </Link>
            {nextUndecided ? (
              <Link to={decidePath(nextUndecided)} className="btn-secondary min-h-[44px] px-3.5 py-2.5 text-[15px]">
                {t("Next alert →")}
              </Link>
            ) : null}
          </div>
        ) : undefined
      }
    />
  );

  if (runsLoading && !selected)
    return (
      <>
        {header}
        <div className="panel">
          <Loading />
        </div>
      </>
    );
  if (runsError)
    return (
      <>
        {header}
        <ErrorBox message={runsError} onRetry={reload} />
      </>
    );
  if (!selected)
    return (
      <>
        {header}
        <section className="panel flex flex-col items-start gap-3">
          <h2 className="m-0 text-2xl font-extrabold">{t("No check yet")}</h2>
          <p className="m-0 text-[15px] text-ink-muted">{t("Start a check first, then decide on what AEGIS found.")}</p>
          <Link to="/" className="btn-primary">
            {t("Start a check →")}
          </Link>
        </section>
      </>
    );
  if (loadError && !detail)
    return (
      <>
        {header}
        <ErrorBox message={loadError} onRetry={() => setTick((t) => t + 1)} />
        <div>
          <Link to="/alerts" className="btn-secondary">
            ← Back to the list
          </Link>
        </div>
      </>
    );

  // D-058: closing is possible at any time (aegis allows it). All decided: shown at the top;
  // otherwise at the bottom of the page, saying how many alerts stay not decided.
  const openCount = list?.counts?.open ?? 0;
  const closeCardAny =
    list && list.total > 0 ? (
      <CloseReviewCard
        key={`${selected.run_id}-${allDecided}`}
        runId={selected.run_id}
        defaultName={email ?? reviewer}
        open={allDecided ? 0 : openCount}
        onClosed={() => {
          afterChange();
          reload();
        }}
      />
    ) : null;
  const closeCard = allDecided ? closeCardAny : null;
  const closeCardLater = allDecided ? null : closeCardAny;

  if (!alertId) {
    if (!list)
      return (
        <>
          {header}
          <div className="panel">
            <Loading text={t("Looking for the next alert to decide…")} />
          </div>
        </>
      );
    return (
      <>
        {header}
        <Reminders runId={selected.run_id} rows={list.alerts} refreshKey={tick} />
        {list.total === 0 ? (
          <section className="panel flex flex-col gap-2">
            <h2 className="m-0 text-2xl font-extrabold">{t("Nothing to decide")}</h2>
            <p className="m-0 text-[15px] text-ink-muted">{t("AEGIS did not flag any number in this check.")}</p>
          </section>
        ) : (
          <section className="panel flex flex-col items-start gap-3">
            <h2 className="m-0 text-2xl font-extrabold">{t("Everything is decided")}</h2>
            <p className="m-0 text-[15px] text-ink-muted">
              {t("All {n} alerts of this check have a decision. You can still change one from the list.", { n: formatNumber(list.total) })}
            </p>
            <Link to="/alerts" className="btn-secondary">
              {t("See the list")}
            </Link>
          </section>
        )}
        {closeCard}
      </>
    );
  }

  const current = detail && detail.alert?.alert_id === alertId ? detail : null;
  if (!current)
    return (
      <>
        {header}
        <div className="panel">
          <Loading text={t("Loading this alert…")} />
        </div>
      </>
    );

  const a = current.alert;
  const item = current.item ?? a;
  const history = (current.review?.history ?? []) as Decision[];
  const currentStatus = current.review?.current_status ?? item.review_status ?? "New";
  const ways = (Array.isArray(a.methods) ? a.methods.length : item.methods?.length) || 1;
  const score = typeof a.score === "number" ? a.score : null;
  const limit = typeof a.threshold === "number" ? a.threshold : null;
  const roleLabel = roleName(role);
  const decided = list?.counts?.decided ?? selectedDetail?.counts?.alerts_decided ?? 0;
  const total = list?.total ?? selectedDetail?.counts?.alerts_total ?? 0;

  return (
    <>
      {header}
      <Reminders runId={selected.run_id} rows={list?.alerts} refreshKey={tick} />
      {closeCard}

      <div className="flex flex-wrap items-start gap-5">
        {/* alert recap */}
        <section className="panel flex min-w-0 flex-[2_1_340px] flex-col gap-3.5 p-6" aria-labelledby="recap-title">
          <div className="flex flex-wrap items-center gap-2">
            <ImportanceChip severity={a.severity} />
            <span className="text-xs text-ink-muted">
              {t("Alert {i} of {n}", { i: index >= 0 ? formatNumber(index + 1) : "—", n: formatNumber(rows.length || total) })}
            </span>
            <span className="ml-auto">
              <DecisionChip status={currentStatus} />
            </span>
          </div>
          <h2 id="recap-title" className="m-0 text-[22px] font-extrabold">
            {label("country", a.country)} · {label("series", a.series)} · {a.period}
          </h2>
          <OriginalText block className="m-0 rounded-xl bg-page p-3.5 text-[15px] leading-[1.55]">{a.summary}</OriginalText>
          <ul className="m-0 pl-[18px] text-sm leading-relaxed text-[#344054]">
            <li>{t("Why it was flagged: {reason}", { reason: label("reason", a.reason_code) })}</li>
            {score !== null && limit !== null && (
              <li>
                {t("How far from normal: score {score}, the limit is {limit}", { score: formatNumber(Math.round(score * 10) / 10), limit: formatNumber(Math.round(limit * 10) / 10) })}
              </li>
            )}
            <li>
              {ways === 1 ? t("Found in 1 way") : t("Found in {n} different ways", { n: ways })}
            </li>
          </ul>
          <Link to={alertPath(a.alert_id)} className="text-sm font-semibold">
            {t("See the chart and all numbers")}
          </Link>
          <span className="text-[13px] text-ink-muted">
            {t("{decided} of {total} alerts decided in this check", { decided: formatNumber(decided), total: formatNumber(total) })}
          </span>
          <span className="auditor">
            {text("auditorPrefix")} {a.anomaly_code ?? ""} · {a.control_id ?? ""} · {t("alert")}{" "}
            <span className="mono break-all">{a.alert_id}</span>
          </span>
        </section>

        {/* decision form */}
        <section className="panel flex min-w-0 flex-[3_1_480px] flex-col gap-[18px] p-6" aria-labelledby="form-title">
          <h2 id="form-title" className="m-0 text-[22px] font-extrabold">
            {t("What do you think it is?")}
          </h2>

          {!canDecide && (
            <p className="m-0 rounded-xl border-l-4 border-l-soon bg-soon-bg px-4 py-3 text-[15px]" role="note">
              {tr("You are looking as {role}. Only a {reviewer} can save a decision, so the form is read-only. You can still read the alert and its history.", {
                role: <b>{roleLabel}</b>,
                reviewer: <b>{roleName("reviewer")}</b>,
              })}
            </p>
          )}

          {summary && (
            <div
              ref={summaryRef}
              tabIndex={-1}
              role="alert"
              className="flex flex-col gap-2 rounded-xl border border-[#F5C2C7] bg-accent-soft px-4 py-3"
            >
              <b className="text-[15px]">{summary.title}</b>
              {summary.messages.length > 0 && (
                <ul className="m-0 flex list-none flex-col gap-1 p-0 text-sm">
                  {summary.messages.map((m, i) => {
                    const field = Object.entries(fieldErrors).find(([, v]) => v.includes(m))?.[0] ?? null;
                    return (
                      <li key={i}>
                        {field && field !== "form" ? (
                          <button
                            type="button"
                            onClick={() => focusField(field)}
                            className="cursor-pointer border-0 bg-transparent p-0 text-left text-sm text-ink underline underline-offset-[3px] hover:text-accent"
                          >
                            {m}
                          </button>
                        ) : (
                          m
                        )}
                      </li>
                    );
                  })}
                </ul>
              )}
            </div>
          )}

          {canDecide && runId && alertId && (
            <AiSuggestionBox
              key={`${runId}|${alertId}|${aiRound}`}
              runId={runId}
              alertId={alertId}
              choosable={choosable}
              onSuggestion={setAiSuggestion}
              onUse={(s) => {
                if (choosable.includes(s.suggested_status)) setStatus(s.suggested_status);
                setValues((old) => ({
                  ...old,
                  ...(s.reason_draft ? { reason: s.reason_draft } : {}),
                  ...(s.feedback_label ? { feedback_label: s.feedback_label } : {}),
                }));
                setFieldErrors({});
                window.setTimeout(() => document.querySelector<HTMLElement>('[name="status"]:checked')?.focus(), 0);
              }}
            />
          )}

          <form onSubmit={submit} noValidate className="flex flex-col gap-[18px]">
            <fieldset disabled={!canDecide || saving} className="m-0 flex min-w-0 flex-col gap-[18px] border-0 p-0">
              <div className="flex flex-col gap-2">
                <div
                  role="radiogroup"
                  aria-label={t("Your decision")}
                  aria-describedby={fieldErrors.status ? "f-status-error" : undefined}
                  className="grid grid-cols-1 gap-3 sm:grid-cols-2"
                >
                  {choosable.map((s) => {
                    const st = CHOICE_STYLE[s] ?? { color: "#111111", tint: "#F2F2F2" };
                    const on = status === s;
                    return (
                      <label
                        key={s}
                        className="flex min-h-[44px] cursor-pointer flex-col gap-1 rounded-choice border-2 px-4 py-3.5 has-[:focus-visible]:outline has-[:focus-visible]:outline-[3px] has-[:focus-visible]:outline-offset-2 has-[:focus-visible]:outline-accent"
                        style={{ background: on ? st.tint : "#FFFFFF", borderColor: on ? st.color : "#EBEBEB" }}
                      >
                        <input
                          type="radio"
                          name="status"
                          value={s}
                          checked={on}
                          onChange={() => {
                            setStatus(s);
                            setFieldErrors((f) => ({ ...f, status: "" }));
                          }}
                          className="sr-only"
                        />
                        <span className="flex items-center justify-between gap-2">
                          <span className="text-base font-bold" style={{ color: st.color }}>
                            {label("status", s)}
                          </span>
                          <span
                            className="flex h-5 w-5 shrink-0 items-center justify-center rounded-full border-2"
                            style={{ borderColor: on ? st.color : "#CFCFCF", background: on ? st.color : "transparent" }}
                            aria-hidden="true"
                          >
                            {on && <span className="h-2 w-2 rounded-full bg-white" />}
                          </span>
                        </span>
                        <span className="text-[13px] leading-[1.4] text-info">{help("status", s)}</span>
                        <span className="text-[11px] text-[#5C6370]">{t("Official status: {status}", { status: official("status", s) })}</span>
                      </label>
                    );
                  })}
                </div>
                {fieldErrors.status && (
                  <span id="f-status-error" className="text-[13px] font-semibold text-accent">
                    {fieldErrors.status}
                  </span>
                )}
              </div>

              <div className="flex flex-col gap-3.5 border-t border-chip pt-4">
                {!status && (
                  <p className="m-0 text-sm text-ink-muted">{t("Choose one of the four answers above: the questions to answer appear here.")}</p>
                )}
                {[...commonFields, ...extraFields].map((f) => (
                  <Field
                    key={f}
                    field={f}
                    value={values[f] ?? ""}
                    error={fieldErrors[f]}
                    rules={rules}
                    onChange={(v) => {
                      setValues((old) => ({ ...old, [f]: v }));
                      if (fieldErrors[f]) setFieldErrors((old) => ({ ...old, [f]: "" }));
                    }}
                  />
                ))}
                <div className="flex flex-wrap items-start gap-3.5">
                  {email ? (
                    <div className="flex flex-[1_1_200px] flex-col gap-1">
                      <RecordedAs email={email} />
                      {fieldErrors.reviewer_id && (
                        <span role="alert" className="text-[13px] font-semibold text-accent">
                          {fieldErrors.reviewer_id}
                        </span>
                      )}
                    </div>
                  ) : (
                  <div className="flex flex-[1_1_200px] flex-col gap-1.5">
                    <label htmlFor="f-reviewer_id" className="text-sm font-semibold">
                      {label("field", "reviewer_id")} <span className="text-[13px] font-normal text-ink-muted">{t("Required")}</span>
                    </label>
                    <input
                      id="f-reviewer_id"
                      value={reviewer}
                      onChange={(e) => {
                        setReviewer(e.target.value);
                        if (fieldErrors.reviewer_id) setFieldErrors((old) => ({ ...old, reviewer_id: "" }));
                      }}
                      autoComplete="username"
                      aria-invalid={fieldErrors.reviewer_id ? true : undefined}
                      aria-describedby={fieldErrors.reviewer_id ? "f-reviewer_id-error" : undefined}
                      className={`min-h-[44px] rounded-[10px] border px-3 py-3 text-base disabled:bg-page ${
                        fieldErrors.reviewer_id ? "border-accent" : "border-field"
                      }`}
                    />
                    {fieldErrors.reviewer_id && (
                      <span id="f-reviewer_id-error" className="text-[13px] font-semibold text-accent">
                        {fieldErrors.reviewer_id}
                      </span>
                    )}
                  </div>
                  )}
                  <span className={`flex-[1_1_200px] ${email ? "pt-3" : "pt-8"} text-[13px] text-ink-muted`}>{t("Date and time are added for you when you save.")}</span>
                </div>
              </div>
            </fieldset>
            {fieldErrors.alert_id && <p className="m-0 text-[13px] font-semibold text-accent">{fieldErrors.alert_id}</p>}
            <div className="flex flex-wrap items-center gap-3">
              <button type="submit" className="btn-primary disabled:cursor-not-allowed disabled:opacity-60" disabled={!canDecide || saving}>
                {saving ? t("Saving…") : (
                  <>
                    <LockMark />
                    {t("Save my decision")}
                  </>
                )}
              </button>
              {nextUndecided && (
                <Link to={decidePath(nextUndecided)} className="btn-secondary">
                  {t("Next alert →")}
                </Link>
              )}
            </div>
          </form>
        </section>
      </div>

      <History history={history} />
      {closeCardLater}
      {toast && <Toast text={toast} onDone={() => setToast(null)} />}
    </>
  );
}

/* --------------------------------------------------------------- one field */
function Field({
  field,
  value,
  error,
  rules,
  onChange,
}: {
  field: string;
  value: string;
  error?: string;
  rules: ReviewRules | null;
  onChange: (v: string) => void;
}) {
  const id = `f-${field}`;
  const { t, label, help } = useT();
  const describedBy = error ? `${id}-error` : undefined;
  const cls = `rounded-[10px] border px-3 py-3 text-base font-normal disabled:bg-page ${error ? "border-accent" : "border-field"}`;
  const isDate = rules?.date_fields?.includes(field) ?? field === "target_review_date";
  return (
    <div className="flex flex-col gap-1.5">
      <label htmlFor={id} className="text-sm font-semibold" title={t("Stored as: {name}", { name: rules?.field_labels?.[field] ?? field })}>
        {label("field", field)} <span className="text-[13px] font-normal text-ink-muted">{t("Required")}</span>
      </label>
      {field === "feedback_label" ? (
        <select id={id} value={value} onChange={(e) => onChange(e.target.value)} aria-invalid={error ? true : undefined} aria-describedby={describedBy} className={`min-h-[44px] bg-card ${cls}`}>
          <option value="">{help("field", field) || t("Pick a reason")}</option>
          {(rules?.feedback_labels ?? []).map((c) => (
            <option key={c} value={c}>
              {label("feedback", c)}
            </option>
          ))}
        </select>
      ) : isDate ? (
        <input id={id} type="date" value={value} onChange={(e) => onChange(e.target.value)} aria-invalid={error ? true : undefined} aria-describedby={describedBy} className={`min-h-[44px] max-w-[260px] ${cls}`} />
      ) : LONG_TEXT.has(field) ? (
        <textarea id={id} rows={3} value={value} onChange={(e) => onChange(e.target.value)} placeholder={help("field", field)} aria-invalid={error ? true : undefined} aria-describedby={describedBy} className={cls} />
      ) : (
        <input id={id} value={value} onChange={(e) => onChange(e.target.value)} placeholder={help("field", field)} aria-invalid={error ? true : undefined} aria-describedby={describedBy} className={`min-h-[44px] ${cls}`} />
      )}
      {error && (
        <span id={`${id}-error`} className="text-[13px] font-semibold text-accent">
          {error}
        </span>
      )}
    </div>
  );
}
