import { QualityModelOpinion } from "./ModelOpinion";
import { LoadNote } from "./LoadNote";
import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { ApiError, getRun, type RunDetail, type RunSummary } from "../lib/api";
import { useT } from "../lib/i18n";
import { ErrorBox } from "./States";
import { StepProgress } from "./StepProgress";

export function useRunDetail(runId: string | undefined, refreshKey = 0) {
  const [detail, setDetail] = useState<RunDetail | null>(null);
  const [error, setError] = useState<string | null>(null);
  const { t } = useT();
  useEffect(() => {
    if (!runId) return;
    const ctrl = new AbortController();
    setError(null);
    getRun(runId, ctrl.signal)
      .then(setDetail)
      .catch((e: unknown) => {
        if ((e as Error)?.name === "AbortError") return;
        setError(e instanceof ApiError ? e.message : t("The details of this check could not be loaded."));
      });
    return () => ctrl.abort();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [runId, refreshKey]);
  return { detail: detail?.run_id === runId ? detail : null, error };
}

function StatusChip({ status }: { status: string | null | undefined }) {
  const ok = status === "COMPLETED";
  const running = status === "RUNNING";
  const cls = ok ? "bg-done-bg text-done" : running ? "bg-chip text-ink" : "bg-accent-soft text-accent";
  const { t, label, official } = useT();
  return (
    <span className={`chip ${cls}`} title={t("Official status: {status}", { status: official("runStatus", status) })}>
      {ok ? "✓ " : ""}
      {label("runStatus", status)}
    </span>
  );
}

/** "Your last check" card: counts and buttons for the selected check (FR-UI-01). */
export function LastCheck({ run, fresh = false }: { run: RunSummary; fresh?: boolean }) {
  const { detail, error } = useRunDetail(run.run_id);
  const { t, help, official, runDataLabel, apiMsg, text, fmt } = useT();
  const formatNumber = fmt.number;
  const counts = detail?.counts;
  const sev = counts?.alerts_by_severity ?? run.alerts_by_severity ?? {};
  const total = counts?.alerts_total ?? run.alerts_total;
  const evStatus = detail?.evidence?.status ?? run.evidence_status;
  const pct = detail?.evidence?.completion_pct ?? run.completion_pct;
  const complete = evStatus === "COMPLETE";
  const status = detail?.status ?? run.status;
  const finished = status === "COMPLETED";
  return (
    <section className="panel flex flex-col gap-5" aria-labelledby="last-check-title">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex flex-col gap-1">
          <h2 id="last-check-title" className="m-0 text-2xl font-extrabold">
            {finished ? (fresh ? t("Your check is ready") : t("Your last check is ready")) : t("Your last check")}
          </h2>
          <span className="text-sm text-ink-muted">
            <span title={help("dataset", run.dataset ?? "")}>{runDataLabel(run)}</span>
            {run.started_at ? ` · ${fmt.when(run.started_at)}` : ""}
            {run.run_by ? t(" · by {name}", { name: run.run_by }) : ""}
          </span>
        </div>
        <StatusChip status={status} />
      </div>

      <StepProgress stages={detail?.stages} open={counts?.alerts_open} pending={!detail} />

      {detail && finished && <LoadNote runId={run.run_id} dataset={detail.dataset ?? run.dataset} stages={detail.stages} />}

      <div className="grid grid-cols-1 gap-3.5 md:grid-cols-3">
        <div className="flex flex-col gap-1.5 rounded-choice bg-page p-[18px]">
          <span className="text-[13px] text-ink-muted">{t("Things to check")}</span>
          <span className="font-title text-title font-extrabold">{formatNumber(total)}</span>
          <span className="text-[13px]">
            <b className="text-first">{t("{n} check first", { n: formatNumber(sev.High ?? 0) })}</b> ·{" "}
            <b className="text-soon">{t("{n} check soon", { n: formatNumber(sev.Medium ?? 0) })}</b>
            {(sev.Low ?? 0) > 0 && (
              <>
                {" "}
                · <b className="text-info">{t("{n} for info", { n: formatNumber(sev.Low) })}</b>
              </>
            )}
          </span>
        </div>
        <div className="flex flex-col gap-1.5 rounded-choice bg-page p-[18px]">
          <span className="text-[13px] text-ink-muted">{t("Proof folder")}</span>
          <span className={`font-title text-title font-extrabold ${complete ? "text-done" : evStatus ? "text-accent" : ""}`}>
            {fmt.pct(pct)}
          </span>
          <span className="text-[13px] text-ink-muted">
            {complete ? t("Complete — nothing missing") : evStatus ? t("Incomplete — something required is missing") : t("Not saved yet")}
          </span>
        </div>
        <div className="flex flex-col gap-1.5 rounded-choice bg-page p-[18px]">
          <span className="text-[13px] text-ink-muted">{t("Numbers read")}</span>
          <span className="font-title text-title font-extrabold">{formatNumber(counts?.rows_loaded ?? run.rows_loaded)}</span>
          <span className="text-[13px] text-ink-muted">
            {typeof counts?.rows_excluded === "number" && counts.rows_excluded > 0
              ? t("{n} set aside by the quality check", { n: formatNumber(counts.rows_excluded) })
              : t("Values opened from the data file")}
          </span>
        </div>
      </div>

      {detail && finished && <QualityModelOpinion runId={run.run_id} />}

      {error && <ErrorBox message={error} />}
      {detail?.failure_message && (
        <p className="m-0 text-[15px] text-accent" role="alert">
          {apiMsg(detail.failure_message)}
        </p>
      )}

      <div className="flex flex-wrap gap-3">
        <Link to="/alerts" className="btn-primary">
          {t("Start deciding →")}
        </Link>
        <Link to="/proof" className="btn-secondary">
          {t("Open the proof folder")}
        </Link>
      </div>

      <p className="auditor m-0">
        {text("auditorPrefix")} {t("run")} <span className="mono">{run.run_id}</span>
        {status ? t(" · status {status}", { status }) : ""}
        {detail?.profile_version ? t(" · settings v{v}", { v: String(detail.profile_version) }) : ""}
        {run.evidence_version ? t(" · evidence pack v{v}", { v: run.evidence_version }) : ""}
        {evStatus ? ` · ${evStatus}` : ""}
        {run.dataset ? ` · ${official("dataset", run.dataset)}` : ""}
      </p>
    </section>
  );
}
