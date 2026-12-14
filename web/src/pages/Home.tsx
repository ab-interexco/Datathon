import { Link } from "react-router-dom";
import { PageHeader } from "../components/PageHeader";
import { ComingSoon, ErrorBox, Loading } from "../components/States";
import { useRuns } from "../lib/state";
import { label, official, help } from "../lib/words";
import { formatNumber, formatPct, formatWhen } from "../lib/format";
import { useEffect, useState } from "react";
import { ApiError, getRun, type RunDetail, type RunSummary, type Stage } from "../lib/api";

const MOVE_CARDS = [
  {
    title: "1 · AEGIS finds",
    text: "Opens the file, checks nothing is missing, and spots numbers that look unusual.",
    bg: "bg-chip",
    icon: (
      <svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="#111111" strokeWidth="2" aria-hidden="true">
        <circle cx="11" cy="11" r="7" />
        <path d="M20 20l-4-4" />
      </svg>
    ),
  },
  {
    title: "2 · You decide",
    text: "Read why each one was flagged, then choose: real problem, normal, false alarm or later.",
    bg: "bg-soon-bg",
    icon: (
      <svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="#B54708" strokeWidth="2" aria-hidden="true">
        <path d="M12 3v3M5 12H2M22 12h-3M7 7 5 5M17 7l2-2" />
        <circle cx="12" cy="14" r="5" />
      </svg>
    ),
  },
  {
    title: "3 · AEGIS proves",
    text: "Saves every step in a proof folder with fingerprints, so the check can be run again.",
    bg: "bg-done-bg",
    icon: (
      <svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="#067647" strokeWidth="2" aria-hidden="true">
        <path d="M4 7h6l2 2h8v10H4z" />
        <path d="M9 14l2 2 4-4" />
      </svg>
    ),
  },
];

const STAGES = ["load", "quality", "detect", "explain", "review", "evidence"] as const;

const STEP_STYLE: Record<string, { bar: string; text: string }> = {
  done: { bar: "bg-done", text: "text-ink-muted" },
  not_needed: { bar: "bg-done", text: "text-ink-muted" },
  waiting: { bar: "bg-progress-amber", text: "text-soon font-semibold" },
  failed: { bar: "bg-accent", text: "text-accent font-semibold" },
  running: { bar: "bg-[#BDBDBD]", text: "text-ink-muted" },
  not_run: { bar: "bg-line", text: "text-ink-muted" },
};

/** Step word as shown under the bar; "waiting" shows how many alerts are still open (from the API). */
function stepWord(st: Stage | undefined, open: number | null | undefined): string {
  if (!st) return label("stageStatus", "not_run");
  if (st.status === "waiting" && typeof open === "number") return `${formatNumber(open)} waiting`;
  return label("stageStatus", st.status);
}

function StatusChip({ status }: { status: string | null | undefined }) {
  const ok = status === "COMPLETED";
  const running = status === "RUNNING";
  const cls = ok ? "bg-done-bg text-done" : running ? "bg-chip text-ink" : "bg-accent-soft text-accent";
  return (
    <span className={`chip ${cls}`} title={`Official status: ${official("runStatus", status)}`}>
      {ok ? "✓ " : ""}
      {label("runStatus", status)}
    </span>
  );
}

function useRunDetail(runId: string | undefined) {
  const [detail, setDetail] = useState<RunDetail | null>(null);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    if (!runId) return;
    const ctrl = new AbortController();
    setError(null);
    getRun(runId, ctrl.signal)
      .then(setDetail)
      .catch((e: unknown) => {
        if ((e as Error)?.name === "AbortError") return;
        setError(e instanceof ApiError ? e.message : "The details of this check could not be loaded.");
      });
    return () => ctrl.abort();
  }, [runId]);
  return { detail: detail?.run_id === runId ? detail : null, error };
}

function LastCheck({ run }: { run: RunSummary }) {
  const { detail, error } = useRunDetail(run.run_id);
  const stages = detail?.stages ?? [];
  const open = detail?.counts?.alerts_open;
  const rowsLoaded = detail?.counts?.rows_loaded ?? run.rows_loaded;
  const sev = run.alerts_by_severity ?? {};
  const complete = run.evidence_status === "COMPLETE";
  return (
    <section className="panel flex flex-col gap-5" aria-labelledby="last-check-title">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex flex-col gap-1">
          <h2 id="last-check-title" className="m-0 text-2xl font-extrabold">
            {run.status === "COMPLETED" ? "Your last check is ready" : "Your last check"}
          </h2>
          <span className="text-sm text-ink-muted">
            <span title={help("dataset", run.dataset ?? "")}>{label("dataset", run.dataset ?? "")}</span>
            {run.started_at ? ` · ${formatWhen(run.started_at)}` : ""}
            {run.run_by ? ` · by ${run.run_by}` : ""}
          </span>
        </div>
        <StatusChip status={run.status} />
      </div>

      <ol className="m-0 grid list-none grid-cols-2 gap-2 p-0 sm:grid-cols-3 lg:grid-cols-6" aria-label="The 6 steps of the check">
        {STAGES.map((key) => {
          const st = stages.find((x) => x.key === key);
          const style = STEP_STYLE[st?.status ?? "not_run"] ?? STEP_STYLE.not_run!;
          return (
            <li key={key} className="flex flex-col gap-2 text-[13px]">
              <span className={`h-1.5 rounded-sm ${detail ? style.bar : "bg-line"}`} aria-hidden="true" />
              <b>{label("stage", key)}</b>
              <span className={detail ? style.text : "text-ink-muted"}>{detail ? stepWord(st, open) : "…"}</span>
            </li>
          );
        })}
      </ol>

      <div className="grid grid-cols-1 gap-3.5 md:grid-cols-3">
        <div className="flex flex-col gap-1.5 rounded-choice bg-page p-[18px]">
          <span className="text-[13px] text-ink-muted">Things to check</span>
          <span className="font-title text-title font-extrabold">{formatNumber(run.alerts_total)}</span>
          <span className="text-[13px]">
            <b className="text-first">{formatNumber(sev.High ?? 0)} check first</b> ·{" "}
            <b className="text-soon">{formatNumber(sev.Medium ?? 0)} check soon</b>
            {(sev.Low ?? 0) > 0 && <> · <b className="text-info">{formatNumber(sev.Low)} for info</b></>}
          </span>
        </div>
        <div className="flex flex-col gap-1.5 rounded-choice bg-page p-[18px]">
          <span className="text-[13px] text-ink-muted">Proof folder</span>
          <span className={`font-title text-title font-extrabold ${complete ? "text-done" : run.evidence_status ? "text-accent" : ""}`}>
            {formatPct(run.completion_pct)}
          </span>
          <span className="text-[13px] text-ink-muted">
            {complete
              ? "Complete — nothing missing"
              : run.evidence_status
                ? "Incomplete — something required is missing"
                : "Not saved yet"}
          </span>
        </div>
        <div className="flex flex-col gap-1.5 rounded-choice bg-page p-[18px]">
          <span className="text-[13px] text-ink-muted">Numbers read</span>
          <span className="font-title text-title font-extrabold">{formatNumber(rowsLoaded)}</span>
          <span className="text-[13px] text-ink-muted">Values opened from the data file</span>
        </div>
      </div>

      {error && <ErrorBox message={error} />}
      {detail?.failure_message && (
        <p className="m-0 text-[15px] text-accent" role="alert">
          {detail.failure_message}
        </p>
      )}

      <div className="flex flex-wrap gap-3">
        <Link to="/alerts" className="btn-primary">
          Start deciding →
        </Link>
        <Link to="/proof" className="btn-secondary">
          Open the proof folder
        </Link>
      </div>

      <p className="auditor m-0">
        Technical detail for auditors: run <span className="mono">{run.run_id}</span>
        {run.status ? ` · status ${run.status}` : ""}
        {run.evidence_version ? ` · evidence pack v${run.evidence_version}` : ""}
        {run.evidence_status ? ` · ${run.evidence_status}` : ""}
        {run.dataset ? ` · ${official("dataset", run.dataset)}` : ""}
      </p>
    </section>
  );
}

export default function Home() {
  const { selected, loading, error, reload } = useRuns();
  return (
    <>
      <PageHeader
        step={1}
        title="Check a dataset in 3 simple moves"
        purpose="AEGIS finds unusual numbers in bank data, explains each one in plain words, lets you decide what it means, and keeps a proof folder anyone can check later."
      />

      <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
        {MOVE_CARDS.map((c) => (
          <div key={c.title} className="card flex flex-col gap-2.5 p-5">
            <span className={`flex h-10 w-10 items-center justify-center rounded-xl ${c.bg}`}>{c.icon}</span>
            <span className="font-title text-[19px] font-extrabold">{c.title}</span>
            <span className="text-sm leading-normal text-ink-muted">{c.text}</span>
          </div>
        ))}
      </div>

      <ComingSoon title="Start a new check">
        Choosing <b className="text-ink">Original data</b> or <b className="text-ink">Practice data</b> and following the
        6 steps live arrives in the next batch.
      </ComingSoon>

      {loading && (
        <div className="panel">
          <Loading text="Looking for your last check…" />
        </div>
      )}
      {!loading && error && <ErrorBox message={error} onRetry={reload} />}
      {!loading && !error && !selected && (
        <section className="panel flex flex-col gap-2">
          <h2 className="m-0 text-2xl font-extrabold">No check yet</h2>
          <p className="m-0 text-[15px] text-ink-muted">Start one above: it takes less than a minute.</p>
        </section>
      )}
      {!loading && !error && selected && <LastCheck run={selected} />}
    </>
  );
}
