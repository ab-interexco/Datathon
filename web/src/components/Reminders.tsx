import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { getReviews, type AlertRow, type Reminder } from "../lib/api";
import { useT } from "../lib/i18n";

/**
 * "Decide later" reminders (RV-02): alerts put aside with a date that has passed. The list, the
 * days late and the escalation flag all come from GET /api/runs/{id}/reviews; nothing is computed here.
 */
export function Reminders({ runId, rows, refreshKey = 0 }: { runId: string; rows?: AlertRow[] | null; refreshKey?: number }) {
  const [items, setItems] = useState<Reminder[]>([]);
  const { t, tn, label, official, fmt } = useT();
  useEffect(() => {
    const ctrl = new AbortController();
    getReviews(runId, ctrl.signal)
      .then((r) => setItems(r.run_id === runId && Array.isArray(r.reminders) ? r.reminders : []))
      .catch(() => setItems([])); // a reminder banner must never break the page
    return () => ctrl.abort();
  }, [runId, refreshKey]);

  if (!items.length) return null;
  const byId = new Map((rows ?? []).map((r) => [r.alert_id, r]));
  const n = items.length;
  return (
    <section
      className="flex flex-col gap-2 rounded-card border border-[#F5C9A3] border-l-4 border-l-soon bg-soon-bg px-5 py-4"
      aria-labelledby="reminders-title"
    >
      <h2 id="reminders-title" className="m-0 text-[17px] font-extrabold text-ink">
        {tn(n, '{n} alert put aside with "{status}" is past its date', '{n} alerts put aside with "{status}" are past their date', { status: label("status", "Deferred") })}
      </h2>
      <ul className="m-0 flex list-none flex-col gap-1.5 p-0">
        {items.map((m) => {
          const r = byId.get(m.alert_id);
          const name = r ? `${label("country", r.country)} · ${label("series", r.series)} · ${r.period}` : m.alert_id;
          return (
            <li key={m.alert_id} className="flex flex-wrap items-center gap-x-2 gap-y-1 text-[15px]">
              <Link to={`/decide/${encodeURIComponent(m.alert_id)}`} className="font-semibold">
                {name}
              </Link>
              <span>
                {t("· was due {date}", { date: m.target_review_date ? fmt.date(m.target_review_date) : "—" })}
                {typeof m.days_overdue === "number" ? tn(m.days_overdue, " ({n} day late)", " ({n} days late)") : ""}
                {m.follow_up_owner ? t(" · follow-up: {owner}", { owner: m.follow_up_owner }) : ""}
              </span>
              {m.escalate && (
                <span className="rounded-full bg-card px-2.5 py-0.5 text-xs font-semibold text-first">{t("Tell the control owner")}</span>
              )}
            </li>
          );
        })}
      </ul>
      <span className="text-xs text-ink-body">
        {t("Open each one and make a decision. Official: {status} follow-up, control RV-02.", { status: official("status", "Deferred") })}
      </span>
    </section>
  );
}
