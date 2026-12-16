import { useEffect, useMemo, useState, type ReactNode } from "react";
import { Link } from "react-router-dom";
import { Bar, BarChart, CartesianGrid, Legend, Line, LineChart, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { PageHeader } from "../components/PageHeader";
import { ErrorBox, Loading } from "../components/States";
import { SelectField } from "../components/Form";
import { ApiError, getMonitoring, type MonitoringAnswer } from "../lib/api";
import { LimitsTable } from "../components/LimitsTable";
import { useT } from "../lib/i18n";

const COLORS = { High: "#C8102E", Medium: "#F79009", Low: "#98A2B3", decided: "#067647", open: "#CFCFCF", proof: "#111111" };


function ChartCard({ id, title, text, children }: { id: string; title: string; text: string; children: ReactNode }) {
  const { t } = useT();
  return (
    <section className="panel flex min-w-0 flex-col gap-2 p-6" aria-labelledby={`${id}-title`}>
      <h2 id={`${id}-title`} className="m-0 text-[20px] font-extrabold">
        {title}
      </h2>
      <p className="m-0 text-sm text-ink-muted">{text}</p>
      <div role="img" aria-label={t('{title}. The numbers are in the table "See the numbers" below.', { title })} className="h-[260px] w-full">
        {children}
      </div>
    </section>
  );
}

export default function Trends() {
  const { t, tn, tr, label, official, entries, text, runDataLabel, screen, fmt } = useT();
  const formatNumber = fmt.number;
  const formatPct = fmt.pct;
  const formatWhen = fmt.when;
  const shortWhen = (iso: string | null | undefined) => (iso ? fmt.short(iso) : "—");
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
        setError(e instanceof ApiError ? e.message : text("genericError"));
      });
    return () => ctrl.abort();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [dataset, withReplays, tick]);

  const rows = useMemo(
    () =>
      (data?.runs ?? []).map((r) => ({
        name: `${shortWhen(r.started_at)}${r.dataset === "test" ? t(" (V)") : r.dataset === "reference" ? t(" (O)") : ""}${r.replay_of ? t(" again") : ""}`,
        run: r,
        High: r.alerts_by_severity?.High ?? 0,
        Medium: r.alerts_by_severity?.Medium ?? 0,
        Low: r.alerts_by_severity?.Low ?? 0,
        proof: r.completion_pct ?? null,
        decided: r.alerts_decided ?? 0,
        open: r.alerts_open ?? 0,
      })),
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [data, t, fmt],
  );
  const minProof = data?.thresholds.find((t) => t.param === "evidence.completion_threshold_pct")?.value;

  return (
    <>
      <PageHeader
        title={screen("trends")}
        purpose={t("How the number of things to check, the proof folders and the decisions change from one check to the next.")}
      />

      <section className="card flex flex-wrap items-end gap-4 p-5" aria-label={t("What to show")}>
        <SelectField id="trends-data" label={t("Data")} value={dataset} onChange={(e) => setDataset(e.target.value)} className="w-[220px]">
          <option value="">{t("All data")}</option>
          {entries("dataset").map((d) => (
            <option key={d.code} value={d.code}>
              {d.label}
            </option>
          ))}
        </SelectField>
        <label className="flex min-h-[44px] cursor-pointer items-center gap-3 text-[15px]">
          <input type="checkbox" className="h-5 w-5 accent-ink" checked={withReplays} onChange={(e) => setWithReplays(e.target.checked)} />
          {t("Include checks that were run again")}
        </label>
        <span className="auditor pb-3">
          {t(withReplays ? "Official: {monitoring} · {replay} included" : "Official: {monitoring} · {replay} excluded", { monitoring: official("term", "monitoring"), replay: official("term", "replay") })}
        </span>
      </section>

      {error && <ErrorBox message={error} onRetry={() => setTick((t) => t + 1)} />}
      {!error && !data && (
        <div className="panel">
          <Loading text={t("Loading the trends…")} />
        </div>
      )}
      {!error && data && rows.length === 0 && (
        <section className="panel flex flex-col items-start gap-3">
          <h2 className="m-0 text-2xl font-extrabold">{t("Nothing to show yet")}</h2>
          <p className="m-0 text-[15px] text-ink-muted">{t("No finished check matches this choice. Start a check to see trends.")}</p>
          <Link to="/" className="btn-primary">
            {t("Start a check →")}
          </Link>
        </section>
      )}

      {!error && data && rows.length > 0 && (
        <>
          {rows.length < 3 && (
            <p className="m-0 rounded-xl bg-chip px-4 py-3 text-[15px]">
              {tn(rows.length, "Only {n} check so far: trends become meaningful after more checks.", "Only {n} checks so far: trends become meaningful after more checks.")}
            </p>
          )}
          <p className="m-0 text-[13px] text-ink-muted">{t("(O) = {o} · (V) = {p}", { o: label("dataset", "reference"), p: label("dataset", "test") })}</p>
          <div className="grid grid-cols-1 gap-5 xl:grid-cols-2">
            <ChartCard id="t-alerts" title={t("Things to check per check")} text={t("How many alerts each check raised, by importance.")}>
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
              title={t("Proof folder complete")}
              text={typeof minProof === "number" ? t("Share of the proof folder that is complete; the dashed line is the minimum ({pct}).", { pct: formatPct(minProof) }) : t("Share of the proof folder that is complete.")}
            >
              <ResponsiveContainer width="100%" height="100%">
                <LineChart data={rows} margin={{ top: 8, right: 16, bottom: 8, left: 0 }}>
                  <CartesianGrid stroke="#F2F2F2" vertical={false} />
                  <XAxis dataKey="name" tick={{ fontSize: 11, fill: "#5C5C5C" }} interval={0} angle={rows.length > 4 ? -20 : 0} textAnchor={rows.length > 4 ? "end" : "middle"} height={rows.length > 4 ? 50 : 30} />
                  <YAxis domain={[0, 100]} tick={{ fontSize: 12, fill: "#5C5C5C" }} width={40} unit="%" />
                  <Tooltip />
                  {typeof minProof === "number" && <ReferenceLine y={minProof} stroke="#C8102E" strokeDasharray="5 4" />}
                  <Line dataKey="proof" name={t("Complete (%)")} stroke={COLORS.proof} strokeWidth={2} dot={{ r: 4 }} isAnimationActive={false} connectNulls />
                </LineChart>
              </ResponsiveContainer>
            </ChartCard>
            <ChartCard id="t-decided" title={t("Decisions made")} text={t("For each check: alerts already decided by a person and alerts not decided yet.")}>
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={rows} margin={{ top: 8, right: 8, bottom: 8, left: 0 }}>
                  <CartesianGrid stroke="#F2F2F2" vertical={false} />
                  <XAxis dataKey="name" tick={{ fontSize: 11, fill: "#5C5C5C" }} interval={0} angle={rows.length > 4 ? -20 : 0} textAnchor={rows.length > 4 ? "end" : "middle"} height={rows.length > 4 ? 50 : 30} />
                  <YAxis allowDecimals={false} tick={{ fontSize: 12, fill: "#5C5C5C" }} width={40} />
                  <Tooltip />
                  <Legend wrapperStyle={{ fontSize: 12 }} />
                  <Bar dataKey="decided" name={t("Decided")} stackId="d" fill={COLORS.decided} isAnimationActive={false} />
                  <Bar dataKey="open" name={t("Not decided yet")} stackId="d" fill={COLORS.open} isAnimationActive={false} />
                </BarChart>
              </ResponsiveContainer>
            </ChartCard>
            <section className="panel flex min-w-0 flex-col gap-2 p-6" aria-labelledby="t-practice-title">
              <h2 id="t-practice-title" className="m-0 text-[20px] font-extrabold">
                {t("Detection validation")}
              </h2>
              <p className="m-0 text-sm text-ink-muted">{t("Validation checks that were compared with the sealed list of known issues.")}</p>
              {data.evaluations.length === 0 ? (
                <p className="m-0 text-[15px]">{t("No validation check has been compared yet.")}</p>
              ) : (
                <ul className="m-0 flex list-none flex-col gap-3 p-0">
                  {data.evaluations.map((e) => (
                    <li key={e.run_id} className="flex flex-col gap-0.5 border-t border-chip pt-3">
                      <span className="text-[15px]">
                        <span className="font-semibold">{formatWhen(e.started_at)}</span>: {label("term", "recall").toLowerCase()}{" "}
                        <span className="font-semibold">
                          {t("{a} of {b}", { a: e.errors_found ?? "—", b: e.errors_total ?? "—" })}
                        </span>
                      </span>
                      <span className="auditor">
                        {t("recall {r} · precision {p} ·", {
                          r: typeof e.recall === "number" ? formatPct(Math.round(e.recall * 1000) / 10) : "—",
                          p: typeof e.precision === "number" ? formatPct(Math.round(e.precision * 1000) / 10) : "—",
                        })}{" "}
                        <span className="font-mono">{e.run_id}</span>
                      </span>
                    </li>
                  ))}
                </ul>
              )}
              <Link to="/validation" className="self-start text-sm">
                {t("Open Detection validation")}
              </Link>
            </section>
          </div>

          <details className="card px-5 py-2">
            <summary className="min-h-[44px] cursor-pointer py-2.5 text-[15px] font-semibold">{t("See the numbers")}</summary>
            <div className="overflow-x-auto pb-3">
              <table className="stack-sm w-full min-w-[720px] border-collapse text-sm">
                <caption className="sr-only">{t("Numbers behind the charts, oldest check first")}</caption>
                <thead>
                  <tr className="text-left text-xs text-ink-muted">
                    <th scope="col" className="border-b border-line p-2 font-semibold">{t("Check")}</th>
                    <th scope="col" className="border-b border-line p-2 font-semibold">{t("Data")}</th>
                    <th scope="col" className="border-b border-line p-2 text-right font-semibold">{label("importance", "High")}</th>
                    <th scope="col" className="border-b border-line p-2 text-right font-semibold">{label("importance", "Medium")}</th>
                    <th scope="col" className="border-b border-line p-2 text-right font-semibold">{label("importance", "Low")}</th>
                    <th scope="col" className="border-b border-line p-2 text-right font-semibold">{t("Proof complete")}</th>
                    <th scope="col" className="border-b border-line p-2 text-right font-semibold">{t("Decided")}</th>
                    <th scope="col" className="border-b border-line p-2 text-right font-semibold">{t("Not decided")}</th>
                  </tr>
                </thead>
                <tbody>
                  {rows.map((r) => (
                    <tr key={r.run.run_id}>
                      <th scope="row" className="border-b border-chip p-2 text-left font-medium">
                        {formatWhen(r.run.started_at)}
                        {r.run.replay_of ? t(" (run again)") : ""}
                        <span className="block font-mono text-[11px] font-normal text-ink-muted">{r.run.run_id}</span>
                      </th>
                      <td data-label={t("Data")} className="border-b border-chip p-2">{runDataLabel(r.run)}</td>
                      <td data-label={label("importance", "High")} className="border-b border-chip p-2 text-right">{formatNumber(r.High)}</td>
                      <td data-label={label("importance", "Medium")} className="border-b border-chip p-2 text-right">{formatNumber(r.Medium)}</td>
                      <td data-label={label("importance", "Low")} className="border-b border-chip p-2 text-right">{formatNumber(r.Low)}</td>
                      <td data-label={t("Proof complete")} className="border-b border-chip p-2 text-right">{formatPct(r.proof)}</td>
                      <td data-label={t("Decided")} className="border-b border-chip p-2 text-right">{formatNumber(r.decided)}</td>
                      <td data-label={t("Not decided")} className="border-b border-chip p-2 text-right">{formatNumber(r.open)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </details>

          <section className="panel flex flex-col gap-3 p-6" aria-labelledby="t-limits-title">
            <h2 id="t-limits-title" className="m-0 text-[20px] font-extrabold">
              {t("Limits in use")}
            </h2>
            <p className="m-0 text-sm text-ink-muted">
              {tr("The limits AEGIS uses today to decide what is unusual. To ask for a change, go to {link}.", {
                link: <Link to="/settings">{screen("settings")}</Link>,
              })}
            </p>
            <LimitsTable rows={data.thresholds} caption={t("Limits in use")} />
            <span className="auditor">{t("Source: {source}", { source: data.source ?? t("run summaries") })}</span>
          </section>
        </>
      )}
    </>
  );
}
