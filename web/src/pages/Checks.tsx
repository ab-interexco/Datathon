import { UploadIcon } from "../components/ImportPanel";
import { useEffect, useMemo, useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { PageHeader } from "../components/PageHeader";
import { ErrorBox, Loading } from "../components/States";
import { SelectField, TextField } from "../components/Form";
import { ApiError, searchRuns, type RunsQuery, type RunSummary } from "../lib/api";
import { useRuns } from "../lib/state";
import { entries, label, official, TEXT, runDataLabel } from "../lib/words";
import { formatNumber, formatPct, formatWhen } from "../lib/format";

const KEYS = ["q", "dataset", "status", "replays", "evidence_status", "min_completion", "date_from", "date_to"] as const;

function StatusChip({ status }: { status: string | null | undefined }) {
  const s = status ?? "UNKNOWN";
  const cls =
    s === "COMPLETED" ? "bg-done-bg text-done" : s === "RUNNING" ? "bg-soon-bg text-soon" : "bg-first-bg text-first";
  return (
    <span className={`inline-block rounded-xl px-2.5 py-1 text-xs font-semibold leading-tight ${cls}`} title={`Official: ${official("runStatus", s)}`}>
      {label("runStatus", s)}
    </span>
  );
}

function Badge({ children, title }: { children: string; title: string }) {
  return (
    <span className="inline-block whitespace-nowrap rounded-full border border-field bg-card px-2 py-0.5 text-xs font-semibold" title={title}>
      {children}
    </span>
  );
}

/** "At least N % complete" (0–100), applied when the user leaves the field or presses Enter. */
function MinCompletion({ value, onChange, error }: { value: string; onChange: (v: string) => void; error?: string }) {
  const [v, setV] = useState(value);
  useEffect(() => setV(value), [value]);
  const commit = () => {
    const t = v.trim();
    if (t === value) return;
    onChange(t === "" ? "" : String(Math.max(0, Math.min(100, Number(t) || 0))));
  };
  return (
    <TextField
      id="checks-min"
      label="At least … % complete"
      type="number"
      min={0}
      max={100}
      inputMode="numeric"
      placeholder="e.g. 95"
      value={v}
      onChange={(e) => setV(e.target.value)}
      onBlur={commit}
      onKeyDown={(e) => {
        if (e.key === "Enter") {
          e.preventDefault();
          commit();
        }
      }}
      error={error}
    />
  );
}

export default function Checks() {
  const { selected, selectRun } = useRuns();
  const navigate = useNavigate();
  const [params, setParams] = useSearchParams();
  const filters: RunsQuery = useMemo(() => {
    const f: Record<string, string> = {};
    for (const k of KEYS) {
      const v = params.get(k);
      if (v) f[k] = v;
    }
    return f as RunsQuery;
  }, [params]);
  const [q, setQ] = useState(filters.q ?? "");
  useEffect(() => setQ(filters.q ?? ""), [filters.q]);
  useEffect(() => {
    if ((filters.q ?? "") === q) return;
    const t = window.setTimeout(() => setFilter("q", q), 300);
    return () => window.clearTimeout(t);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [q]);

  const [rows, setRows] = useState<RunSummary[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [fieldErrors, setFieldErrors] = useState<Record<string, string>>({});
  const [tick, setTick] = useState(0);

  useEffect(() => {
    const ctrl = new AbortController();
    setError(null);
    searchRuns(filters, ctrl.signal)
      .then((r) => {
        setRows(r);
        setFieldErrors({});
      })
      .catch((e: unknown) => {
        if ((e as Error)?.name === "AbortError") return;
        if (e instanceof ApiError && Object.keys(e.fields).length) setFieldErrors(e.fields);
        else setError(e instanceof ApiError ? e.message : TEXT.genericError);
      });
    return () => ctrl.abort();
  }, [filters, tick]);

  function setFilter(k: string, v: string) {
    const next = new URLSearchParams(params);
    if (v) next.set(k, v);
    else next.delete(k);
    setParams(next, { replace: true });
  }
  const anyFilter = KEYS.some((k) => !!filters[k]);

  function open(r: RunSummary, to: string) {
    selectRun(r.run_id);
    navigate(to);
  }

  return (
    <>
      <PageHeader
        title="All past checks"
        purpose="Every check that was run, newest first. Find one and open it to work on it."
        aside={
          <Link to="/?import=1" className="btn-secondary">
              <UploadIcon size={18} />
              Import new data
            </Link>
        }
      />

      <section className="card flex flex-col gap-4 p-5" aria-label="Search and filters">
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 xl:grid-cols-[minmax(0,2fr)_repeat(3,minmax(0,1fr))]">
          <TextField
            id="checks-q"
            label="Search"
            placeholder="ID, name, data…"
            value={q}
            onChange={(e) => setQ(e.target.value)}
            className="sm:col-span-2 xl:col-span-1"
            type="search"
          />
          <SelectField id="checks-dataset" label="Data" value={filters.dataset ?? ""} onChange={(e) => setFilter("dataset", e.target.value)}>
            <option value="">All data</option>
            {entries("dataset").map((d) => (
              <option key={d.code} value={d.code}>
                {d.label}
              </option>
            ))}
          </SelectField>
          <SelectField id="checks-status" label="Result" value={filters.status ?? ""} onChange={(e) => setFilter("status", e.target.value)}>
            <option value="">Any result</option>
            {entries("runStatus").map((d) => (
              <option key={d.code} value={d.code}>
                {d.label}
              </option>
            ))}
          </SelectField>
          <SelectField
            id="checks-replays"
            label="Checks run again"
            value={filters.replays ?? ""}
            onChange={(e) => setFilter("replays", e.target.value)}
            error={fieldErrors.replays}
          >
            <option value="">Show them</option>
            <option value="exclude">Hide them</option>
            <option value="only">Show only them</option>
          </SelectField>
          <SelectField
            id="checks-evidence"
            label="Proof folder"
            value={filters.evidence_status ?? ""}
            onChange={(e) => setFilter("evidence_status", e.target.value)}
            error={fieldErrors.evidence_status}
          >
            <option value="">Any</option>
            {entries("evidenceStatus").map((d) => (
              <option key={d.code} value={d.code}>
                {d.label}
              </option>
            ))}
          </SelectField>
          <MinCompletion value={filters.min_completion ?? ""} onChange={(v) => setFilter("min_completion", v)} error={fieldErrors.min_completion} />
          <div className="grid grid-cols-2 gap-3 sm:col-span-2 xl:col-span-2 xl:max-w-[440px]">
            <TextField
              id="checks-from"
              label="From"
              type="date"
              value={filters.date_from ?? ""}
              onChange={(e) => setFilter("date_from", e.target.value)}
              error={fieldErrors.date_from}
            />
            <TextField
              id="checks-to"
              label="To"
              type="date"
              value={filters.date_to ?? ""}
              onChange={(e) => setFilter("date_to", e.target.value)}
              error={fieldErrors.date_to}
            />
          </div>
        </div>
        {anyFilter && (
          <button type="button" className="btn-secondary self-start min-h-[44px] px-4 py-2 text-sm" onClick={() => setParams(new URLSearchParams(), { replace: true })}>
            Clear filters
          </button>
        )}
      </section>

      {error && <ErrorBox message={error} onRetry={() => setTick((t) => t + 1)} />}
      {!error && !rows && (
        <div className="panel">
          <Loading text="Loading the checks…" />
        </div>
      )}
      {!error && rows && rows.length === 0 && (
        <section className="panel flex flex-col items-start gap-3">
          <h2 className="m-0 text-2xl font-extrabold">{anyFilter ? "No check matches" : "No check yet"}</h2>
          <p className="m-0 text-[15px] text-ink-muted">
            {anyFilter ? "Try fewer filters or another search." : "Start a check: it will appear here."}
          </p>
          {anyFilter ? (
            <button type="button" className="btn-secondary" onClick={() => setParams(new URLSearchParams(), { replace: true })}>
              Clear filters
            </button>
          ) : (
            <button type="button" className="btn-primary" onClick={() => navigate("/")}>
              Start a check →
            </button>
          )}
        </section>
      )}

      {!error && rows && rows.length > 0 && (
        <div className="card overflow-x-auto rounded-panel p-2">
          <table className="w-full border-collapse text-sm max-md:block md:min-w-[900px]">
            <caption className="sr-only">Past checks, newest first</caption>
            <thead className="max-md:sr-only">
              <tr className="text-left text-xs text-ink-muted">
                <th scope="col" className="border-b border-line px-2 py-3 font-semibold">When</th>
                <th scope="col" className="border-b border-line px-2 py-3 font-semibold">Data</th>
                <th scope="col" className="border-b border-line px-2 py-3 font-semibold">Started by</th>
                <th scope="col" className="border-b border-line px-2 py-3 font-semibold">Result</th>
                <th scope="col" className="border-b border-line px-2 py-3 text-right font-semibold">Things to check</th>
                <th scope="col" className="border-b border-line px-2 py-3 text-right font-semibold">Proof folder</th>
                <th scope="col" className="border-b border-line px-2 py-3 font-semibold">Practice</th>
                <th scope="col" className="border-b border-line px-2 py-3 font-semibold">
                  <span className="sr-only">Open</span>
                </th>
              </tr>
            </thead>
            <tbody className="max-md:block">
              {rows.map((r) => {
                const on = r.run_id === selected?.run_id;
                const cell = `md:border-b md:border-chip md:px-2 md:py-3 ${on ? "md:bg-chip" : ""}`;
                return (
                  <tr
                    key={r.run_id}
                    aria-current={on ? "true" : undefined}
                    className={`max-md:flex max-md:flex-wrap max-md:items-center max-md:gap-x-3 max-md:gap-y-2 max-md:border-b max-md:border-chip max-md:px-3 max-md:py-4 ${on ? "max-md:bg-chip" : ""}`}
                  >
                    <th scope="row" className={`${cell} text-left font-semibold max-md:w-full`}>
                      {formatWhen(r.started_at)}
                      <span className="block font-mono text-[11px] font-normal text-ink-muted">{r.run_id}</span>
                      {r.replay_of && (
                        <span className="block text-xs font-normal text-ink-muted">
                          Run again of <span className="font-mono">{r.replay_of}</span>
                        </span>
                      )}
                    </th>
                    <td className={`${cell} md:whitespace-nowrap`}>{runDataLabel(r)}</td>
                    <td className={cell}>
                      <span className="md:hidden">by </span>
                      {r.run_by || "—"}
                    </td>
                    <td className={cell}>
                      <StatusChip status={r.status} />
                    </td>
                    <td className={`${cell} md:text-right`}>
                      {formatNumber(r.alerts_total ?? null)}
                      <span className="md:hidden"> things to check</span>
                    </td>
                    <td className={`${cell} md:text-right`}>
                      <span className="md:hidden">proof </span>
                      {formatPct(r.completion_pct ?? null)}
                      {r.evidence_version ? <span className="block text-xs text-ink-muted max-md:inline"> v{r.evidence_version}</span> : null}
                    </td>
                    <td className={cell}>
                      <span className="flex flex-wrap gap-1">
                        {r.frozen === true && <Badge title="Official: Frozen">Locked</Badge>}
                        {r.evaluated === true && <Badge title="Official: Evaluated">Compared</Badge>}
                        {r.frozen !== true && r.evaluated !== true && <span className="text-ink-muted max-md:hidden">—</span>}
                      </span>
                    </td>
                    <td className={`${cell} max-md:w-full`}>
                      <span className="flex flex-wrap gap-2 md:flex-nowrap md:justify-end">
                        <button
                          type="button"
                          className="btn-secondary min-h-[44px] whitespace-nowrap px-3 py-2 text-sm"
                          onClick={() => open(r, "/")}
                          aria-label={`Open the check of ${formatWhen(r.started_at)}`}
                        >
                          Open
                        </button>
                        <button
                          type="button"
                          className="btn-secondary min-h-[44px] whitespace-nowrap px-3 py-2 text-sm"
                          onClick={() => open(r, "/proof")}
                          aria-label={`Proof folder of the check of ${formatWhen(r.started_at)}`}
                        >
                          Proof folder
                        </button>
                      </span>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
          <p className="m-0 px-2.5 py-3 text-[13px] text-ink-muted">
            {formatNumber(rows.length)} {rows.length === 1 ? "check" : "checks"}. The highlighted row is the check you are working
            on. <span className="auditor">Official: {official("term", "runs")}</span>
          </p>
        </div>
      )}
    </>
  );
}
