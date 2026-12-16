import { UploadIcon } from "../components/ImportPanel";
import { useEffect, useMemo, useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { PageHeader } from "../components/PageHeader";
import { ErrorBox, Loading } from "../components/States";
import { SelectField, TextField } from "../components/Form";
import { ApiError, searchRuns, type RunsQuery, type RunSummary } from "../lib/api";
import { useRuns } from "../lib/state";
import { useT } from "../lib/i18n";

const KEYS = ["q", "dataset", "status", "replays", "evidence_status", "min_completion", "date_from", "date_to"] as const;

function StatusChip({ status }: { status: string | null | undefined }) {
  const { t, label, official } = useT();
  const s = status ?? "UNKNOWN";
  const cls =
    s === "COMPLETED" ? "bg-done-bg text-done" : s === "RUNNING" ? "bg-soon-bg text-soon" : "bg-first-bg text-first";
  return (
    <span className={`inline-block rounded-xl px-2.5 py-1 text-xs font-semibold leading-tight ${cls}`} title={t("Official: {status}", { status: official("runStatus", s) })}>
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
  const { t: tr } = useT();
  useEffect(() => setV(value), [value]);
  const commit = () => {
    const t = v.trim();
    if (t === value) return;
    onChange(t === "" ? "" : String(Math.max(0, Math.min(100, Number(t) || 0))));
  };
  return (
    <TextField
      id="checks-min"
      label={tr("At least … % complete")}
      type="number"
      min={0}
      max={100}
      inputMode="numeric"
      placeholder={tr("e.g. 95")}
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
  const { t, tn, official, entries, text, runDataLabel, screen, fmt } = useT();
  const formatNumber = fmt.number;
  const formatPct = fmt.pct;
  const formatWhen = fmt.when;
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
        else setError(e instanceof ApiError ? e.message : text("genericError"));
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
        title={screen("checks")}
        purpose={t("Every check that was run, newest first. Find one and open it to work on it.")}
        aside={
          <Link to="/?import=1" className="btn-secondary">
              <UploadIcon size={18} />
              {t("Import new data")}
            </Link>
        }
      />

      <section className="card flex flex-col gap-4 p-5" aria-label={t("Search and filters")}>
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 xl:grid-cols-[minmax(0,2fr)_repeat(3,minmax(0,1fr))]">
          <TextField
            id="checks-q"
            label={t("Search")}
            placeholder={t("ID, name, data…")}
            value={q}
            onChange={(e) => setQ(e.target.value)}
            className="sm:col-span-2 xl:col-span-1"
            type="search"
          />
          <SelectField id="checks-dataset" label={t("Data")} value={filters.dataset ?? ""} onChange={(e) => setFilter("dataset", e.target.value)}>
            <option value="">{t("All data")}</option>
            {entries("dataset").map((d) => (
              <option key={d.code} value={d.code}>
                {d.label}
              </option>
            ))}
          </SelectField>
          <SelectField id="checks-status" label={t("Result")} value={filters.status ?? ""} onChange={(e) => setFilter("status", e.target.value)}>
            <option value="">{t("Any result")}</option>
            {entries("runStatus").map((d) => (
              <option key={d.code} value={d.code}>
                {d.label}
              </option>
            ))}
          </SelectField>
          <SelectField
            id="checks-replays"
            label={t("Checks run again")}
            value={filters.replays ?? ""}
            onChange={(e) => setFilter("replays", e.target.value)}
            error={fieldErrors.replays}
          >
            <option value="">{t("Show them")}</option>
            <option value="exclude">{t("Hide them")}</option>
            <option value="only">{t("Show only them")}</option>
          </SelectField>
          <SelectField
            id="checks-evidence"
            label={t("Proof folder")}
            value={filters.evidence_status ?? ""}
            onChange={(e) => setFilter("evidence_status", e.target.value)}
            error={fieldErrors.evidence_status}
          >
            <option value="">{t("Any")}</option>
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
              label={t("From")}
              type="date"
              value={filters.date_from ?? ""}
              onChange={(e) => setFilter("date_from", e.target.value)}
              error={fieldErrors.date_from}
            />
            <TextField
              id="checks-to"
              label={t("To")}
              type="date"
              value={filters.date_to ?? ""}
              onChange={(e) => setFilter("date_to", e.target.value)}
              error={fieldErrors.date_to}
            />
          </div>
        </div>
        {anyFilter && (
          <button type="button" className="btn-secondary self-start min-h-[44px] px-4 py-2 text-sm" onClick={() => setParams(new URLSearchParams(), { replace: true })}>
            {t("Clear filters")}
          </button>
        )}
      </section>

      {error && <ErrorBox message={error} onRetry={() => setTick((t) => t + 1)} />}
      {!error && !rows && (
        <div className="panel">
          <Loading text={t("Loading the checks…")} />
        </div>
      )}
      {!error && rows && rows.length === 0 && (
        <section className="panel flex flex-col items-start gap-3">
          <h2 className="m-0 text-2xl font-extrabold">{anyFilter ? t("No check matches") : t("No check yet")}</h2>
          <p className="m-0 text-[15px] text-ink-muted">
            {anyFilter ? t("Try fewer filters or another search.") : t("Start a check: it will appear here.")}
          </p>
          {anyFilter ? (
            <button type="button" className="btn-secondary" onClick={() => setParams(new URLSearchParams(), { replace: true })}>
              {t("Clear filters")}
            </button>
          ) : (
            <button type="button" className="btn-primary" onClick={() => navigate("/")}>
              {t("Start a check →")}
            </button>
          )}
        </section>
      )}

      {!error && rows && rows.length > 0 && (
        <div className="card overflow-x-auto rounded-panel p-2">
          <table className="w-full border-collapse text-sm max-md:block md:min-w-[900px]">
            <caption className="sr-only">{t("Past checks, newest first")}</caption>
            <thead className="max-md:sr-only">
              <tr className="text-left text-xs text-ink-muted">
                <th scope="col" className="border-b border-line px-2 py-3 font-semibold">{t("When")}</th>
                <th scope="col" className="border-b border-line px-2 py-3 font-semibold">{t("Data")}</th>
                <th scope="col" className="border-b border-line px-2 py-3 font-semibold">{t("Started by")}</th>
                <th scope="col" className="border-b border-line px-2 py-3 font-semibold">{t("Result")}</th>
                <th scope="col" className="border-b border-line px-2 py-3 text-right font-semibold">{t("Things to check")}</th>
                <th scope="col" className="border-b border-line px-2 py-3 text-right font-semibold">{t("Proof folder")}</th>
                <th scope="col" className="border-b border-line px-2 py-3 font-semibold">{t("Validation")}</th>
                <th scope="col" className="border-b border-line px-2 py-3 font-semibold">
                  <span className="sr-only">{t("Open")}</span>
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
                          {t("Run again of")} <span className="font-mono">{r.replay_of}</span>
                        </span>
                      )}
                    </th>
                    <td className={`${cell} md:whitespace-nowrap`}>{runDataLabel(r)}</td>
                    <td className={cell}>
                      <span className="md:hidden">{t("by ")}</span>
                      {r.run_by || "—"}
                    </td>
                    <td className={cell}>
                      <StatusChip status={r.status} />
                    </td>
                    <td className={`${cell} md:text-right`}>
                      {formatNumber(r.alerts_total ?? null)}
                      <span className="md:hidden">{t(" things to check")}</span>
                    </td>
                    <td className={`${cell} md:text-right`}>
                      <span className="md:hidden">{t("proof ")}</span>
                      {formatPct(r.completion_pct ?? null)}
                      {r.evidence_version ? <span className="block text-xs text-ink-muted max-md:inline"> v{r.evidence_version}</span> : null}
                    </td>
                    <td className={cell}>
                      <span className="flex flex-wrap gap-1">
                        {r.frozen === true && <Badge title={t("Official: Frozen")}>{t("Locked")}</Badge>}
                        {r.evaluated === true && <Badge title={t("Official: Evaluated")}>{t("Compared")}</Badge>}
                        {r.frozen !== true && r.evaluated !== true && <span className="text-ink-muted max-md:hidden">—</span>}
                      </span>
                    </td>
                    <td className={`${cell} max-md:w-full`}>
                      <span className="flex flex-wrap gap-2 md:flex-nowrap md:justify-end">
                        <button
                          type="button"
                          className="btn-secondary min-h-[44px] whitespace-nowrap px-3 py-2 text-sm"
                          onClick={() => open(r, "/")}
                          aria-label={t("Open the check of {when}", { when: formatWhen(r.started_at) })}
                        >
                          {t("Open")}
                        </button>
                        <button
                          type="button"
                          className="btn-secondary min-h-[44px] whitespace-nowrap px-3 py-2 text-sm"
                          onClick={() => open(r, "/proof")}
                          aria-label={t("Proof folder of the check of {when}", { when: formatWhen(r.started_at) })}
                        >
                          {t("Proof folder")}
                        </button>
                      </span>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
          <p className="m-0 px-2.5 py-3 text-[13px] text-ink-muted">
            {tn(rows.length, "{n} check. The highlighted row is the check you are working on.", "{n} checks. The highlighted row is the check you are working on.")}{" "}
            <span className="auditor">{t("Official: {term}", { term: official("term", "runs") })}</span>
          </p>
        </div>
      )}
    </>
  );
}
