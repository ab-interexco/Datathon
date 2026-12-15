import { useT } from "../lib/i18n";

const IMPORTANCE: Record<string, string> = {
  High: "bg-first-bg text-first",
  Medium: "bg-soon-bg text-soon",
  Low: "bg-info-bg text-info",
};

/** Check first / Check soon / For info (official High / Medium / Low in the tooltip). */
export function ImportanceChip({ severity }: { severity: string | null | undefined }) {
  const { t, label, official } = useT();
  return (
    <span
      className={`inline-block whitespace-nowrap rounded-full px-2.5 py-1 text-xs font-semibold ${IMPORTANCE[severity ?? ""] ?? IMPORTANCE.Low}`}
      title={t("Official importance: {importance}", { importance: official("importance", severity) })}
    >
      {label("importance", severity)}
    </span>
  );
}

const DECISION: Record<string, string> = {
  New: "bg-chip text-info",
  "Confirmed anomaly": "bg-first-bg text-decision-real",
  "Expected movement": "bg-done-bg text-decision-normal",
  "False positive": "bg-[#EAF0FD] text-decision-falsealarm",
  Deferred: "bg-soon-bg text-decision-later",
};

/** Review decision chip (simple label; official status in the tooltip). */
export function DecisionChip({ status, wrap = false }: { status: string | null | undefined; wrap?: boolean }) {
  const s = status || "New";
  const { t, label, official } = useT();
  return (
    <span
      className={`inline-block ${wrap ? "rounded-xl leading-tight" : "whitespace-nowrap rounded-full"} px-2.5 py-1 text-xs font-semibold ${DECISION[s] ?? DECISION.New}`}
      title={t("Official status: {status}", { status: official("status", s) })}
    >
      {wrap && s === "New" ? t("Not decided") : label("status", s)}
    </span>
  );
}

export function CountChip({ severity, count }: { severity: string; count: number | null | undefined }) {
  const { tn } = useT();
  return (
    <span className="inline-flex items-center gap-2">
      <ImportanceChip severity={severity} />
      <span className="text-[13px] text-info">
        {typeof count === "number" ? tn(count, "{n} alert", "{n} alerts") : `— ${tn(2, "alert", "alerts")}`}
      </span>
    </span>
  );
}
