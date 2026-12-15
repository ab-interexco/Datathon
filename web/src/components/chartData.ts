/**
 * Parsing helpers for the alert charts (no chart library here, so pages can use them without
 * loading Recharts; the charts themselves are loaded on demand).
 */
import type { ChartPoint } from "../lib/api";
import { label as enLabel } from "../lib/words";

/** Label function (the language hook passes its own; English by default). */
type Lab = (kind: "country" | "series", code: string) => string;

/* ---------------------------------------------------------- parsing helpers */
export interface Band {
  low: number;
  high: number;
}
export interface ParsedRange {
  /** One interval at the alert quarter. */
  at?: Band & { period: string };
  /** One interval per quarter. */
  perPoint?: Record<string, Band>;
}

export function num(v: unknown): number | null {
  return typeof v === "number" && Number.isFinite(v) ? v : null;
}

function asBand(v: unknown): Band | null {
  if (Array.isArray(v) && v.length === 2 && num(v[0]) !== null && num(v[1]) !== null)
    return { low: Math.min(v[0] as number, v[1] as number), high: Math.max(v[0] as number, v[1] as number) };
  if (v && typeof v === "object") {
    const o = v as Record<string, unknown>;
    const lo = num(o.low ?? o.lower ?? o.min ?? o.expected_low);
    const hi = num(o.high ?? o.upper ?? o.max ?? o.expected_high);
    if (lo !== null && hi !== null) return { low: Math.min(lo, hi), high: Math.max(lo, hi) };
  }
  return null;
}

export function parseRange(raw: unknown, alertPeriod: string): ParsedRange | null {
  if (raw == null) return null;
  if (Array.isArray(raw) && raw.length && typeof raw[0] === "object" && raw[0] !== null && !Array.isArray(raw[0])) {
    const perPoint: Record<string, Band> = {};
    for (const r of raw as Array<Record<string, unknown>>) {
      const b = asBand(r);
      if (b && typeof r.period === "string") perPoint[r.period] = b;
    }
    const keys = Object.keys(perPoint);
    if (keys.length === 1) return { at: { ...perPoint[keys[0]!]!, period: keys[0]! } };
    return keys.length ? { perPoint } : null;
  }
  const b = asBand(raw);
  if (!b) return null;
  const period = raw && typeof raw === "object" && !Array.isArray(raw) && typeof (raw as Record<string, unknown>).period === "string"
    ? String((raw as Record<string, unknown>).period)
    : alertPeriod;
  return { at: { ...b, period } };
}

export function parsePoints(raw: unknown): ChartPoint[] {
  if (!Array.isArray(raw)) return [];
  return (raw as Array<Record<string, unknown>>)
    .filter((p) => p && typeof p.period === "string")
    .map((p) => ({ period: String(p.period), value: num(p.value) }));
}

export interface NamedLine {
  name: string;
  points: ChartPoint[];
  series?: string;
  unit?: string | null;
}

/** peers: {DE: points} | [{country, points}] | [{country, period, value}] */
export function parsePeers(raw: unknown, label: Lab = enLabel): NamedLine[] {
  if (!raw) return [];
  if (Array.isArray(raw)) {
    const first = raw[0] as Record<string, unknown> | undefined;
    if (first && Array.isArray(first.points)) {
      return (raw as Array<Record<string, unknown>>).map((r) => ({
        name: label("country", String(r.country ?? r.name ?? "")),
        points: parsePoints(r.points),
      }));
    }
    if (first && typeof first.country === "string" && "period" in first) {
      const by: Record<string, ChartPoint[]> = {};
      for (const r of raw as Array<Record<string, unknown>>) {
        const c = String(r.country);
        (by[c] ??= []).push({ period: String(r.period), value: num(r.value) });
      }
      return Object.entries(by).map(([c, pts]) => ({ name: label("country", c), points: pts }));
    }
    return [];
  }
  if (typeof raw === "object") {
    return Object.entries(raw as Record<string, unknown>).map(([c, pts]) => ({
      name: label("country", c),
      points: parsePoints(Array.isArray(pts) ? pts : (pts as Record<string, unknown>)?.points),
    }));
  }
  return [];
}

/** other_series: {series, points, unit?} | points[] */
export function parseOther(raw: unknown, label: Lab = enLabel): NamedLine | null {
  if (!raw) return null;
  if (Array.isArray(raw)) {
    const pts = parsePoints(raw);
    return pts.length ? { name: "Other series", points: pts } : null;
  }
  const o = raw as Record<string, unknown>;
  const pts = parsePoints(o.points);
  if (!pts.length) return null;
  const series = typeof o.series === "string" ? o.series : undefined;
  return { name: series ? label("series", series) : "Other series", points: pts, series, unit: (o.unit as string) ?? null };
}

/* ------------------------------------------------- level shift (M3) helpers */
export interface Levels {
  before?: { from: string; to: string; mean: number };
  after?: { from: string; to: string; mean: number };
}
function seg(v: unknown): { from: string; to: string; mean: number } | undefined {
  if (!v || typeof v !== "object") return undefined;
  const o = v as Record<string, unknown>;
  const per = Array.isArray(o.periods) ? (o.periods as unknown[]).map(String).sort() : [];
  const mean = num(o.mean);
  if (!per.length || mean === null) return undefined;
  return { from: per[0]!, to: per[per.length - 1]!, mean };
}
export function parseLevels(raw: unknown): Levels | null {
  if (!raw || typeof raw !== "object") return null;
  const o = raw as Record<string, unknown>;
  const out: Levels = { before: seg(o.before), after: seg(o.after) };
  return out.before || out.after ? out : null;
}

/* --------------------------------------------- peer change bars (M4) helpers */
export interface PeerChanges {
  rows: Array<{ code: string; name: string; change: number; self: boolean }>;
  median: number | null;
  unit: string;
}
export function parsePeerChanges(raw: unknown, ownCountry: string, label: Lab = enLabel): PeerChanges | null {
  if (!raw || typeof raw !== "object") return null;
  const o = raw as Record<string, unknown>;
  const vals = o.values && typeof o.values === "object" ? (o.values as Record<string, unknown>) : {};
  const rows = Object.entries(vals)
    .map(([c, v]) => ({ code: c, name: label("country", c), change: num(v), self: false }))
    .filter((r): r is { code: string; name: string; change: number; self: boolean } => r.change !== null);
  const own = num(o.own_change);
  if (own !== null) rows.push({ code: ownCountry, name: label("country", ownCountry), change: own, self: true });
  if (rows.length < 2) return null;
  rows.sort((x, y) => y.change - x.change);
  return { rows, median: num(o.median), unit: typeof o.unit_label === "string" ? o.unit_label : "" };
}

