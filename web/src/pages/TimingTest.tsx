import { RecordedAs, useIdentity } from "../lib/identity";
import { LockMark, NeedsRole, useEditGate } from "../lib/session";
import { useCallback, useEffect, useMemo, useRef, useState, type FormEvent } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { PageHeader } from "../components/PageHeader";
import { ErrorBox, Loading } from "../components/States";
import { ImportanceChip } from "../components/Chips";
import { SelectField, TextField, rememberName, rememberedName } from "../components/Form";
import {
  ApiError,
  listAlerts,
  rt,
  type AlertRow,
  type RtBareAlert,
  type RtResults,
  type RtSessionAnswer,
  type RtSessionRow,
  type RtSettings,
} from "../lib/api";
import { useRuns } from "../lib/state";
import { DECISIONS } from "../lib/words";
import { useT, type I18n } from "../lib/i18n";
import { AlertSummary, OriginalText } from "../components/OriginalText";

const where = (seriesId: string, label: I18n["label"]) => {
  const [c, s] = seriesId.split(".");
  return `${label("country", c)} · ${label("series", s)}`;
};
const secsIn = (nf: I18n["fmt"]) => (v: number | null | undefined) => (typeof v === "number" ? `${nf.number(Math.round(v * 10) / 10, 1)} s` : "—");

function LabelBadge({ value, big = false }: { value: string; big?: boolean }) {
  const rehearsal = value !== "real";
  const { t } = useT();
  return (
    <span
      className={`inline-block rounded-full font-bold tracking-[0.04em] ${big ? "px-4 py-2 text-sm" : "px-2.5 py-1 text-xs"} ${
        rehearsal ? "bg-soon-bg text-soon" : "bg-done-bg text-done"
      }`}
      title={t("Official label: {value}", { value })}
    >
      {rehearsal ? t("REHEARSAL") : t("REAL TEST")}
    </span>
  );
}

/* ================================================================ results */
function ResultsView({ res, mdUrl, title }: { res: RtResults; mdUrl: string; title: string }) {
  const rehearsal = res.label !== "real";
  const { t, label, fmt } = useT();
  const formatNumber = fmt.number;
  const formatPct = fmt.pct;
  const secs = secsIn(fmt);
  return (
    <section className="panel flex flex-col gap-4 p-6" aria-labelledby="res-title">
      <div className="flex flex-wrap items-center gap-3">
        <h2 id="res-title" className="m-0 text-[22px] font-extrabold">
          {title}
        </h2>
        <LabelBadge value={res.label} big />
      </div>
      {res.label_note && (
        <p className={`m-0 rounded-xl px-4 py-3 text-[15px] font-semibold ${rehearsal ? "bg-soon-bg text-soon" : "bg-done-bg text-done"}`}>
          <OriginalText>{res.label_note}</OriginalText>
        </p>
      )}
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
        {[
          { k: t("Typical time with format A"), v: secs(res.median_seconds_A), s: t("bare list · middle value (median)") },
          { k: t("Typical time with format B"), v: secs(res.median_seconds_B), s: t("explained cards · middle value (median)") },
          {
            k: t("Same decision in both formats"),
            v: formatPct(res.agreement_pct ?? null),
            s: t("{n} alerts compared", { n: formatNumber(res.pairs_compared ?? null) }),
          },
          {
            k: t("Still open"),
            v: formatNumber(res.unresolved ?? null),
            s: t('{a} "{status}", {b} not decided', { a: formatNumber(res.unresolved_deferred ?? null), status: label("status", "Deferred"), b: formatNumber(res.unresolved_no_decision ?? null) }),
          },
        ].map((x) => (
          <div key={x.k} className="card flex flex-col gap-1 p-4">
            <span className="text-sm text-ink-muted">{x.k}</span>
            <span className="font-title text-[34px] font-extrabold leading-tight">{x.v}</span>
            <span className="text-xs text-ink-muted">{x.s}</span>
          </div>
        ))}
      </div>
      {res.time_saving_note && (
        <p className="m-0 text-[15px]">
          <OriginalText>{res.time_saving_note}</OriginalText>
        </p>
      )}
      {res.order_effect?.note && (
        <p className="m-0 text-sm text-ink-muted">
          <OriginalText>{res.order_effect.note}</OriginalText>
        </p>
      )}
      {(res.disagreements?.length ?? 0) > 0 && (
        <div className="flex flex-col gap-2">
          <h3 className="m-0 text-[17px] font-extrabold">{t("Different decisions between A and B")}</h3>
          <ul className="m-0 flex list-disc flex-col gap-1 pl-5 text-sm">
            {res.disagreements!.map((d, i) => (
              <li key={`${d.session_id}-${d.alert_id}-${i}`}>
                {t("{id}: A = {a}, B = {b}", { id: "\u0000", a: label("status", d.status_A), b: label("status", d.status_B) })
                  .split("\u0000")
                  .map((part, j) => (j === 0 ? <span key={j}>{part}</span> : <span key={j}><span className="font-mono text-xs">{d.alert_id}</span>{part}</span>))}
              </li>
            ))}
          </ul>
        </div>
      )}
      <div className="flex flex-wrap items-center gap-3">
        <a href={mdUrl} download className="btn-secondary min-h-[44px] px-4 py-2 text-sm">
          {t("Download the results (Markdown)")}
        </a>
        <span className="auditor">
          {t("{s} session(s) · {r} reviewer(s) · {d} timed decisions · Official: reviewer-time test (FR-EVAL-05)", {
            s: formatNumber(res.sessions ?? null),
            r: formatNumber(res.reviewers ?? null),
            d: formatNumber(res.decisions ?? null),
          })}
        </span>
      </div>
    </section>
  );
}

/* ================================================================ running a session */
function SessionView({ id, onBack }: { id: string; onBack: () => void }) {
  const { guard, locked, why } = useEditGate("timing.run");
  const { t, label, official, help, text, fmt: nf } = useT();
  const formatNumber = nf.number;
  const [data, setData] = useState<RtSessionAnswer | null>(null);
  const [listA, setListA] = useState<RtBareAlert[] | null>(null);
  const [listB, setListB] = useState<AlertRow[] | null>(null);
  const [results, setResults] = useState<RtResults | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [saveError, setSaveError] = useState<string | null>(null);
  const [tick, setTick] = useState(0);
  const [readyFor, setReadyFor] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    const ctrl = new AbortController();
    setError(null);
    Promise.all([rt.session(id, ctrl.signal), rt.alerts<RtBareAlert>(id, "A", ctrl.signal), rt.alerts<AlertRow>(id, "B", ctrl.signal)])
      .then(([s, a, b]) => {
        setData(s);
        setListA(a);
        setListB(b);
      })
      .catch((e: unknown) => {
        if ((e as Error)?.name === "AbortError") return;
        setError(e instanceof ApiError ? e.message : text("genericError"));
      });
    return () => ctrl.abort();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [id]);

  const refresh = useCallback(() => setTick((t) => t + 1), []);
  useEffect(() => {
    if (tick === 0) return;
    const ctrl = new AbortController();
    rt.session(id, ctrl.signal)
      .then(setData)
      .catch(() => {});
    return () => ctrl.abort();
  }, [id, tick]);

  const s = data?.session;
  const decided = useMemo(() => {
    const m = { A: new Set<string>(), B: new Set<string>() } as Record<string, Set<string>>;
    for (const d of data?.latest ?? []) m[d.format]?.add(d.alert_id);
    return m;
  }, [data]);
  const order = (s?.format_order ?? "AB").split("") as Array<"A" | "B">;
  const fmt = order.find((f) => (decided[f]?.size ?? 0) < (s?.n_alerts ?? 0)) ?? null;
  const current =
    fmt === "A"
      ? listA?.find((a) => !decided.A.has(a.alert_id)) ?? null
      : fmt === "B"
        ? listB?.find((a) => !decided.B.has(a.alert_id)) ?? null
        : null;
  const currentId = current?.alert_id ?? null;

  // results once every alert is decided in both formats
  useEffect(() => {
    if (!data || fmt) return;
    const ctrl = new AbortController();
    rt.results(id, ctrl.signal)
      .then(setResults)
      .catch((e: unknown) => {
        if ((e as Error)?.name === "AbortError") return;
        setError(e instanceof ApiError ? e.message : text("genericError"));
      });
    return () => ctrl.abort();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [id, data, fmt]);

  // the timer: starts when an alert is shown, stops when a decision is chosen
  const start = useRef<{ t: number; iso: string } | null>(null);
  const [elapsed, setElapsed] = useState(0);
  const running = !!currentId && readyFor === fmt && !saving;
  useEffect(() => {
    if (!currentId || readyFor !== fmt) return;
    start.current = { t: performance.now(), iso: new Date().toISOString() };
    setElapsed(0);
    const h = window.setInterval(() => start.current && setElapsed((performance.now() - start.current.t) / 1000), 200);
    return () => window.clearInterval(h);
  }, [currentId, readyFor, fmt]);

  async function choose(status: string) {
    if (!s || !fmt || !currentId || !start.current || saving) return;
    if (guard()) return;
    const seconds = Math.round(((performance.now() - start.current.t) / 1000) * 10) / 10;
    setSaving(true);
    setSaveError(null);
    try {
      await rt.decide(s.session_id, { format: fmt, alert_id: currentId, status, seconds, started_at: start.current.iso, ended_at: new Date().toISOString() });
      refresh();
    } catch (e) {
      setSaveError(e instanceof ApiError ? e.message : text("genericError"));
    } finally {
      setSaving(false);
    }
  }

  if (error) return <ErrorBox message={error} onRetry={onBack} />;
  if (!data || !s || !listA || !listB)
    return (
      <div className="panel">
        <Loading text={t("Loading the session…")} />
      </div>
    );

  const nA = decided.A.size;
  const nB = decided.B.size;
  const mm = Math.floor(elapsed / 60);
  const ss = Math.floor(elapsed % 60);

  return (
    <>
      <section className="card flex flex-wrap items-center gap-x-5 gap-y-2 p-5" aria-label={t("Session")}>
        <LabelBadge value={s.label} big />
        <span className="text-[15px]">
          {t("Reviewer {name} · {n} alerts · {order}", { name: s.reviewer_id, n: s.n_alerts, order: label("timingOrder", s.format_order) })}
        </span>
        <span className="auditor font-mono">{s.session_id}</span>
        <button type="button" className="btn-secondary ml-auto min-h-[44px] px-4 py-2 text-sm" onClick={onBack}>
          {t("Back to the timing test")}
        </button>
      </section>

      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2" aria-label={t("Progress")}>
        {order.map((f) => {
          const n = f === "A" ? nA : nB;
          return (
            <div key={f} className={`card flex flex-col gap-2 p-4 ${fmt === f ? "border-ink" : ""}`}>
              <span className="text-sm font-semibold">
                {label("timingFormat", f)} {fmt === f && <span className="text-accent">{t("· now")}</span>}
              </span>
              <div className="h-2 overflow-hidden rounded-full bg-chip" role="progressbar" aria-valuemin={0} aria-valuemax={s.n_alerts} aria-valuenow={n} aria-label={t("{format}: {n} of {total} decided", { format: label("timingFormat", f), n, total: s.n_alerts })}>
                <div className="h-full bg-ink" style={{ width: `${(n / Math.max(1, s.n_alerts)) * 100}%` }} />
              </div>
              <span className="text-xs text-ink-muted">
                {t("{n} of {total} decided", { n, total: s.n_alerts })}
              </span>
            </div>
          );
        })}
      </div>

      {fmt && readyFor !== fmt && (
        <section className="panel flex flex-col items-start gap-3 p-6" aria-labelledby="ready-title">
          <h2 id="ready-title" className="m-0 text-[22px] font-extrabold">
            {t((fmt === "A" ? nA : nB) > 0 ? "Continue with {format}" : order[0] === fmt ? "First: {format}" : "Next: {format}", { format: label("timingFormat", fmt) })}
          </h2>
          <p className="m-0 text-[15px] text-ink-body">{help("timingFormat", fmt)}</p>
          <p className="m-0 text-[15px] text-ink-body">
            {t("The clock starts when an alert appears and stops when you choose. Decide as you would at work; there is no right answer to find.")}
          </p>
          <button type="button" className="btn-primary disabled:cursor-not-allowed disabled:opacity-60" disabled={locked} title={why || undefined} onClick={() => !guard() && setReadyFor(fmt)}>
            <LockMark perm="timing.run" />
            {t("Start {format}", { format: label("timingFormat", fmt).split(" –")[0] ?? "" })}
          </button>
        </section>
      )}

      {fmt && readyFor === fmt && current && (
        <section className="panel flex flex-col gap-4 p-6" aria-labelledby="alert-title" aria-busy={saving}>
          <div className="flex flex-wrap items-start justify-between gap-4">
            <div className="flex flex-col gap-1">
              <span className="text-sm text-ink-muted">
                {t("{format} · alert {i} of {n}", { format: label("timingFormat", fmt), i: (fmt === "A" ? nA : nB) + 1, n: s.n_alerts })}
              </span>
              <h2 id="alert-title" className="m-0 text-[26px] font-extrabold">
                {fmt === "A" ? where((current as RtBareAlert).series_id, label) : `${label("country", (current as AlertRow).country)} · ${label("series", (current as AlertRow).series)}`}{" "}
                <span className="text-ink-muted">· {current.period}</span>
              </h2>
            </div>
            <div className="flex flex-col items-end" aria-live="off">
              <span className="text-xs font-semibold text-ink-muted">{t("Time on this alert")}</span>
              <span className="font-title text-[48px] font-extrabold leading-none tabular-nums" role="timer" aria-label={t("{n} seconds", { n: Math.floor(elapsed) })}>
                {mm}:{String(ss).padStart(2, "0")}
              </span>
            </div>
          </div>

          {fmt === "A" ? (
            <p className="m-0 text-[15px]">
              {t("Score {score}", { score: "" })}
              <span className="font-semibold">{typeof current.score === "number" ? nf.number(Number(current.score.toFixed(2)), 2) : "—"}</span>
              <span className="block text-xs text-ink-muted">{t("Format A shows only the place, the quarter and the score.")}</span>
            </p>
          ) : (
            <div className="flex flex-col gap-3">
              <span className="flex flex-wrap items-center gap-2">
                <ImportanceChip severity={(current as AlertRow).severity} />
                <span className="text-[15px] font-semibold">{label("reason", (current as AlertRow).reason_code)}</span>
                <span className="auditor">{official("method", (current as AlertRow).method)}</span>
              </span>
              <AlertSummary
                summary={(current as AlertRow).summary}
                summaryFr={(current as AlertRow).summary_fr}
                className="m-0 max-w-[820px] text-[16px] leading-relaxed"
              />
              {Array.isArray((current as AlertRow).supporting_observations) && (
                <div className="flex flex-wrap gap-2" aria-label={t("Values around this quarter")}>
                  {((current as AlertRow).supporting_observations as Array<{ period: string; value: number | null; series_id?: string }>)
                    .slice(0, 10)
                    .map((o, i) => (
                      <span key={`${o.period}-${o.series_id}-${i}`} className={`rounded-lg px-2 py-1 text-xs ${o.period === current.period ? "bg-first-bg font-semibold" : "bg-chip"}`}>
                        {o.period}: {o.value == null ? t("empty") : formatNumber(o.value)}
                      </span>
                    ))}
                </div>
              )}
            </div>
          )}

          <fieldset className="m-0 flex flex-col gap-2 border-0 p-0">
            <legend className="mb-2 text-[15px] font-semibold">{t("What do you think it is?")}</legend>
            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 xl:grid-cols-4">
              {DECISIONS.map((d) => (
                <button key={d} type="button" disabled={!running} onClick={() => choose(d)} className="btn-secondary flex-col items-start text-left disabled:opacity-60">
                  <span>{label("status", d)}</span>
                  <span className="text-xs font-normal text-ink-muted">{help("status", d)}</span>
                </button>
              ))}
            </div>
          </fieldset>
          {saveError && <ErrorBox message={saveError} />}
          <span className="auditor">{t("The seconds are sent to AEGIS together with your choice.")}</span>
        </section>
      )}

      {!fmt && !results && (
        <div className="panel">
          <Loading text={t("Working out the results…")} />
        </div>
      )}
      {!fmt && results && <ResultsView res={results} mdUrl={rt.resultsMdUrl(s.session_id)} title={t("Results of this session")} />}
    </>
  );
}

/* ================================================================ set up + past sessions */
function Setup({ settings, onCreated }: { settings: RtSettings; onCreated: (id: string) => void }) {
  const { guard, locked, why } = useEditGate("timing.run");
  const { email } = useIdentity();
  const { runs, selected } = useRuns();
  const { t, tr, label, help, text, runDataLabel, fmt } = useT();
  const formatWhen = fmt.when;
  const usable = runs.filter((r) => r.status === "COMPLETED" && (r.alerts_total ?? 0) > 0);
  const [picked, setPicked] = useState("");
  // the list of checks may arrive after this form: fall back to the selected check, else the newest usable one
  const runId = usable.some((r) => r.run_id === picked)
    ? picked
    : selected && usable.some((r) => r.run_id === selected.run_id)
      ? selected.run_id
      : usable[0]?.run_id ?? "";
  const setRunId = setPicked;
  const [n, setN] = useState(String(settings.default_alerts));
  const [who, setWho] = useState(rememberedName);
  const [orderV, setOrderV] = useState(settings.orders[0] ?? "AB");
  const [lab, setLab] = useState("rehearsal");
  // D-15: "choose them myself" (the classic page's multiselect), sent as alert_ids
  const [manual, setManual] = useState(false);
  const [chosen, setChosen] = useState<string[]>([]);
  const [pool, setPool] = useState<AlertRow[] | null>(null);
  const [poolError, setPoolError] = useState<string | null>(null);
  useEffect(() => {
    setChosen([]);
    if (!manual || !runId) return;
    const ctrl = new AbortController();
    setPool(null);
    setPoolError(null);
    listAlerts(runId, {}, ctrl.signal)
      .then((a) => {
        // one alert per number (group), in the order of importance, as the automatic choice does
        const seen = new Set<string>();
        setPool(
          a.alerts.filter((r) => {
            const g = String(r.group_id ?? r.alert_id);
            if (seen.has(g)) return false;
            seen.add(g);
            return true;
          }),
        );
      })
      .catch((e: unknown) => {
        if ((e as Error)?.name !== "AbortError") setPoolError(e instanceof ApiError ? e.message : text("genericError"));
      });
    return () => ctrl.abort();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [manual, runId]);
  const toggle = (id: string) => setChosen((cur) => (cur.includes(id) ? cur.filter((x) => x !== id) : [...cur, id]));
  const [fields, setFields] = useState<Record<string, string>>({});
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function submit(e: FormEvent) {
    e.preventDefault();
    if (guard()) return;
    setFields({});
    setError(null);
    const f: Record<string, string> = {};
    if (!runId) f.run_id = t("Please choose the check to use.");
    const reviewerId = (email ?? who).trim();
    if (!reviewerId) f.reviewer_id = t("A reviewer ID is required.");
    if (Object.keys(f).length) {
      setFields(f);
      return;
    }
    if (!email) rememberName(reviewerId);
    setBusy(true);
    try {
      const sess = await rt.create(
        manual
          ? { run_id: runId, reviewer_id: reviewerId, format_order: orderV, alert_ids: chosen, label: lab }
          : { run_id: runId, reviewer_id: reviewerId, format_order: orderV, n_alerts: Number(n), label: lab },
      );
      onCreated(sess.session_id);
    } catch (err) {
      if (err instanceof ApiError && Object.keys(err.fields).length) setFields(err.fields);
      else setError(err instanceof ApiError ? err.message : text("genericError"));
    } finally {
      setBusy(false);
    }
  }

  const radio = "flex min-h-[44px] cursor-pointer items-start gap-3 rounded-xl border px-4 py-3 text-[15px]";
  return (
    <section className="panel flex flex-col gap-4 p-6" aria-labelledby="setup-title">
      <h2 id="setup-title" className="m-0 text-[22px] font-extrabold">
        {t("Set up a test")}
      </h2>
      <p className="m-0 max-w-[760px] text-[15px] leading-relaxed text-ink-body">
        {t("One reviewer decides on the same alerts twice: once with a bare list (format A) and once with the AEGIS explanations (format B). AEGIS picks the alerts (one per number) and times each decision.")}
      </p>
      {usable.length === 0 ? (
        <p className="m-0 rounded-xl bg-chip px-4 py-3 text-[15px]">
          {tr("No finished check with alerts yet. {link} first.", { link: <Link to="/">{t("Start a check")}</Link> })}
        </p>
      ) : (
        <form onSubmit={submit} noValidate className="flex flex-col gap-4">
          <div className="grid grid-cols-1 gap-4 lg:grid-cols-3">
            <SelectField id="rt-run" label={t("Check to use")} value={runId} onChange={(e) => setRunId(e.target.value)} error={fields.run_id} disabled={busy} className="lg:col-span-2">
              {usable.map((r) => (
                <option key={r.run_id} value={r.run_id}>
                  {t("{data} · {when} · {n} alerts", { data: runDataLabel(r), when: formatWhen(r.started_at), n: r.alerts_total ?? 0 })}
                  {r.replay_of ? t(" · run again") : ""}
                </option>
              ))}
            </SelectField>
            {!manual && (
            <TextField
              id="rt-n"
              label={t("Number of alerts")}
              type="number"
              min={settings.min_alerts}
              max={settings.max_alerts}
              value={n}
              onChange={(e) => setN(e.target.value)}
              error={fields.n_alerts}
              hint={t("Between {min} and {max}.", { min: settings.min_alerts, max: settings.max_alerts })}
              disabled={busy}
            />
            )}
          </div>
          <fieldset className="m-0 flex flex-col gap-2 border-0 p-0">
            <legend className="mb-1 text-sm font-semibold">{t("Which alerts?")}</legend>
            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
              <label className={`${radio} ${!manual ? "border-ink" : "border-field"}`}>
                <input type="radio" name="rt-which" checked={!manual} onChange={() => setManual(false)} className="mt-1 h-4 w-4 accent-ink" disabled={busy} />
                <span>
                  {t("AEGIS picks them")}
                  <span className="block text-xs text-ink-muted">{t("The same choice every time, one alert per number.")}</span>
                </span>
              </label>
              <label className={`${radio} ${manual ? "border-ink" : "border-field"}`}>
                <input type="radio" name="rt-which" checked={manual} onChange={() => setManual(true)} className="mt-1 h-4 w-4 accent-ink" disabled={busy} />
                <span>
                  {t("Choose them myself")}
                  <span className="block text-xs text-ink-muted">
                    {t("Tick between {min} and {max} alerts.", { min: settings.min_alerts, max: settings.max_alerts })}
                  </span>
                </span>
              </label>
            </div>
          </fieldset>
          {manual && (
            <fieldset className="m-0 flex flex-col gap-2 border-0 p-0" aria-describedby="rt-pick-count">
              <legend className="mb-1 text-sm font-semibold">{t("Alerts to use")}</legend>
              <span id="rt-pick-count" className={`text-sm ${chosen.length >= settings.min_alerts && chosen.length <= settings.max_alerts ? "text-done" : "text-ink-muted"}`} aria-live="polite">
                {t("{n} chosen (between {min} and {max})", { n: chosen.length, min: settings.min_alerts, max: settings.max_alerts })}
              </span>
              {poolError && <ErrorBox message={poolError} />}
              {!pool && !poolError && <Loading text={t("Loading the alerts…")} />}
              {pool && (
                <ul className="m-0 flex max-h-[360px] list-none flex-col gap-1 overflow-y-auto rounded-xl border border-line p-2">
                  {pool.map((r) => {
                    const on = chosen.includes(r.alert_id);
                    return (
                      <li key={r.alert_id}>
                        <label className={`flex min-h-[44px] cursor-pointer items-center gap-3 rounded-lg px-2 py-1.5 text-sm ${on ? "bg-chip" : "hover:bg-page"}`}>
                          <input type="checkbox" checked={on} onChange={() => toggle(r.alert_id)} disabled={busy} className="h-5 w-5 shrink-0 accent-ink" />
                          <ImportanceChip severity={r.severity} />
                          <span className="min-w-0">
                            <span className="font-semibold">
                              {label("country", r.country)} · {label("series", r.series)} · {r.period}
                            </span>
                            <span className="block text-xs text-ink-muted">{label("reason", r.reason_code)}</span>
                          </span>
                        </label>
                      </li>
                    );
                  })}
                </ul>
              )}
              {(fields.alert_ids || fields.n_alerts) && (
                <span role="alert" className="text-[13px] font-semibold text-accent">
                  {fields.alert_ids || fields.n_alerts}
                </span>
              )}
            </fieldset>
          )}
          {email ? (
            <div className="flex flex-col gap-1">
              <RecordedAs email={email} />
              {fields.reviewer_id && (
                <span role="alert" className="text-[13px] font-semibold text-accent">
                  {fields.reviewer_id}
                </span>
              )}
            </div>
          ) : (
            <TextField id="rt-who" label={t("Reviewer name or ID")} value={who} onChange={(e) => setWho(e.target.value)} error={fields.reviewer_id} disabled={busy} autoComplete="off" className="max-w-[420px]" />
          )}
          <fieldset className="m-0 flex flex-col gap-2 border-0 p-0">
            <legend className="mb-1 text-sm font-semibold">{t("Order of the two formats")}</legend>
            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
              {settings.orders.map((o) => (
                <label key={o} className={`${radio} ${orderV === o ? "border-ink" : "border-field"}`}>
                  <input type="radio" name="rt-order" value={o} checked={orderV === o} onChange={() => setOrderV(o)} className="mt-1 h-4 w-4 accent-ink" disabled={busy} />
                  <span>
                    {label("timingOrder", o)}
                    <span className="block text-xs text-ink-muted">{t("Official: order {o}", { o })}</span>
                  </span>
                </label>
              ))}
            </div>
            <span className="text-xs text-ink-muted">{t("Swap the order between reviewers: the second format is often faster because the alerts are already known.")}</span>
            {fields.format_order && <span role="alert" className="text-[13px] font-semibold text-accent">{fields.format_order}</span>}
          </fieldset>
          <fieldset className="m-0 flex flex-col gap-2 border-0 p-0">
            <legend className="mb-1 text-sm font-semibold">{t("Is this a real test or a rehearsal?")}</legend>
            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
              {settings.labels.map((l) => (
                <label key={l} className={`${radio} ${lab === l ? "border-ink" : "border-field"}`}>
                  <input type="radio" name="rt-label" value={l} checked={lab === l} onChange={() => setLab(l)} className="mt-1 h-4 w-4 accent-ink" disabled={busy} />
                  <span>
                    {label("timingLabel", l)}
                    <span className="block text-xs text-ink-muted">{help("timingLabel", l)}</span>
                  </span>
                </label>
              ))}
            </div>
            {fields.label && <span role="alert" className="text-[13px] font-semibold text-accent">{fields.label}</span>}
          </fieldset>
          {error && <ErrorBox message={error} />}
          <div>
            <button type="submit" disabled={busy || locked} title={why || undefined} className="btn-primary disabled:cursor-not-allowed disabled:opacity-60">
              {busy ? t("Setting up…") : (
                <>
                  <LockMark perm="timing.run" />
                  {t("Set up and begin →")}
                </>
              )}
            </button>
            <NeedsRole perm="timing.run" className="mt-2" />
          </div>
        </form>
      )}
    </section>
  );
}

export default function TimingTest() {
  const [params, setParams] = useSearchParams();
  const { t, label, entries, text, screen, fmt } = useT();
  const formatWhen = fmt.when;
  const sessionId = params.get("session");
  const [settings, setSettings] = useState<RtSettings | null>(null);
  const [sessions, setSessions] = useState<RtSessionRow[] | null>(null);
  const [summaryLabel, setSummaryLabel] = useState<string>("");
  const [summary, setSummary] = useState<RtResults | null>(null);
  const [summaryError, setSummaryError] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [tick, setTick] = useState(0);

  useEffect(() => {
    if (sessionId) return;
    const ctrl = new AbortController();
    setError(null);
    Promise.all([rt.settings(ctrl.signal), rt.sessions(ctrl.signal)])
      .then(([st, ss]) => {
        setSettings(st);
        setSessions(Array.isArray(ss) ? ss : []);
        setSummaryLabel((cur) => cur || (ss.some((x) => x.label === "real") ? "real" : "rehearsal"));
      })
      .catch((e: unknown) => {
        if ((e as Error)?.name === "AbortError") return;
        setError(e instanceof ApiError ? e.message : text("genericError"));
      });
    return () => ctrl.abort();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [sessionId, tick]);

  useEffect(() => {
    if (sessionId || !summaryLabel || !sessions) return;
    if (!sessions.some((x) => x.label === summaryLabel)) {
      setSummary(null);
      return;
    }
    const ctrl = new AbortController();
    setSummaryError(null);
    rt.summary(summaryLabel, ctrl.signal)
      .then(setSummary)
      .catch((e: unknown) => {
        if ((e as Error)?.name === "AbortError") return;
        setSummaryError(e instanceof ApiError ? e.message : text("genericError"));
      });
    return () => ctrl.abort();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [sessionId, summaryLabel, sessions]);

  const open = (id: string | null) => {
    const next = new URLSearchParams(params);
    if (id) next.set("session", id);
    else next.delete("session");
    setParams(next);
    window.scrollTo(0, 0);
  };

  const header = (
    <PageHeader
      title={screen("timing")}
      purpose={t("Measure how long a reviewer takes to decide with a bare list and with the AEGIS explanations, and whether the decisions agree.")}
    />
  );

  if (sessionId)
    return (
      <>
        {header}
        <SessionView key={sessionId} id={sessionId} onBack={() => {
          open(null);
          setTick((t) => t + 1);
        }} />
      </>
    );

  return (
    <>
      {header}
      {error && <ErrorBox message={error} onRetry={() => setTick((t) => t + 1)} />}
      {!error && (!settings || !sessions) && (
        <div className="panel">
          <Loading />
        </div>
      )}
      {!error && settings && sessions && (
        <>
          <Setup settings={settings} onCreated={(id) => open(id)} />

          <section className="panel flex flex-col gap-3 p-6" aria-labelledby="past-title">
            <h2 id="past-title" className="m-0 text-[22px] font-extrabold">
              {t("Past sessions")}
            </h2>
            {sessions.length === 0 ? (
              <p className="m-0 text-[15px] text-ink-muted">{t("No session yet. Set up a test above.")}</p>
            ) : (
              <div className="overflow-x-auto">
                <table className="stack-sm w-full min-w-[720px] border-collapse text-sm">
                  <caption className="sr-only">{t("Past timing sessions, oldest first")}</caption>
                  <thead>
                    <tr className="text-left text-xs text-ink-muted">
                      <th scope="col" className="border-b border-line p-2 font-semibold">{t("When")}</th>
                      <th scope="col" className="border-b border-line p-2 font-semibold">{t("Reviewer")}</th>
                      <th scope="col" className="border-b border-line p-2 font-semibold">{t("Kind")}</th>
                      <th scope="col" className="border-b border-line p-2 font-semibold">{t("Order")}</th>
                      <th scope="col" className="border-b border-line p-2 font-semibold">{t("Progress")}</th>
                      <th scope="col" className="border-b border-line p-2 font-semibold">
                        <span className="sr-only">{t("Open")}</span>
                      </th>
                    </tr>
                  </thead>
                  <tbody>
                    {[...sessions].reverse().map((x) => (
                      <tr key={x.session_id}>
                        <th scope="row" className="border-b border-chip p-2 text-left font-semibold">
                          {formatWhen(x.created_at)}
                          <span className="block font-mono text-[11px] font-normal text-ink-muted">{x.session_id}</span>
                        </th>
                        <td data-label={t("Reviewer")} className="border-b border-chip p-2">{x.reviewer_id}</td>
                        <td className="border-b border-chip p-2">
                          <LabelBadge value={x.label} />
                        </td>
                        <td data-label={t("Order")} className="border-b border-chip p-2">{label("timingOrder", x.format_order)}</td>
                        <td data-label={t("Progress")} className="border-b border-chip p-2">
                          A {x.decided_A ?? 0}/{x.n_alerts} · B {x.decided_B ?? 0}/{x.n_alerts}
                        </td>
                        <td className="border-b border-chip p-2 text-right max-sm:pt-2">
                          <button type="button" className="btn-secondary min-h-[44px] whitespace-nowrap px-3 py-2 text-sm" onClick={() => open(x.session_id)}>
                            {x.complete ? t("See results") : t("Continue")}
                          </button>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </section>

          {sessions.length > 0 && (
            <>
              <div className="flex flex-wrap items-end gap-4">
                <SelectField id="rt-summary" label={t("All sessions together")} value={summaryLabel} onChange={(e) => setSummaryLabel(e.target.value)} className="w-[260px]">
                  {entries("timingLabel").map((l) => (
                    <option key={l.code} value={l.code}>
                      {t("{label} sessions", { label: l.label })}
                    </option>
                  ))}
                </SelectField>
              </div>
              {summaryError && <ErrorBox message={summaryError} />}
              {!summary && !summaryError && !sessions.some((x) => x.label === summaryLabel) && (
                <p className="m-0 rounded-xl bg-chip px-4 py-3 text-[15px]">
                  {t("No {label} session yet.", { label: label("timingLabel", summaryLabel).toLowerCase() })}
                  {summaryLabel === "real" && t(" The real test with people still has to be done.")}
                </p>
              )}
              {summary && summary.label === summaryLabel && (
                <ResultsView res={summary} mdUrl={rt.summaryMdUrl(summaryLabel)} title={t("All {label} sessions", { label: label("timingLabel", summaryLabel).toLowerCase() })} />
              )}
            </>
          )}
        </>
      )}
    </>
  );
}
