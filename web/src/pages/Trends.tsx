import { useEffect, useMemo, useState, type ReactNode } from "react";
import { Link } from "react-router-dom";
import { Bar, BarChart, CartesianGrid, Legend, Line, LineChart, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { PageHeader } from "../components/PageHeader";
import { ErrorBox, Loading } from "../components/States";
import { SelectField } from "../components/Form";
import { ApiError, getMonitoring, type MonitoringAnswer, type ThresholdRow } from "../lib/api";
import { entries, label, official, TEXT } from "../lib/words";
import { formatNumber, formatPct, formatWhen } from "../lib/format";

const COLORS = { High: "#C8102E", Medium: "#F79009", Low: "#98A2B3", decided: "#067647", open: "#CFCFCF", proof: "#111111" };

function shortWhen(iso: string | null | undefined): string {
  if (!iso) return "—";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso;
  return `${d.toLocaleDateString("en-GB", { day: "numeric", month: "short" })} ${d.toLocaleTimeString("en-GB", { hour: "2-digit", minute: "2-digit" })}`;
}

function ChartCard({ id, title, text, children }: { id: string; title: string; text: string; children: ReactNode }) {
  return (
    <section className="panel flex min-w-0 flex-col gap-2 p-6" aria-labelledby={`${id}-title`}>
      <h2 id={`${id}-title`} className="m-0 text-[20px] font-extrabold">
        {title}
      </h2>
      <p className="m-0 text-sm text-ink-muted">{text}</p>
      <div role="img" aria-label={`${title}. The numbers are in the table "See the numbers" below.`} className="h-[260px] w-full">
        {children}
      </div>
    </section>
  );
}

export function valueText(v: unknown): string {
  if (typeof v === "boolean") return v ? "Yes" : "No";
  if (typeof v === "number") return String(v);
  if (v == null) return "—";
  return String(v);
}

export function LimitsTable({ rows, caption }: { rows: ThresholdRow[]; caption: string }) {
  return (
    <div className="overflow-x-auto">
      <table className="w-full min-w-[560px] border-collapse text-sm">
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
              <td className="border-b border-chip p-3 text-right font-semibold">{valueText(t.value)}</td>
              <td className="border-b border-chip p-3">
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

export default function Trends() {
  const [dataset, setDataset] = useState("");
  const [withReplays, setWithReplays] = useState(false);
  const [data, setData] = useState<MonitoringAnswer | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [tick, setTick] = useState(0);

  useEffect(() => {
    const ctrl = new AbortController();
    setError(null);
    getMonitoring({ dataset, replays: withReplays ? "include" : "exclude" }, ctrl.signal)
      .then(setData)
      .catch((e: unknown) => {
        if ((e as Error)?.name === "AbortError") return;
        setError(e instanceof ApiError ? e.message : TEXT.genericError);
      });
    return () => ctrl.abort();
  }, [dataset, withReplays, tick]);

  const rows = useMemo(
    () =>
      (data?.runs ?? []).map((r) => ({
        name: `${shortWhen(r.started_at)}${r.dataset === "test" ? " (P)" : r.dataset === "reference" ? " (O)" : ""}${r.replay_of ? " again" : ""}`,
        run: r,
        High: r.alerts_by_severity?.High ?? 0,
        Medium: r.alerts_by_severity?.Medium ?? 0,
        Low: r.alerts_by_severity?.Low ?? 0,
        proof: r.completion_pct ?? null,
        decided: r.alerts_decided ?? 0,
        open: r.alerts_open ?? 0,
      })),
    [data],
  );
  const minProof = data?.thresholds.find((t) => t.param === "evidence.completion_threshold_pct")?.value;

  return (
    <>
      <PageHeader
        title="Trends over time"
        purpose="How the number of things to check, the proof folders and the decisions change from one check to the next."
      />

      <section className="card flex flex-wrap items-end gap-4 p-5" aria-label="What to show">
        <SelectField id="trends-data" label="Data" value={dataset} onChange={(e) => setDataset(e.target.value)} className="w-[220px]">
          <option value="">All data</option>
          {entries("dataset").map((d) => (
            <option key={d.code} value={d.code}>
              {d.label}
            </option>
          ))}
        </SelectField>
        <label className="flex min-h-[44px] cursor-pointer items-center gap-3 text-[15px]">
          <input type="checkbox" className="h-5 w-5 accent-ink" checked={withReplays} onChange={(e) => setWithReplays(e.target.checked)} />
          Include checks that were run again
        </label>
        <span className="auditor pb-3">
          Official: {official("term", "monitoring")} · {official("term", "replay")} {withReplays ? "included" : "excluded"}
        </span>
      </section>

      {error && <ErrorBox message={error} onRetry={() => setTick((t) => t + 1)} />}
      {!error && !data && (
        <div className="panel">
          <Loading text="Loading the trends…" />
        </div>
      )}
      {!error && data && rows.length === 0 && (
        <section className="panel flex flex-col items-start gap-3">
          <h2 className="m-0 text-2xl font-extrabold">Nothing to show yet</h2>
          <p className="m-0 text-[15px] text-ink-muted">No finished check matches this choice. Start a check to see trends.</p>
          <Link to="/" className="btn-primary">
            Start a check →
          </Link>
        </section>
      )}

      {!error && data && rows.length > 0 && (
        <>
          {rows.length < 3 && (
            <p className="m-0 rounded-xl bg-chip px-4 py-3 text-[15px]">
              Only {rows.length} {rows.length === 1 ? "check" : "checks"} so far: trends become meaningful after more checks.
            </p>
          )}
          <p className="m-0 text-[13px] text-ink-muted">(O) = {label("dataset", "reference")} · (P) = {label("dataset", "test")}</p>
          <div className="grid grid-cols-1 gap-5 xl:grid-cols-2">
            <ChartCard id="t-alerts" title="Things to check per check" text="How many alerts each check raised, by importance.">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={rows} margin={{ top: 8, right: 8, bottom: 8, left: 0 }}>
                  <CartesianGrid stroke="#F2F2F2" vertical={false} />
                  <XAxis dataKey="name" tick={{ fontSize: 11, fill: "#5C5C5C" }} interval={0} angle={rows.length > 4 ? -20 : 0} textAnchor={rows.length > 4 ? "end" : "middle"} height={rows.length > 4 ? 50 : 30} />
                  <YAxis allowDecimals={false} tick={{ fontSize: 12, fill: "#5C5C5C" }} width={40} />
                  <Tooltip />
                  <Legend wrapperStyle={{ fontSize: 12 }} />
                  {(["High", "Medium", "Low"] as const).map((s) => (
                    <Bar key={s} dataKey={s} name={label("importance", s)} stackId="a" fill={COLORS[s]} isAnimationActive={false} />
                  ))}
                </BarChart>
              </ResponsiveContainer>
            </ChartCard>
            <ChartCard
              id="t-proof"
              title="Proof folder complete"
              text={`Share of the proof folder that is complete${typeof minProof === "number" ? `; the dashed line is the minimum (${minProof}%)` : ""}.`}
            >
              <ResponsiveContainer width="100%" height="100%">
                <LineChart data={rows} margin={{ top: 8, right: 16, bottom: 8, left: 0 }}>
                  <CartesianGrid stroke="#F2F2F2" vertical={false} />
                  <XAxis dataKey="name" tick={{ fontSize: 11, fill: "#5C5C5C" }} interval={0} angle={rows.length > 4 ? -20 : 0} textAnchor={rows.length > 4 ? "end" : "middle"} height={rows.length > 4 ? 50 : 30} />
                  <YAxis domain={[0, 100]} tick={{ fontSize: 12, fill: "#5C5C5C" }} width={40} unit="%" />
                  <Tooltip />
                  {typeof minProof === "number" && <ReferenceLine y={minProof} stroke="#C8102E" strokeDasharray="5 4" />}
                  <Line dataKey="proof" name="Complete (%)" stroke={COLORS.proof} strokeWidth={2} dot={{ r: 4 }} isAnimationActive={false} connectNulls />
                </LineChart>
              </ResponsiveContainer>
            </ChartCard>
            <ChartCard id="t-decided" title="Decisions made" text="For each check: alerts already decided by a person and alerts not decided yet.">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={rows} margin={{ top: 8, right: 8, bottom: 8, left: 0 }}>
                  <CartesianGrid stroke="#F2F2F2" vertical={false} />
                  <XAxis dataKey="name" tick={{ fontSize: 11, fill: "#5C5C5C" }} interval={0} angle={rows.length > 4 ? -20 : 0} textAnchor={rows.length > 4 ? "end" : "middle"} height={rows.length > 4 ? 50 : 30} />
                  <YAxis allowDecimals={false} tick={{ fontSize: 12, fill: "#5C5C5C" }} width={40} />
                  <Tooltip />
                  <Legend wrapperStyle={{ fontSize: 12 }} />
                  <Bar dataKey="decided" name="Decided" stackId="d" fill={COLORS.decided} isAnimationActive={false} />
                  <Bar dataKey="open" name="Not decided yet" stackId="d" fill={COLORS.open} isAnimationActive={false} />
                </BarChart>
              </ResponsiveContainer>
            </ChartCard>
            <section className="panel flex min-w-0 flex-col gap-2 p-6" aria-labelledby="t-practice-title">
              <h2 id="t-practice-title" className="m-0 text-[20px] font-extrabold">
                Practice results
              </h2>
              <p className="m-0 text-sm text-ink-muted">Checks on the practice data that were compared with the answer card.</p>
              {data.evaluations.length === 0 ? (
                <p className="m-0 text-[15px]">No practice check has been compared yet.</p>
              ) : (
                <ul className="m-0 flex list-none flex-col gap-3 p-0">
                  {data.evaluations.map((e) => (
                    <li key={e.run_id} className="flex flex-col gap-0.5 border-t border-chip pt-3">
                      <span className="text-[15px]">
                        <span className="font-semibold">{formatWhen(e.started_at)}</span>: {label("term", "recall").toLowerCase()}{" "}
                        <span className="font-semibold">
                          {e.errors_found ?? "—"} of {e.errors_total ?? "—"}
                        </span>
                      </span>
                      <span className="auditor">
                        recall {typeof e.recall === "number" ? formatPct(Math.round(e.recall * 1000) / 10) : "—"} · precision{" "}
                        {typeof e.precision === "number" ? formatPct(Math.round(e.precision * 1000) / 10) : "—"} ·{" "}
                        <span className="font-mono">{e.run_id}</span>
                      </span>
                    </li>
                  ))}
                </ul>
              )}
              <Link to="/practice" className="self-start text-sm">
                Open Practice results
              </Link>
            </section>
          </div>

          <details className="card px-5 py-2">
            <summary className="min-h-[44px] cursor-pointer py-2.5 text-[15px] font-semibold">See the numbers</summary>
            <div className="overflow-x-auto pb-3">
              <table className="w-full min-w-[720px] border-collapse text-sm">
                <caption className="sr-only">Numbers behind the charts, oldest check first</caption>
                <thead>
                  <tr className="text-left text-xs text-ink-muted">
                    <th scope="col" className="border-b border-line p-2 font-semibold">Check</th>
                    <th scope="col" className="border-b border-line p-2 font-semibold">Data</th>
                    <th scope="col" className="border-b border-line p-2 text-right font-semibold">{label("importance", "High")}</th>
                    <th scope="col" className="border-b border-line p-2 text-right font-semibold">{label("importance", "Medium")}</th>
                    <th scope="col" className="border-b border-line p-2 text-right font-semibold">{label("importance", "Low")}</th>
                    <th scope="col" className="border-b border-line p-2 text-right font-semibold">Proof complete</th>
                    <th scope="col" className="border-b border-line p-2 text-right font-semibold">Decided</th>
                    <th scope="col" className="border-b border-line p-2 text-right font-semibold">Not decided</th>
                  </tr>
                </thead>
                <tbody>
                  {rows.map((r) => (
                    <tr key={r.run.run_id}>
                      <th scope="row" className="border-b border-chip p-2 text-left font-medium">
                        {formatWhen(r.run.started_at)}
                        {r.run.replay_of ? " (run again)" : ""}
                        <span className="block font-mono text-[11px] font-normal text-ink-muted">{r.run.run_id}</span>
                      </th>
                      <td className="border-b border-chip p-2">{label("dataset", r.run.dataset ?? "")}</td>
                      <td className="border-b border-chip p-2 text-right">{formatNumber(r.High)}</td>
                      <td className="border-b border-chip p-2 text-right">{formatNumber(r.Medium)}</td>
                      <td className="border-b border-chip p-2 text-right">{formatNumber(r.Low)}</td>
                      <td className="border-b border-chip p-2 text-right">{formatPct(r.proof)}</td>
                      <td className="border-b border-chip p-2 text-right">{formatNumber(r.decided)}</td>
                      <td className="border-b border-chip p-2 text-right">{formatNumber(r.open)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </details>

          <section className="panel flex flex-col gap-3 p-6" aria-labelledby="t-limits-title">
            <h2 id="t-limits-title" className="m-0 text-[20px] font-extrabold">
              Limits in use
            </h2>
            <p className="m-0 text-sm text-ink-muted">
              The limits AEGIS uses today to decide what is unusual. To ask for a change, go to{" "}
              <Link to="/settings">Settings &amp; changes</Link>.
            </p>
            <LimitsTable rows={data.thresholds} caption="Limits in use" />
            <span className="auditor">Source: {data.source ?? "run summaries"}</span>
          </section>
        </>
      )}
    </>
  );
}
