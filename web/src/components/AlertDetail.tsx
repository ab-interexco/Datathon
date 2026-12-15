import { lazy, Suspense, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { ApiError, getAlert, type AlertDetailAnswer, type AlertRow } from "../lib/api";
import { label, official, SERIES_UNIT } from "../lib/words";
import { DecisionChip, ImportanceChip } from "./Chips";
import { ErrorBox, Loading } from "./States";
import { parseLevels, parseOther, parsePeerChanges, parsePeers, parsePoints, parseRange } from "./chartData";
// Recharts lives in its own file, loaded only when a chart is shown (keeps the first download small).
const SeriesChart = lazy(() => import("./AlertChart").then((m) => ({ default: m.SeriesChart })));
const PeerChangeChart = lazy(() => import("./AlertChart").then((m) => ({ default: m.PeerChangeChart })));

function ChartLoading({ height = 220 }: { height?: number }) {
  return (
    <div style={{ height }} className="flex items-center justify-center rounded-xl bg-page text-[13px] text-ink-muted" role="status">
      Drawing the chart…
    </div>
  );
}

const nf = new Intl.NumberFormat("en-GB", { maximumFractionDigits: 1 });

export function alertPath(alertId: string, search = ""): string {
  return `/alerts/${encodeURIComponent(alertId)}${search}`;
}
export function decidePath(alertId: string): string {
  return `/decide/${encodeURIComponent(alertId)}`;
}

/** "How far from normal": score against the limit (display only). */
function DistanceBar({ alert }: { alert: AlertRow }) {
  const score = typeof alert.score === "number" ? alert.score : null;
  const limit = typeof alert.threshold === "number" ? alert.threshold : null;
  if (score === null || limit === null || limit <= 0) {
    return (
      <div className="flex flex-col gap-1.5">
        <span className="text-[13px] font-semibold">How far from normal</span>
        <span className="text-[13px] text-ink-muted">
          Found by a fixed rule ({label("method", alert.method)}), so there is no score: the rule is either met or not.
        </span>
      </div>
    );
  }
  const size = Math.abs(score);
  const max = Math.max(size, limit) * 1.05;
  const times = size / limit;
  return (
    <div className="flex flex-col gap-1.5">
      <span className="text-[13px] font-semibold">How far from normal</span>
      <span
        className="relative block h-2.5 rounded-[5px] bg-chip"
        role="meter"
        aria-valuemin={0}
        aria-valuemax={Number(max.toFixed(2))}
        aria-valuenow={Number(size.toFixed(2))}
        aria-label={`Score ${nf.format(score)}, limit ${nf.format(limit)}`}
      >
        <span className="absolute left-0 top-0 h-2.5 rounded-[5px] bg-accent" style={{ width: `${(size / max) * 100}%` }} />
        <span className="absolute -top-1 h-[18px] w-0.5 bg-ink" style={{ left: `${(limit / max) * 100}%` }} />
      </span>
      <span className="text-xs text-ink-muted">
        Score {nf.format(score)} · the limit is {nf.format(limit)} (black line) ·{" "}
        {times >= 1.05 ? `about ${nf.format(times)} times the limit` : "just at the limit"}
      </span>
      <span className="auditor">Official measure: {official("method", alert.method)}</span>
    </div>
  );
}

interface Props {
  runId: string;
  alertId: string;
  search: string;
}

export function AlertDetail({ runId, alertId, search }: Props) {
  const [data, setData] = useState<AlertDetailAnswer | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [tick, setTick] = useState(0);

  useEffect(() => {
    const ctrl = new AbortController();
    setError(null);
    getAlert(runId, alertId, ctrl.signal)
      .then(setData)
      .catch((e) => {
        if ((e as Error)?.name === "AbortError") return;
        setError(
          e instanceof ApiError && e.status === 404
            ? "This alert is not part of the check you are looking at. Pick one in the list."
            : e instanceof ApiError
              ? e.message
              : "This alert could not be loaded.",
        );
      });
    return () => ctrl.abort();
  }, [runId, alertId, tick]);

  const current = data && data.alert?.alert_id === alertId ? data : null;
  if (error)
    return (
      <aside className="panel flex flex-col gap-4" aria-label="Selected alert">
        <ErrorBox message={error} onRetry={() => setTick((t) => t + 1)} />
      </aside>
    );
  if (!current)
    return (
      <aside className="panel" aria-label="Selected alert" aria-busy="true">
        <Loading text="Loading this alert…" />
      </aside>
    );

  const a = current.alert;
  const chart = current.chart ?? {};
  const points = parsePoints(chart.points);
  const range = parseRange(chart.usual_range ?? null, a.period);
  // Peer levels are only drawn when they share a unit with no currency (ratio, gap); credit is in
  // each country's own currency, so its comparison is shown as this quarter's change instead.
  const peers = a.reason_code === "PEER_DIVERGENCE" && a.series !== "CREDIT" ? parsePeers(chart.peers) : [];
  const other = a.reason_code === "CROSS_SERIES_INCONSISTENCY" ? parseOther(chart.other_series) : null;
  const unit = (typeof chart.unit === "string" && chart.unit) || SERIES_UNIT[a.series] || "";
  const where = `${label("country", a.country)} · ${label("series", a.series)}`;

  // the ways this number was found: this alert + the other alerts of its group (links)
  const item = (current.item as AlertRow | undefined) ?? a;
  const others: AlertRow[] = Array.isArray(current.group?.other_alerts) ? (current.group!.other_alerts as AlertRow[]) : [];
  const methods: string[] = Array.isArray(a.methods) && a.methods.length ? (a.methods as string[]) : item.methods ?? [a.method];
  const chips = methods.map((m) => {
    if (m === a.method) return { key: m, id: a.alert_id, text: label("reason", a.reason_code), self: true };
    const sib = others.find((o) => o.method === m);
    return sib
      ? { key: m, id: sib.alert_id, text: label("reason", sib.reason_code), self: false }
      : { key: m, id: null as string | null, text: label("method", m), self: false };
  });
  const ways = chips.length || 1;
  const status = (current.review?.current_status as string) || item.review_status || "New";
  const value = typeof item.value === "number" ? item.value : typeof a.observed_value === "number" ? (a.observed_value as number) : null;
  const levels = parseLevels(chart.levels);
  const repeated = Array.isArray(chart.repeated_periods) ? (chart.repeated_periods as unknown[]).map(String).sort() : null;
  const rangeSource = typeof chart.usual_range_source === "string" ? chart.usual_range_source : range ? (range.at ? "stored_point" : "rebuilt_series") : null;
  const rangeNote = [
    !range
      ? "No usual range for this kind of check."
      : rangeSource === "stored_point" || range.at
        ? "Grey mark: the usual range for this quarter only."
        : "Grey band: the usual range, quarter by quarter.",
    levels ? "Dashed lines: the average level before and after the jump." : "",
    repeated?.length ? "Shaded quarters: the same value repeated." : "",
  ]
    .filter(Boolean)
    .join(" ");
  const peerChanges = a.reason_code === "PEER_DIVERGENCE" ? parsePeerChanges(chart.peer_changes, a.country) : null;

  return (
    <aside className="panel flex min-w-0 flex-col gap-4 p-6" aria-label="Selected alert" aria-live="polite">
      <div className="flex flex-wrap items-center gap-2">
        <ImportanceChip severity={a.severity} />
        <span className="text-xs text-ink-muted">
          #{a.rank ?? "—"} · found {ways} {ways === 1 ? "way" : "ways"}
        </span>
        <span className="ml-auto">
          <DecisionChip status={status} />
        </span>
      </div>
      <h2 className="m-0 text-[22px] font-extrabold">
        {where} · {a.period}
      </h2>
      <p className="m-0 rounded-xl bg-page p-3.5 text-[15px] leading-[1.55]">{a.summary}</p>

      <DistanceBar alert={a} />

      {current.chart === null || current.chart === undefined ? (
        <div className="flex flex-col items-start gap-2 rounded-xl border border-line p-3.5">
          <span className="text-[13px] font-semibold">This alert is about the proof folder</span>
          <span className="text-[13px] text-ink-muted">It is not about one number, so there is no chart. See what is missing in the proof folder.</span>
          <Link to="/proof" className="btn-secondary min-h-[44px] px-4 py-2 text-sm">
            Open the proof folder
          </Link>
        </div>
      ) : (
        <div className="flex flex-col gap-1.5">
          <span className="text-[13px] font-semibold">
            {peers.length ? "The number over time, next to other countries" : "The number over time"}
          </span>
          {points.length ? (
            <Suspense fallback={<ChartLoading />}>
            <SeriesChart
              points={points}
              alertPeriod={a.period}
              alertValue={value}
              range={range}
              levels={levels}
              repeated={repeated}
              peers={peers}
              mainName={where}
              yLabel={label("unit", unit)}
              ariaLabel={`${where} over time; the alert quarter ${a.period} is shown in red${range ? " with the usual range in grey" : ""}.`}
            />
            </Suspense>
          ) : (
            <span className="text-[13px] text-ink-muted">No values to draw for this alert.</span>
          )}
          {points.length > 0 && <span className="text-xs text-ink-muted">{rangeNote}</span>}
        </div>
      )}

      {peerChanges && (
        <div className="flex flex-col gap-1.5">
          <span className="text-[13px] font-semibold">Change this quarter, next to other countries</span>
          <Suspense fallback={<ChartLoading />}>
            <PeerChangeChart data={peerChanges} />
          </Suspense>
        </div>
      )}

      {other && (
        <div className="flex flex-col gap-1.5">
          <span className="text-[13px] font-semibold">{other.name} over the same quarters</span>
          <Suspense fallback={<ChartLoading height={180} />}>
          <SeriesChart
            points={other.points}
            alertPeriod={a.period}
            mainName={`${label("country", a.country)} · ${other.name}`}
            yLabel={label("unit", other.unit || (other.series ? SERIES_UNIT[other.series] : "") || "")}
            ariaLabel={`${other.name} for ${label("country", a.country)} over time, to compare with ${label("series", a.series)}.`}
            height={180}
          />
          </Suspense>
        </div>
      )}

      <div className="flex flex-col gap-2">
        <span className="text-[13px] font-semibold">
          Found in {ways} {ways === 1 ? "way" : "ways"}
        </span>
        <div className="flex flex-wrap gap-1.5">
          {chips.map((c) =>
            c.self ? (
              <span key={c.key} className="rounded-full bg-ink px-2.5 py-[5px] text-xs text-white" title={`This alert · ${official("method", c.key)}`}>
                {c.text}
              </span>
            ) : c.id ? (
              <Link
                key={c.key}
                to={alertPath(c.id, search)}
                className="inline-flex min-h-[28px] items-center rounded-full bg-chip px-2.5 py-[5px] text-xs text-ink no-underline hover:text-accent"
                title={`Open this alert · ${official("method", c.key)}`}
              >
                {c.text}
              </Link>
            ) : (
              <span key={c.key} className="rounded-full bg-chip px-2.5 py-[5px] text-xs text-ink" title={`${official("method", c.key)} · flagged a nearby quarter`}>
                {c.text}
              </span>
            ),
          )}
        </div>
      </div>

      <Link to={decidePath(a.alert_id)} className="btn-primary w-full">
        Decide on this →
      </Link>

      <span className="auditor">
        Technical detail for auditors: {a.anomaly_code ? `${a.anomaly_code} · ` : ""}
        {a.control_id ? `${a.control_id} · ` : ""}
        {official("reason", a.reason_code)} · method {a.method} · alert <span className="mono break-all">{a.alert_id}</span>
        {a.group_id ? (
          <>
            {" "}
            · group <span className="mono break-all">{a.group_id}</span>
          </>
        ) : null}
      </span>
    </aside>
  );
}
