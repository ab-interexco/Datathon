import { useT } from "../lib/i18n";

/**
 * M5 (Isolation forest, reason UNUSUAL_COMBINATION): the 4 movements the model looked at for this
 * country and quarter, each next to its usual range. Display only: every number comes from the
 * alert's reference_values (API); nothing is recomputed here.
 */

const FEATURE_ORDER = ["change_credit", "change_ratio", "change_gap", "peer_dev"] as const;

interface Feature {
  key: string;
  series: string;
  kind: string;
  value: number | null;
  low: number | null;
  high: number | null;
  outside: boolean | null;
  unit: string;
  z: number | null;
}

const num = (v: unknown): number | null => (typeof v === "number" && Number.isFinite(v) ? v : null);

/** Reads reference_values.features; returns [] when the alert has none (then nothing is shown). */
export function parseFeatures(rv: unknown): Feature[] {
  if (!rv || typeof rv !== "object") return [];
  const feats = (rv as Record<string, unknown>).features;
  if (!feats || typeof feats !== "object") return [];
  const all = feats as Record<string, unknown>;
  const keys = [...FEATURE_ORDER.filter((k) => k in all), ...Object.keys(all).filter((k) => !(FEATURE_ORDER as readonly string[]).includes(k))];
  return keys
    .map((key) => {
      const f = all[key];
      if (!f || typeof f !== "object") return null;
      const o = f as Record<string, unknown>;
      return {
        key,
        series: typeof o.series === "string" ? o.series : "",
        kind: typeof o.kind === "string" ? o.kind : key === "peer_dev" ? "peer_deviation" : "change",
        value: num(o.value),
        low: num(o.usual_low),
        high: num(o.usual_high),
        outside: typeof o.outside_usual_range === "boolean" ? o.outside_usual_range : null,
        unit: typeof o.unit_label === "string" ? o.unit_label : "",
        z: num(o.z),
      };
    })
    .filter((f): f is Feature => f !== null);
}

export function MovementsTable({ referenceValues }: { referenceValues: unknown }) {
  const { t, tn, label, official, fmt, lang } = useT();
  const features = parseFeatures(referenceValues);
  if (!features.length) return null;
  const rv = referenceValues as Record<string, unknown>;
  const standout = typeof rv.standout_feature === "string" ? rv.standout_feature : null;
  const nOutside = num(rv.n_outside_usual_range) ?? features.filter((f) => f.outside).length;
  const spreads = num(rv.usual_range_spreads);
  const peerMedian = num(rv.peer_median);
  const peerUnit = features.find((f) => f.key === "peer_dev")?.unit ?? "%";

  // two decimals, as in the engine summary (display only)
  const two = new Intl.NumberFormat(lang === "fr" ? "fr-FR" : "en-GB", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
  const signed = (v: number | null): string => (v === null ? "—" : `${v > 0 ? "+" : v < 0 ? "−" : ""}${two.format(Math.abs(v))}`);
  const unitText = (unit: string): string => (unit === "%" ? t("in %") : unit === "pp" ? t("in points") : unit);
  const withUnit = (v: number | null, unit: string): string => {
    if (v === null) return "—";
    if (unit === "%") return `${signed(v)}${fmt.pct(1).replace(/^1/, "")}`;
    if (unit === "pp") return t("{n} points", { n: signed(v) });
    return `${signed(v)}${unit ? ` ${unit}` : ""}`;
  };
  const name = (f: Feature): string => {
    const s = f.series ? label("series", f.series) : f.key;
    return f.kind === "peer_deviation" ? t("{series}: difference from other countries", { series: s }) : t("{series}: change", { series: s });
  };

  return (
    <div className="flex flex-col gap-1.5">
      <span className="text-[13px] font-semibold" id="m5-moves-title">
        {t("What moved this quarter")}
      </span>
      <table className="stack-sm w-full border-collapse text-[13px]" aria-labelledby="m5-moves-title">
        <thead>
          <tr className="text-left text-xs text-ink-muted">
            <th scope="col" className="border-b border-line px-1.5 py-1.5 font-semibold">{t("Movement")}</th>
            <th scope="col" className="border-b border-line px-1.5 py-1.5 text-right font-semibold">{t("This quarter")}</th>
            <th scope="col" className="border-b border-line px-1.5 py-1.5 text-right font-semibold">{t("Usual range")}</th>
            <th scope="col" className="border-b border-line px-1.5 py-1.5 font-semibold">{t("Outside?")}</th>
          </tr>
        </thead>
        <tbody>
          {features.map((f) => {
            const top = f.key === standout;
            return (
              <tr key={f.key} className={top ? "bg-first-bg" : ""}>
                <th scope="row" className="border-b border-chip px-1.5 py-2 text-left font-medium">
                  {name(f)}
                  {f.unit && <span className="block text-xs font-normal text-ink-muted">{unitText(f.unit)}</span>}
                  {top && <span className="block text-xs font-semibold text-accent">{t("Stands out most")}</span>}
                </th>
                <td data-label={t("This quarter")} className={`border-b border-chip px-1.5 py-2 text-right tabular-nums ${top ? "font-semibold" : ""}`}>
                  {signed(f.value)}
                </td>
                <td data-label={t("Usual range")} className="border-b border-chip px-1.5 py-2 text-right tabular-nums sm:whitespace-nowrap">
                  {f.low === null || f.high === null
                    ? "—"
                    : t("{from} to {to}", { from: signed(f.low), to: signed(f.high) })}
                </td>
                <td data-label={t("Outside the usual range")} className="border-b border-chip px-1.5 py-2">
                  {f.outside === null ? "—" : f.outside ? <b className="text-accent">{t("Yes")}</b> : <span className="text-ink-muted">{t("No")}</span>}
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
      <span className="text-xs text-ink-muted">
        {tn(nOutside, "{n} of {total} movements is outside its usual range.", "{n} of {total} movements are outside their usual range.", {
          total: features.length,
        })}{" "}
        {spreads !== null && t("Usual range: the middle value of this country's quarters, plus or minus {k} typical spreads.", { k: fmt.number(spreads, 1) })}
        {peerMedian !== null && <> {t("Middle change of the other countries: {v}.", { v: withUnit(peerMedian, peerUnit) })}</>}
      </span>
      <span className="auditor">
        {t("Official: {method} · {trees} trees · seed {seed}", {
          method: official("method", "M5"),
          trees: num(rv.n_estimators) ?? "—",
          seed: num(rv.random_seed) ?? "—",
        })}
      </span>
    </div>
  );
}
