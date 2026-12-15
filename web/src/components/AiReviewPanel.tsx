import { useEffect, useState } from "react";
import { assist, type AssistSummary } from "../lib/api";
import { useT } from "../lib/i18n";

/**
 * RV-03 (D-070): how often people kept an AI suggestion without changing it. Shown so that the team can
 * see if reviewers start to approve the AI without checking. Numbers come from the API only. Hidden when
 * the server has no AI summary (older server) and nothing has been asked.
 */
export function AiReviewPanel({ runId }: { runId: string }) {
  const { t, official, fmt } = useT();
  const [data, setData] = useState<AssistSummary | null>(null);
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    const ctrl = new AbortController();
    setData(null);
    setFailed(false);
    assist
      .summary(runId, ctrl.signal)
      .then(setData)
      .catch((e: unknown) => {
        if ((e as Error)?.name !== "AbortError") setFailed(true);
      });
    return () => ctrl.abort();
  }, [runId]);

  if (failed || !data) return null;
  const alert = String(data.status).toUpperCase() === "ALERT";
  const limit = data.threshold_pct;
  const decided = typeof data.decided_after_suggestion === "number" ? data.decided_after_suggestion : data.suggestions;

  return (
    <section className="panel flex flex-col gap-3 p-6" aria-labelledby="rv03-title" data-testid="rv03">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h2 id="rv03-title" className="m-0 text-[22px] font-extrabold">
          {t("AI suggestions in this check")}
        </h2>
        {decided > 0 && (
          <span className={`rounded-full px-3 py-1.5 text-[13px] font-semibold ${alert ? "bg-first-bg text-first" : "bg-done-bg text-done"}`}>
            {alert ? t("Above the limit") : t("Within the limit")}
            <span className="sr-only"> ({String(data.status)})</span>
          </span>
        )}
      </div>
      {data.suggestions === 0 ? (
        <p className="m-0 text-[15px] text-ink-muted">{t("Nobody has asked the AI for a suggestion in this check yet.")}</p>
      ) : (
        <>
          {decided > 0 ? (
            <p className="m-0 text-[17px]">
              {t("AI suggestions accepted without change: {a} of {n} ({pct}) – limit {limit}", {
                a: fmt.number(data.accepted_unchanged),
                n: fmt.number(decided),
                pct: fmt.pct(data.accepted_unchanged_pct),
                limit: fmt.pct(limit),
              })}
            </p>
          ) : (
            <p className="m-0 text-[15px]">{t("No decision has been saved after an AI suggestion yet.")}</p>
          )}
          <p className="m-0 text-sm text-ink-muted">{t("AI suggestions asked: {n}", { n: fmt.number(data.suggestions) })}</p>
          <p className="m-0 text-sm text-ink-muted">
            {t("Changed before saving: {e} · Ignored: {r}", { e: fmt.number(data.edited), r: fmt.number(data.rejected) })}
          </p>
        </>
      )}
      <p className="m-0 max-w-[760px] text-sm text-ink-body">
        {t("Why we watch this: if almost every AI suggestion is kept as it is, people may be approving it without checking. A person must always look at the alert and decide.")}
      </p>
      <span className="auditor">
        {t("Official: {term} · status {status}", { term: official("control", "RV-03"), status: String(data.status) })}
      </span>
    </section>
  );
}
