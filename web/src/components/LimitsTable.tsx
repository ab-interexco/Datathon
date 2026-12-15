import type { ThresholdRow } from "../lib/api";
import { useT } from "../lib/i18n";
import type { Lang } from "../lib/formatLang";
import { makeFormat } from "../lib/formatLang";

/** Shown on Trends and Settings: the limits in plain words, official names in small grey. */
export function valueText(v: unknown, lang: Lang = "en"): string {
  if (typeof v === "boolean") return lang === "fr" ? (v ? "Oui" : "Non") : v ? "Yes" : "No";
  if (typeof v === "number") return lang === "fr" ? makeFormat("fr").number(v, 10) : String(v);
  if (v == null) return "—";
  return String(v);
}

export function LimitsTable({ rows, caption }: { rows: ThresholdRow[]; caption: string }) {
  const { t, label, official, lang } = useT();
  return (
    <div className="overflow-x-auto">
      <table className="stack-sm w-full min-w-[560px] border-collapse text-sm">
        <caption className="sr-only">{caption}</caption>
        <thead>
          <tr className="text-left text-xs text-ink-muted">
            <th scope="col" className="w-[52%] border-b border-line p-3 font-semibold">{t("Limit")}</th>
            <th scope="col" className="w-[14%] border-b border-line p-3 text-right font-semibold">{t("Value")}</th>
            <th scope="col" className="w-[34%] border-b border-line p-3 font-semibold">{t("Used by")}</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((r) => (
            <tr key={r.param}>
              <th scope="row" className="border-b border-chip p-3 text-left font-medium">
                {label("setting", r.param) === r.param ? r.setting : label("setting", r.param)}
                <span className="block font-mono text-[11px] font-normal text-ink-muted">
                  {r.setting} · {r.param}
                </span>
              </th>
              <td data-label={t("Value")} className="border-b border-chip p-3 text-right font-semibold">{valueText(r.value, lang)}</td>
              <td data-label={t("Used by")} className="border-b border-chip p-3">
                {label("method", r.method)}
                <span className="block text-xs text-ink-muted">
                  {official("method", r.method)}
                  {r.control_id ? t(" · control {id}", { id: r.control_id }) : ""}
                </span>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

