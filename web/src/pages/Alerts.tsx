import { LoadNote } from "../components/LoadNote";
import { useEffect, useMemo, useRef, useState, type KeyboardEvent, type ReactNode } from "react";
import { Link, useLocation, useNavigate, useParams, useSearchParams } from "react-router-dom";
import { PageHeader } from "../components/PageHeader";
import { ErrorBox, Loading } from "../components/States";
import { CountChip, DecisionChip, ImportanceChip } from "../components/Chips";
import { Reminders } from "../components/Reminders";
import { RunSwitcher } from "../components/RunSwitcher";
import { AlertDetail, alertPath } from "../components/AlertDetail";
import { ApiError, alertsCsvUrl, listAlerts, type AlertFilters, type AlertsAnswer } from "../lib/api";
import { useRuns } from "../lib/state";
import { DECISIONS, PROFILE_COUNTRIES } from "../lib/words";
import { useT } from "../lib/i18n";

const FILTER_KEYS = ["q", "country", "period_from", "period_to", "severity", "method", "status", "reason", "series"] as const;
const PAGE = 25;

/** Read the alert ID from the address (it may contain "/" once decoded, D-043). */
export function useAlertIdParam(): string | null {
  const params = useParams();
  const raw = params["*"] ?? params.alertId ?? "";
  if (!raw) return null;
  try {
    return decodeURIComponent(raw);
  } catch {
    return raw;
  }
}

function strArray(v: unknown): string[] {
  return Array.isArray(v) ? v.map((x) => (typeof x === "object" && x ? String((x as Record<string, unknown>).code ?? (x as Record<string, unknown>).value ?? (x as Record<string, unknown>).key ?? "") : String(x))).filter(Boolean) : [];
}

const selectCls =
  "min-h-[44px] w-full rounded-[10px] border border-field bg-card px-2.5 py-2 text-sm font-normal text-ink";
const fieldCls = "flex min-w-0 flex-col gap-1 text-xs font-semibold text-info";

export default function Alerts() {
  const { selected, selectedDetail, loading: runsLoading, error: runsError, reload } = useRuns();
  const [params, setParams] = useSearchParams();
  const navigate = useNavigate();
  const location = useLocation();
  const alertId = useAlertIdParam();
  const { t, tn, tr, label, entries, runDataLabel, fmt } = useT();
  const formatNumber = fmt.number;

  const filters: AlertFilters = useMemo(() => {
    const f: AlertFilters = {};
    for (const k of FILTER_KEYS) {
      const v = params.get(k);
      if (v) f[k] = v;
    }
    return f;
  }, [params]);

  // search box: typed text, sent to the address after a short pause
  const [q, setQ] = useState(filters.q ?? "");
  useEffect(() => setQ(filters.q ?? ""), [filters.q]);
  useEffect(() => {
    if ((filters.q ?? "") === q) return;
    const t = window.setTimeout(() => setFilter("q", q), 300);
    return () => window.clearTimeout(t);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [q]);

  const [data, setData] = useState<AlertsAnswer | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const [shown, setShown] = useState(PAGE);
  const [periods, setPeriods] = useState<string[]>([]);
  const [tick, setTick] = useState(0);
  const runId = selected?.run_id;

  useEffect(() => {
    if (!runId) return;
    const ctrl = new AbortController();
    setLoading(true);
    setError(null);
    listAlerts(runId, filters, ctrl.signal)
      .then((d) => {
        setData(d);
        setShown(PAGE);
        const fromFacets = strArray(d.facets?.periods);
        const seen = fromFacets.length ? fromFacets : d.alerts.map((a) => a.period).filter((p) => /^\d{4}-Q\d$/.test(p));
        setPeriods((old) => Array.from(new Set([...old, ...seen])).sort());
      })
      .catch((e) => {
        if ((e as Error)?.name === "AbortError") return;
        setError(e instanceof ApiError ? e.message : t("The list of alerts could not be loaded."));
      })
      .finally(() => {
        if (!ctrl.signal.aborted) setLoading(false);
      });
    return () => ctrl.abort();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [runId, filters, tick]);

  // a different check: forget the quarters seen before
  const lastRun = useRef(runId);
  useEffect(() => {
    if (lastRun.current !== runId) {
      const hadRun = !!lastRun.current;
      lastRun.current = runId;
      setPeriods([]);
      // only when the user switched from one check to another (not on first load)
      if (hadRun && alertId) navigate(`/alerts${location.search}`, { replace: true });
    }
  }, [runId, alertId, navigate, location.search]);

  function setFilter(key: (typeof FILTER_KEYS)[number], value: string) {
    const next = new URLSearchParams(params);
    if (value) next.set(key, value);
    else next.delete(key);
    setParams(next, { replace: true });
  }
  function clearFilters() {
    setQ("");
    setParams(new URLSearchParams(), { replace: true });
  }

  const rows = data?.alerts ?? [];
  const selectedId = alertId ?? rows[0]?.alert_id ?? null;
  const search = location.search;

  function openRow(id: string) {
    navigate(alertPath(id, search));
  }
  function onRowKey(e: KeyboardEvent<HTMLTableRowElement>, id: string, index: number) {
    if (e.key === "Enter" || e.key === " ") {
      e.preventDefault();
      openRow(id);
    } else if (e.key === "ArrowDown" || e.key === "ArrowUp") {
      e.preventDefault();
      const all = Array.from(document.querySelectorAll<HTMLTableRowElement>("tr[data-alert-row]"));
      all[Math.max(0, Math.min(all.length - 1, index + (e.key === "ArrowDown" ? 1 : -1)))]?.focus();
    }
  }

  /* ---------------------------------------------------------- empty states */
  if (runsLoading && !selected)
    return (
      <>
        <Header />
        <div className="panel">
          <Loading text={t("Loading your checks…")} />
        </div>
      </>
    );
  if (runsError)
    return (
      <>
        <Header />
        <ErrorBox message={runsError} onRetry={reload} />
      </>
    );
  if (!selected)
    return (
      <>
        <Header />
        <section className="panel flex flex-col items-start gap-3">
          <h2 className="m-0 text-2xl font-extrabold">{t("No check yet")}</h2>
          <p className="m-0 text-[15px] text-ink-muted">{t("Start one first: AEGIS will then list here the numbers that look unusual.")}</p>
          <Link to="/" className="btn-primary">
            {t("Start a check →")}
          </Link>
        </section>
      </>
    );

  const counts = data?.counts;
  const total = data?.total ?? selectedDetail?.counts?.alerts_total ?? null;
  const decided = counts?.decided ?? selectedDetail?.counts?.alerts_decided ?? 0;
  const groups = selectedDetail?.counts?.groups_total;
  const bySev = counts?.by_severity ?? selectedDetail?.counts?.alerts_by_severity ?? {};
  const pct = total ? Math.round((decided / total) * 100) : 0;
  const datasetWords =
    selected.dataset === "reference"
      ? t("the original data")
      : selected.dataset === "test"
        ? t("the validation data")
        : selected.dataset === "imported"
          ? runDataLabel(selected).replace(/^Your file/, "your file").replace(/^Votre fichier/, "votre fichier")
          : t("this check");
  const methodOptions = strArray(data?.facets?.methods).length
    ? strArray(data?.facets?.methods)
    : Object.keys(selectedDetail?.counts?.alerts_by_method ?? {}).length
      ? Object.keys(selectedDetail?.counts?.alerts_by_method ?? {}).sort()
      : entries("method").map((m) => m.code).filter((c) => c !== "EV" && c !== "M5");
  const countryOptions = strArray(data?.facets?.countries).length ? strArray(data?.facets?.countries) : [...PROFILE_COUNTRIES];
  const anyFilter = FILTER_KEYS.some((k) => !!filters[k]);

  return (
    <>
      <Header
        purpose={
          typeof total === "number"
            ? typeof groups === "number"
              ? tn(total, "AEGIS found {n} alert on {groups} numbers in {data}. The most important are at the top. Pick one to see why it was flagged.", "AEGIS found {n} alerts on {groups} numbers in {data}. The most important are at the top. Pick one to see why it was flagged.", { groups: formatNumber(groups), data: datasetWords })
              : tn(total, "AEGIS found {n} alert in {data}. The most important are at the top. Pick one to see why it was flagged.", "AEGIS found {n} alerts in {data}. The most important are at the top. Pick one to see why it was flagged.", { data: datasetWords })
            : undefined
        }
        aside={
          typeof total === "number" && total > 0 ? (
            <div className="flex min-w-[240px] flex-col gap-1.5">
              <span className="text-[13px] text-info">
                {tr("{count} decided", {
                  count: <b className="text-ink">{t("{a} of {b}", { a: formatNumber(decided), b: formatNumber(total) })}</b>,
                })}
              </span>
              <span
                className="block h-2 rounded bg-line"
                role="progressbar"
                aria-valuemin={0}
                aria-valuemax={total}
                aria-valuenow={decided}
                aria-label={t("Alerts decided")}
              >
                <span className="block h-2 rounded bg-done" style={{ width: `${Math.max(pct, decided > 0 ? 2 : 0)}%` }} />
              </span>
            </div>
          ) : undefined
        }
      />

      <div className="flex flex-wrap items-end justify-between gap-4">
        <div className="flex flex-wrap items-center gap-4">
          <CountChip severity="High" count={bySev.High ?? 0} />
          <CountChip severity="Medium" count={bySev.Medium ?? 0} />
          <CountChip severity="Low" count={bySev.Low ?? 0} />
        </div>
        <div className="w-full max-w-[420px]">
          <RunSwitcher />
        </div>
      </div>

      <Reminders runId={selected.run_id} rows={data?.alerts} refreshKey={data?.counts?.decided ?? 0} />

      <LoadNote runId={selected.run_id} dataset={selected.dataset} />

      {/* filter bar (synced with the page address) */}
      <form
        className="card grid grid-cols-[repeat(auto-fill,minmax(150px,1fr))] items-end gap-3 rounded-panel p-4"
        role="search"
        aria-label={t("Filter the alerts")}
        onSubmit={(e) => {
          e.preventDefault();
          setFilter("q", q);
        }}
      >
        <label className={`${fieldCls} sm:col-span-2`}>
          {t("Search")}
          <input
            type="search"
            value={q}
            onChange={(e) => setQ(e.target.value)}
            placeholder={t("Country, series or quarter")}
            className="min-h-[44px] rounded-[10px] border border-field px-3 py-2.5 text-sm font-normal text-ink"
          />
        </label>
        <label className={fieldCls}>
          {t("Country")}
          <select className={selectCls} value={filters.country ?? ""} onChange={(e) => setFilter("country", e.target.value)}>
            <option value="">{t("All countries")}</option>
            {countryOptions.map((c) => (
              <option key={c} value={c}>
                {label("country", c)}
              </option>
            ))}
          </select>
        </label>
        <label className={fieldCls}>
          {t("From quarter")}
          <select className={selectCls} value={filters.period_from ?? ""} onChange={(e) => setFilter("period_from", e.target.value)}>
            <option value="">{t("First")}</option>
            {periods.map((p) => (
              <option key={p} value={p}>
                {p}
              </option>
            ))}
          </select>
        </label>
        <label className={fieldCls}>
          {t("To quarter")}
          <select className={selectCls} value={filters.period_to ?? ""} onChange={(e) => setFilter("period_to", e.target.value)}>
            <option value="">{t("Last")}</option>
            {periods.map((p) => (
              <option key={p} value={p}>
                {p}
              </option>
            ))}
          </select>
        </label>
        <label className={fieldCls}>
          {t("How important")}
          <select className={selectCls} value={filters.severity ?? ""} onChange={(e) => setFilter("severity", e.target.value)}>
            <option value="">{t("All")}</option>
            {entries("importance").map((s) => (
              <option key={s.code} value={s.code}>
                {s.label}
              </option>
            ))}
          </select>
        </label>
        <label className={fieldCls}>
          {t("Found by")}
          <select className={selectCls} value={filters.method ?? ""} onChange={(e) => setFilter("method", e.target.value)}>
            <option value="">{t("Any way")}</option>
            {methodOptions.map((m) => (
              <option key={m} value={m}>
                {label("method", m)}
              </option>
            ))}
          </select>
        </label>
        <label className={fieldCls}>
          {t("Your decision")}
          <select className={selectCls} value={filters.status ?? ""} onChange={(e) => setFilter("status", e.target.value)}>
            <option value="">{t("All")}</option>
            {["New", ...DECISIONS].map((s) => (
              <option key={s} value={s}>
                {label("status", s)}
              </option>
            ))}
          </select>
        </label>
        {anyFilter && (
          <button type="button" onClick={clearFilters} className="btn-secondary min-h-[44px] w-full px-4 py-2 text-sm">
            {t("Clear filters")}
          </button>
        )}
      </form>

      {error && <ErrorBox message={error} onRetry={() => setTick((t) => t + 1)} />}

      {!error && data && data.total === 0 && (
        <section className="panel flex flex-col gap-2">
          <h2 className="m-0 text-2xl font-extrabold">{t("Nothing unusual found")}</h2>
          <p className="m-0 text-[15px] text-ink-muted">{t("AEGIS did not flag any number in this check, so there is nothing to decide.")}</p>
        </section>
      )}

      {!error && (!data || data.total > 0) && (
        <div className="flex flex-wrap items-start gap-5">
          <div className="card min-w-0 flex-[3_1_480px] overflow-x-auto rounded-panel p-2" aria-busy={loading}>
            {!data ? (
              <div className="p-4">
                <Loading text={t("Loading the alerts…")} />
              </div>
            ) : rows.length === 0 ? (
              <div className="flex flex-col items-start gap-3 p-5">
                <p className="m-0 text-[15px]">{t("No alert matches these filters.")}</p>
                <button type="button" onClick={clearFilters} className="btn-secondary">
                  {t("Clear filters")}
                </button>
              </div>
            ) : (
              <>
                <table className="w-full border-collapse text-sm max-sm:block sm:min-w-[460px]">
                  <caption className="sr-only">
                    {t("Alerts of the selected check, most important first. Press Enter on a row to see it on the right.")}
                  </caption>
                  <thead className="max-sm:sr-only">
                    <tr className="text-left text-xs text-ink-muted">
                      <th scope="col" className="w-[5%] border-b border-line px-2 py-3 font-semibold">#</th>
                      <th scope="col" className="w-[16%] border-b border-line px-2 py-3 font-semibold">{t("Importance")}</th>
                      <th scope="col" className="w-[27%] border-b border-line px-2 py-3 font-semibold">{t("Where")}</th>
                      <th scope="col" className="w-[26%] border-b border-line px-2 py-3 font-semibold">{t("Why it was flagged")}</th>
                      <th scope="col" className="w-[8%] border-b border-line px-2 py-3 text-center font-semibold" title={t("How many ways AEGIS found this number unusual")}>
                        {t("Ways")}
                      </th>
                      <th scope="col" className="w-[18%] border-b border-line px-2 py-3 font-semibold">{t("Your decision")}</th>
                    </tr>
                  </thead>
                  <tbody className="max-sm:block">
                    {rows.slice(0, shown).map((r, i) => {
                      const on = r.alert_id === selectedId;
                      const ways = r.methods?.length || 1;
                      const cell = `sm:border-b sm:border-chip sm:px-2 sm:py-3 ${on ? "bg-chip" : ""}`;
                      return (
                        <tr
                          key={r.alert_id}
                          data-alert-row
                          tabIndex={0}
                          aria-current={on ? "true" : undefined}
                          onClick={() => openRow(r.alert_id)}
                          onKeyDown={(e) => onRowKey(e, r.alert_id, i)}
                          className={`cursor-pointer hover:bg-page focus-visible:outline-[3px] max-sm:grid max-sm:grid-cols-[minmax(0,1fr)_auto] max-sm:items-center max-sm:gap-x-3 max-sm:gap-y-2 max-sm:border-b max-sm:border-chip max-sm:px-3 max-sm:py-3 ${on ? "bg-chip" : ""}`}
                        >
                          <td className={`${cell} font-semibold text-ink-muted max-sm:hidden`}>{r.rank ?? "—"}</td>
                          <td className={`${cell} max-sm:col-start-2 max-sm:row-start-1 max-sm:justify-self-end`}>
                            <ImportanceChip severity={r.severity} />
                          </td>
                          <th scope="row" className={`${cell} text-left font-semibold max-sm:col-start-1 max-sm:row-start-1`}>
                            {label("country", r.country)} · {label("series", r.series)}
                            <div className="text-xs font-normal text-ink-muted">{r.period}</div>
                          </th>
                          <td className={`${cell} max-sm:col-start-1 max-sm:row-start-2`}>
                            {label("reason", r.reason_code)}
                            {ways > 1 && <span className="block text-xs text-ink-muted sm:hidden">{tn(ways, "Found in {n} way", "Found in {n} ways")}</span>}
                          </td>
                          <td className={`${cell} text-center font-semibold max-sm:hidden`}>{ways}</td>
                          <td className={`${cell} max-sm:col-start-2 max-sm:row-start-2 max-sm:justify-self-end`}>
                            <DecisionChip status={r.review_status} wrap />
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
                <div className="flex flex-wrap items-center gap-x-3 gap-y-2 px-2.5 py-3.5 text-[13px] text-ink-muted">
                  <span>
                    {t("Showing {shown} of {total}", { shown: formatNumber(Math.min(shown, rows.length)), total: formatNumber(rows.length) })}
                    {data.filtered !== data.total ? t(" (filtered from {total})", { total: formatNumber(data.total) }) : ""}
                  </span>
                  {shown < rows.length && (
                    <button
                      type="button"
                      onClick={() => setShown((s) => s + PAGE)}
                      className="min-h-[44px] cursor-pointer rounded-lg border-0 bg-transparent px-1 text-[13px] text-ink underline underline-offset-[3px] hover:text-accent"
                    >
                      {t("Show more")}
                    </button>
                  )}
                  <a href={alertsCsvUrl(selected.run_id, filters)} download className="btn-secondary ml-auto min-h-[44px] px-4 py-2 text-sm">
                    {t("Download this list (CSV)")}
                  </a>
                </div>
              </>
            )}
          </div>

          <div className="min-w-0 flex-[2_1_320px]">
            {selectedId && (data as (AlertsAnswer & { run_id?: string }) | null)?.run_id !== undefined &&
            (data as AlertsAnswer & { run_id?: string }).run_id !== selected.run_id ? (
              <aside className="panel" aria-label={t("Selected alert")} aria-busy="true">
                <Loading text={t("Loading this alert…")} />
              </aside>
            ) : selectedId ? (
              <AlertDetail runId={selected.run_id} alertId={selectedId} search={search} />
            ) : (
              data && (
                <aside className="panel text-[15px] text-ink-muted" aria-label={t("Selected alert")}>
                  {t("Pick an alert in the list to see why it was flagged.")}
                </aside>
              )
            )}
          </div>
        </div>
      )}
    </>
  );
}

function Header({ purpose, aside }: { purpose?: string; aside?: ReactNode }) {
  const { t, screen, text } = useT();
  return (
    <PageHeader
      step={2}
      title={screen("alerts")}
      purpose={purpose ?? t("The unusual numbers AEGIS found, with the most important at the top. Pick one to see why it was flagged.")}
      note={text("alertNote")}
      aside={aside}
    />
  );
}
