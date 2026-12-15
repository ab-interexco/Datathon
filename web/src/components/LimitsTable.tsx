import type { ThresholdRow } from "../lib/api";
import { label, official } from "../lib/words";

/** Shown on Trends and Settings: the limits in plain words, official names in small grey. */
export function valueText(v: unknown): string {
  if (typeof v === "boolean") return v ? "Yes" : "No";
  if (typeof v === "number") return String(v);
  if (v == null) return "—";
  return String(v);
}

export function LimitsTable({ rows, caption }: { rows: ThresholdRow[]; caption: string }) {
  return (
    <div className="overflow-x-auto">
      <table className="stack-sm w-full min-w-[560px] border-collapse text-sm">
        <caption className="sr-only">{caption}</caption>
        <thead>
          <tr className="text-left text-xs text-ink-muted">
            <th scope="col" className="w-[52%] border-b border-line p-3 font-semibold">Limit</th>
            <th scope="col" className="w-[14%] border-b border-line p-3 text-right font-semibold">Value</th>
            <th scope="col" className="w-[34%] border-b border-line p-3 font-semibold">Used by</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((t) => (
            <tr key={t.param}>
              <th scope="row" className="border-b border-chip p-3 text-left font-medium">
                {label("setting", t.param) === t.param ? t.setting : label("setting", t.param)}
                <span className="block font-mono text-[11px] font-normal text-ink-muted">
                  {t.setting} · {t.param}
                </span>
              </th>
              <td data-label="Value" className="border-b border-chip p-3 text-right font-semibold">{valueText(t.value)}</td>
              <td data-label="Used by" className="border-b border-chip p-3">
                {label("method", t.method)}
                <span className="block text-xs text-ink-muted">
                  {official("method", t.method)}
                  {t.control_id ? ` · control ${t.control_id}` : ""}
                </span>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

