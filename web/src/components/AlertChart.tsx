/**
 * Charts of the alert detail panel (Recharts). Display only: every number comes from the API.
 * Grey line for the series, one red point for the alert, light grey band for the usual range.
 */
import {
  Bar,
  BarChart,
  Cell,
  ReferenceLine,
  CartesianGrid,
  ComposedChart,
  Line,
  ReferenceArea,
  ReferenceDot,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
  Area,
} from "recharts";
import type { ChartPoint } from "../lib/api";
import { type Levels, type NamedLine, type ParsedRange, type PeerChanges } from "./chartData";
import { useT } from "../lib/i18n";

const GREY_LINE = "#6B6B6B";
const PEER_LINE = "#C4C4C4";
const BAND = "#E6E6E6";
const RED = "#C8102E";

/** Numbers with up to 2 decimals in the current language. */
function useNumbers() {
  const { fmt: f } = useT();
  const nf = { format: (n: number) => f.number(n, 2) };
  const fmt = (v: unknown) => (typeof v === "number" && Number.isFinite(v) ? nf.format(v) : "—");
  return { nf, fmt };
}

/* ------------------------------------------------------------------ charts */
const shortQ = (p: string) => (/^\d{4}-Q\d$/.test(p) ? `${p.slice(2, 4)}-${p.slice(5)}` : p);

interface SeriesChartProps {
  points: ChartPoint[];
  alertPeriod: string;
  alertValue?: number | null;
  range?: ParsedRange | null;
  peers?: NamedLine[];
  levels?: Levels | null;
  /** Quarters with the same value repeated (highlighted). */
  repeated?: string[] | null;
  mainName: string;
  yLabel: string;
  ariaLabel: string;
  height?: number;
}

/** One series over time; the alert quarter in red; the usual range as a light grey band. */
export function SeriesChart({ points, alertPeriod, alertValue, range, peers = [], levels, repeated, mainName, yLabel, ariaLabel, height = 220 }: SeriesChartProps) {
  const { t } = useT();
  const { nf, fmt } = useNumbers();
  // merge all lines on the same quarters
  const periods = Array.from(new Set([...points.map((p) => p.period), ...peers.flatMap((l) => l.points.map((p) => p.period))])).sort();
  const data = periods.map((period) => {
    const row: Record<string, unknown> = { period, main: points.find((p) => p.period === period)?.value ?? null };
    peers.forEach((l, i) => {
      row[`peer${i}`] = l.points.find((p) => p.period === period)?.value ?? null;
    });
    const b = range?.perPoint?.[period];
    if (b) row.band = [b.low, b.high];
    return row;
  });
  const alertY = alertValue ?? points.find((p) => p.period === alertPeriod)?.value ?? null;
  const at = range?.at;

  return (
    <div role="img" aria-label={ariaLabel} className="w-full">
      <ResponsiveContainer width="100%" height={height}>
        <ComposedChart data={data} margin={{ top: 16, right: 16, bottom: 22, left: 8 }}>
          <CartesianGrid stroke="#F2F2F2" vertical={false} />
          <XAxis
            dataKey="period"
            tickFormatter={shortQ}
            tick={{ fontSize: 11, fill: "#5C5C5C" }}
            tickLine={false}
            axisLine={{ stroke: "#EBEBEB" }}
            minTickGap={18}
            label={{ value: t("Quarter"), position: "insideBottom", offset: -14, fontSize: 11, fill: "#5C5C5C" }}
          />
          <YAxis
            tick={{ fontSize: 11, fill: "#5C5C5C" }}
            tickLine={false}
            axisLine={false}
            width={58}
            tickFormatter={(v: number) => nf.format(v)}
            domain={["auto", "auto"]}
            label={{ value: yLabel, angle: -90, position: "insideLeft", offset: 4, fontSize: 11, fill: "#5C5C5C", style: { textAnchor: "middle" } }}
          />
          <Tooltip
            formatter={(v: unknown, name: string) => {
              if (Array.isArray(v)) return [t("{from} to {to}", { from: fmt(v[0]), to: fmt(v[1]) }), t("Usual range")];
              return [fmt(v), name];
            }}
            labelFormatter={(l: string) => t("Quarter {q}", { q: l })}
            contentStyle={{ borderRadius: 10, border: "1px solid #EBEBEB", fontSize: 12 }}
          />
          {range?.perPoint && <Area dataKey="band" name={t("Usual range")} stroke="none" fill={BAND} fillOpacity={1} isAnimationActive={false} connectNulls />}
          {repeated && repeated.length > 0 && (
            <ReferenceArea x1={repeated[0]} x2={repeated[repeated.length - 1]} fill="#FEF0E1" fillOpacity={0.9} ifOverflow="extendDomain" />
          )}
          {at && (
            <ReferenceArea
              x1={at.period}
              x2={at.period}
              y1={at.low}
              y2={at.high}
              ifOverflow="extendDomain"
              shape={(p: { x?: number; y?: number; width?: number; height?: number }) => {
                const cx = (p.x ?? 0) + (p.width ?? 0) / 2;
                const y = p.y ?? 0;
                const h = Math.max(2, p.height ?? 0);
                return (
                  <g>
                    <rect x={cx - 5} y={y} width={10} height={h} fill={BAND} rx={2} />
                    <line x1={cx - 9} x2={cx + 9} y1={y} y2={y} stroke="#8A8A8A" strokeWidth={1.5} />
                    <line x1={cx - 9} x2={cx + 9} y1={y + h} y2={y + h} stroke="#8A8A8A" strokeWidth={1.5} />
                  </g>
                );
              }}
            />
          )}
          {levels?.before && (
            <ReferenceLine
              segment={[{ x: levels.before.from, y: levels.before.mean }, { x: levels.before.to, y: levels.before.mean }]}
              stroke="#111111"
              strokeDasharray="5 4"
              ifOverflow="extendDomain"
            />
          )}
          {levels?.after && (
            <ReferenceLine
              segment={[{ x: levels.after.from, y: levels.after.mean }, { x: levels.after.to, y: levels.after.mean }]}
              stroke="#111111"
              strokeDasharray="5 4"
              ifOverflow="extendDomain"
            />
          )}
          {peers.map((l, i) => (
            <Line key={l.name} dataKey={`peer${i}`} name={l.name} stroke={PEER_LINE} strokeWidth={1.5} dot={false} isAnimationActive={false} connectNulls />
          ))}
          <Line dataKey="main" name={mainName} stroke={GREY_LINE} strokeWidth={2.5} dot={false} isAnimationActive={false} connectNulls />
          {alertY !== null && (
            <ReferenceDot
              x={alertPeriod}
              y={alertY}
              r={6}
              fill={RED}
              stroke="#FFFFFF"
              strokeWidth={2}
              ifOverflow="extendDomain"
              label={{ value: fmt(alertY), position: "top", fill: RED, fontSize: 12, fontWeight: 600 }}
            />
          )}
        </ComposedChart>
      </ResponsiveContainer>
      <div className="mt-1 flex flex-wrap gap-x-4 gap-y-1 text-xs text-ink-muted" aria-hidden="true">
        <span className="inline-flex items-center gap-1.5">
          <span className="inline-block h-[3px] w-4 rounded" style={{ background: GREY_LINE }} />
          {mainName}
        </span>
        {peers.length > 0 && (
          <span className="inline-flex items-center gap-1.5">
            <span className="inline-block h-[2px] w-4 rounded" style={{ background: PEER_LINE }} />
            {t("Other countries")}
          </span>
        )}
        <span className="inline-flex items-center gap-1.5">
          <span className="inline-block h-2.5 w-2.5 rounded-full" style={{ background: RED }} />
          {t("This alert ({period})", { period: alertPeriod })}
        </span>
        {levels && (
          <span className="inline-flex items-center gap-1.5">
            <span className="inline-block w-4 border-t-2 border-dashed border-ink" />
            {t("Average level before / after")}
          </span>
        )}
        {(at || range?.perPoint) && (
          <span className="inline-flex items-center gap-1.5">
            <span className="inline-block h-2.5 w-4 rounded-sm" style={{ background: BAND }} />
            {t("Usual range")}
          </span>
        )}
        {repeated && repeated.length > 0 && (
          <span className="inline-flex items-center gap-1.5">
            <span className="inline-block h-2.5 w-4 rounded-sm" style={{ background: "#FEF0E1" }} />
            {t("Same value repeated")}
          </span>
        )}
      </div>
    </div>
  );
}

/** Horizontal bars: this quarter's change per country; the alert's country in red. */
export function PeerChangeChart({ data }: { data: PeerChanges }) {
  const unit = data.unit ? ` ${data.unit}` : "";
  const own = data.rows.find((r) => r.self);
  const { t } = useT();
  const { nf, fmt } = useNumbers();
  return (
    <div
      role="img"
      aria-label={`${t("Change this quarter by country.")} ${own ? `${t("{name}: {value}.", { name: own.name, value: `${nf.format(own.change)}${unit}` })} ` : ""}${
        data.median !== null ? t("Middle of the other countries: {value}.", { value: `${nf.format(data.median)}${unit}` }) : ""
      }`}
    >
      <ResponsiveContainer width="100%" height={28 * data.rows.length + 40}>
        <BarChart data={data.rows} layout="vertical" margin={{ top: 4, right: 40, bottom: 18, left: 8 }}>
          <CartesianGrid stroke="#F2F2F2" horizontal={false} />
          <XAxis
            type="number"
            tick={{ fontSize: 11, fill: "#5C5C5C" }}
            tickLine={false}
            axisLine={{ stroke: "#EBEBEB" }}
            tickFormatter={(v: number) => nf.format(v)}
            label={{ value: t("Change this quarter{unit}", { unit }), position: "insideBottom", offset: -10, fontSize: 11, fill: "#5C5C5C" }}
          />
          <YAxis type="category" dataKey="name" width={110} tick={{ fontSize: 12, fill: "#111111" }} tickLine={false} axisLine={false} />
          <Tooltip
            formatter={(v: unknown) => [`${fmt(v)}${unit}`, t("Change")]}
            contentStyle={{ borderRadius: 10, border: "1px solid #EBEBEB", fontSize: 12 }}
          />
          {data.median !== null && <ReferenceLine x={data.median} stroke="#111111" strokeDasharray="4 3" />}
          <Bar dataKey="change" isAnimationActive={false} radius={[0, 4, 4, 0]} label={{ position: "right", fontSize: 11, fill: "#4A4A4A", formatter: (v: number) => nf.format(v) }}>
            {data.rows.map((r) => (
              <Cell key={r.code} fill={r.self ? RED : PEER_LINE} />
            ))}
          </Bar>
        </BarChart>
      </ResponsiveContainer>
      {data.median !== null && (
        <span className="text-xs text-ink-muted">{t("Dashed line: the middle value of the other countries ({value}).", { value: `${fmt(data.median)}${unit}` })}</span>
      )}
    </div>
  );
}
