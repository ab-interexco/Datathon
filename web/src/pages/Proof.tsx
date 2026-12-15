import { LockMark, useEditGate } from "../lib/session";
import { useEffect, useRef, useState, type FormEvent } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { PageHeader } from "../components/PageHeader";
import { ErrorBox, Loading } from "../components/States";
import { RunSwitcher } from "../components/RunSwitcher";
import { StepProgress } from "../components/StepProgress";
import {
  ApiError,
  evidenceZipUrl,
  getEvidence,
  getJob,
  runFileUrl,
  startReplay,
  verifyEvidence,
  type EvidenceAnswer,
  type JobState,
  type ReplayResult,
  type VerifyAnswer,
} from "../lib/api";
import { useRuns } from "../lib/state";
import { label, official, TEXT, runDataLabel } from "../lib/words";
import { formatNumber, formatPct, formatWhen } from "../lib/format";

const NAME_KEY = "aegis.reviewerId";
const POLL_MS = 1000;

function defaultName(): string {
  try {
    return window.localStorage.getItem(NAME_KEY) ?? window.localStorage.getItem("aegis.runBy")?.replace(/^"|"$/g, "") ?? "";
  } catch {
    return "";
  }
}

const fmtDiff = (v: number | null | undefined) =>
  typeof v === "number" ? (v === 0 ? "0" : Math.abs(v) < 1e-3 ? v.toExponential(1) : String(v)) : "—";
const fmtTol = (v: number | null | undefined) => (typeof v === "number" ? String(v) : "—");

/* --------------------------------------------------------------- the ring */
function Ring({ pct, complete }: { pct: number | null | undefined; complete: boolean }) {
  const r = 70;
  const c = 2 * Math.PI * r;
  const p = typeof pct === "number" ? Math.max(0, Math.min(100, pct)) : 0;
  const color = complete ? "#067647" : "#C8102E";
  const track = complete ? "#E7F6EE" : "#FDECEC";
  return (
    <svg width="170" height="170" viewBox="0 0 170 170" role="img" aria-label={`Proof folder ${formatPct(pct)} complete`}>
      <circle cx="85" cy="85" r={r} fill="none" stroke={track} strokeWidth="16" />
      <circle
        cx="85"
        cy="85"
        r={r}
        fill="none"
        stroke={color}
        strokeWidth="16"
        strokeLinecap="round"
        strokeDasharray={`${(p / 100) * c} ${c}`}
        transform="rotate(-90 85 85)"
      />
      <text x="85" y="95" fontFamily="Manrope, sans-serif" fontSize="34" fontWeight="800" fill={color} textAnchor="middle">
        {formatPct(pct)}
      </text>
    </svg>
  );
}

/* ---------------------------------------------------- check nothing changed */
function VerifyCard({ runId, version }: { runId: string; version: number }) {
  const [busy, setBusy] = useState(false);
  const [res, setRes] = useState<VerifyAnswer | null>(null);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    setRes(null);
    setError(null);
  }, [runId, version]);

  async function run() {
    setBusy(true);
    setError(null);
    try {
      setRes(await verifyEvidence(runId, version));
    } catch (e) {
      setError(e instanceof ApiError ? e.message : TEXT.genericError);
    } finally {
      setBusy(false);
    }
  }
  const allowed = (res?.appended?.length ?? 0) + (res?.extra?.length ?? 0);
  return (
    <section className="panel flex flex-col gap-3 p-6" aria-labelledby="verify-title">
      <h2 id="verify-title" className="m-0 text-[22px] font-extrabold">
        Check nothing was changed
      </h2>
      <p className="m-0 text-sm leading-normal text-ink-muted">
        AEGIS recalculates the fingerprint of every file and compares it with the list saved at the end of the check.
      </p>
      <button type="button" onClick={run} disabled={busy} className="btn-primary self-start px-5 text-[15px] disabled:opacity-60">
        {busy ? "Checking the files…" : "Check the files"}
      </button>
      <div aria-live="polite" className="flex flex-col gap-2">
        {error && <ErrorBox message={error} />}
        {res && res.intact && (
          <span className="rounded-[10px] bg-done-bg px-3.5 py-2.5 text-sm font-semibold text-done">
            ✓ Every file matches its fingerprint ({formatNumber(res.ok)} of {formatNumber(res.checked)} files unchanged)
          </span>
        )}
        {res && !res.intact && (
          <div className="flex flex-col gap-1.5 rounded-[10px] bg-accent-soft px-3.5 py-2.5 text-sm text-ink" role="alert">
            <b className="text-accent">
              ✗ Some files no longer match their fingerprint. Do not use this folder: AEGIS must make a new version.
            </b>
            {res.changed.length > 0 && (
              <span>
                Changed: <span className="mono break-all">{res.changed.join(", ")}</span>
              </span>
            )}
            {res.missing.length > 0 && (
              <span>
                Missing: <span className="mono break-all">{res.missing.join(", ")}</span>
              </span>
            )}
          </div>
        )}
        {res && allowed > 0 && (
          <span className="text-xs text-ink-muted">
            {formatNumber(allowed)} file{allowed === 1 ? "" : "s"} only grew or were added after this version (allowed, e.g. new
            decisions or a run-again comparison).
          </span>
        )}
        {res?.message && <span className="auditor">{res.message}</span>}
      </div>
      <span className="auditor">Official: {official("term", "verify")} · fingerprint = {official("term", "hash")}</span>
    </section>
  );
}

/* ------------------------------------------------- run it again and compare */
function ReplayCard({ runId, onDone }: { runId: string; onDone: (replayRunId: string | null) => void }) {
  const { guard } = useEditGate();
  const { selectedDetail, selectRun } = useRuns();
  const navigate = useNavigate();
  const [name, setName] = useState(defaultName);
  const [nameError, setNameError] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [jobId, setJobId] = useState<string | null>(null);
  const [job, setJob] = useState<JobState | null>(null);
  const [result, setResult] = useState<{ status: string; result: ReplayResult | null; message: string | null } | null>(null);
  const started = useRef<number>(0);
  const [, setNow] = useState(0);
  const onDoneRef = useRef(onDone);
  onDoneRef.current = onDone;

  useEffect(() => {
    setResult(null);
    setError(null);
  }, [runId]);

  useEffect(() => {
    if (!jobId) return;
    let stop = false;
    let timer: number | undefined;
    let failures = 0;
    const tick = async () => {
      try {
        const j = await getJob(jobId);
        if (stop) return;
        failures = 0;
        setJob(j);
        setNow(Date.now());
        const st = String(j.status ?? "").toUpperCase();
        if (st && st !== "RUNNING" && st !== "QUEUED") {
          setResult({ status: st, result: (j.result as ReplayResult) ?? null, message: (j.message as string) ?? null });
          setJobId(null);
          onDoneRef.current((j.result as ReplayResult | null)?.replay_run_id ?? j.run_id ?? null);
          return;
        }
      } catch (e) {
        failures += 1;
        if (failures >= 5 || (e instanceof ApiError && e.status === 404)) {
          setError(e instanceof ApiError ? e.message : TEXT.serverDown);
          setJobId(null);
          return;
        }
      }
      if (!stop) timer = window.setTimeout(tick, POLL_MS);
    };
    void tick();
    return () => {
      stop = true;
      if (timer) window.clearTimeout(timer);
    };
  }, [jobId]);

  async function submit(e: FormEvent) {
    e.preventDefault();
    if (guard()) return;
    setError(null);
    setNameError(null);
    setResult(null);
    if (!name.trim()) {
      setNameError("Please type your name or ID.");
      return;
    }
    try {
      const ans = await startReplay(runId, name.trim());
      started.current = Date.now();
      setJob(null);
      setJobId(ans.job_id);
    } catch (err) {
      if (err instanceof ApiError) {
        if (err.fields.run_by) setNameError(err.fields.run_by);
        else setError(err.message);
      } else setError(TEXT.genericError);
    }
  }

  const running = !!jobId;
  const r = result?.result;
  const last = selectedDetail?.run_id === runId ? selectedDetail?.replays?.last : null;
  const openReplay = (id: string) => {
    selectRun(id);
    navigate("/");
  };

  return (
    <section className="panel flex flex-col gap-3 p-6" aria-labelledby="replay-title">
      <h2 id="replay-title" className="m-0 text-[22px] font-extrabold">
        Run it again and compare
      </h2>
      <p className="m-0 text-sm leading-normal text-ink-muted">
        AEGIS runs the same check again with the saved file and settings, then compares the results. This adds a check to All
        past checks.
      </p>
      <form onSubmit={submit} noValidate className="flex flex-wrap items-start gap-3">
        <div className="flex min-w-0 flex-[1_1_180px] flex-col gap-1">
          <label htmlFor="replay-by" className="text-sm font-semibold">
            Your name or ID
          </label>
          <input
            id="replay-by"
            value={name}
            onChange={(e) => setName(e.target.value)}
            disabled={running}
            aria-invalid={nameError ? true : undefined}
            aria-describedby={nameError ? "replay-by-error" : undefined}
            className={`min-h-[44px] rounded-[10px] border px-3 py-2.5 text-base disabled:bg-page ${nameError ? "border-accent" : "border-field"}`}
          />
          {nameError && (
            <span id="replay-by-error" role="alert" className="text-[13px] font-semibold text-accent">
              {nameError}
            </span>
          )}
        </div>
        <div className="pt-[25px]">
          <button type="submit" disabled={running} className="btn-primary px-5 text-[15px] disabled:opacity-60">
            {running ? "Running it again…" : (
              <>
                <LockMark />
                Run it again
              </>
            )}
          </button>
        </div>
      </form>

      {running && (
        <div className="flex flex-col gap-2" aria-busy="true">
          <span className="text-[13px] text-ink-muted">
            Running for {Math.max(0, Math.round((Date.now() - started.current) / 1000))} s
          </span>
          <StepProgress stages={job?.stages} icons />
        </div>
      )}
      <div aria-live="polite" className="flex flex-col gap-2">
        {error && <ErrorBox message={error} />}
        {result && result.status === "COMPLETED" && r && (
          <>
            {r.identical ? (
              <span className="rounded-[10px] bg-done-bg px-3.5 py-2.5 text-sm font-semibold text-done">
                ✓ Same results: {formatNumber(r.alerts_compared ?? r.alerts_original)} of {formatNumber(r.alerts_original)} alerts
                identical, biggest score difference {fmtDiff(r.max_score_diff)} (limit {fmtTol(r.tolerance)})
              </span>
            ) : (
              <div className="flex flex-col gap-1 rounded-[10px] bg-accent-soft px-3.5 py-2.5 text-sm" role="alert">
                <b className="text-accent">✗ The results are not the same.</b>
                {r.message && <span>{r.message}</span>}
                {(r.only_in_original?.length ?? 0) > 0 && <span>Only in the first check: {r.only_in_original!.length} alerts</span>}
                {(r.only_in_replay?.length ?? 0) > 0 && <span>Only in the new check: {r.only_in_replay!.length} alerts</span>}
              </div>
            )}
            {r.replay_run_id && (
              <button
                type="button"
                onClick={() => openReplay(r.replay_run_id!)}
                className="min-h-[44px] cursor-pointer self-start border-0 bg-transparent p-0 text-left text-sm font-semibold text-ink underline underline-offset-[3px] hover:text-accent"
              >
                Open the new check →
              </button>
            )}
            {r.message && r.identical && <span className="auditor">{r.message}</span>}
          </>
        )}
        {result && result.status !== "COMPLETED" && (
          <div className="rounded-[10px] bg-accent-soft px-3.5 py-2.5 text-sm" role="alert">
            <b className="text-accent">
              {result.status === "REFUSED" ? "AEGIS could not run this check again." : "Running it again stopped before the end."}
            </b>{" "}
            {result.message}
          </div>
        )}
        {!result && !running && last && (
          <span className={`text-[13px] ${last.identical ? "text-done" : "text-accent"}`}>
            Last time ({formatWhen(last.replayed_at)}): {last.identical ? "same results" : "different results"}, biggest score
            difference {fmtDiff(last.max_score_diff)} (limit {fmtTol(last.tolerance)}).
          </span>
        )}
      </div>
      <span className="auditor">Official: {official("term", "replay")}</span>
    </section>
  );
}

/* --------------------------------------------------------------------- page */
export default function Proof() {
  const { selected, loading: runsLoading, error: runsError, reload, refreshSelected } = useRuns();
  const [params, setParams] = useSearchParams();
  const vParam = Number(params.get("version")) || null;
  const [ev, setEv] = useState<EvidenceAnswer | null>(null);
  const [fileQ, setFileQ] = useState("");
  const [error, setError] = useState<{ status: number; message: string } | null>(null);
  const [tick, setTick] = useState(0);
  const runId = selected?.run_id;

  useEffect(() => {
    if (!runId) return;
    const ctrl = new AbortController();
    setError(null);
    getEvidence(runId, vParam, ctrl.signal)
      .then(setEv)
      .catch((e) => {
        if ((e as Error)?.name === "AbortError") return;
        setError({ status: e instanceof ApiError ? e.status : 0, message: e instanceof ApiError ? e.message : TEXT.genericError });
      });
    return () => ctrl.abort();
  }, [runId, vParam, tick]);

  // a different check: back to its latest version
  const lastRun = useRef(runId);
  useEffect(() => {
    if (lastRun.current && lastRun.current !== runId && params.get("version")) setParams(new URLSearchParams(), { replace: true });
    lastRun.current = runId;
  }, [runId, params, setParams]);

  const header = (
    <PageHeader
      step={4}
      title="Proof folder"
      purpose={
        <>
          Everything AEGIS did is saved here, so anyone can check it later or run it again.
          {selected && (
            <>
              {" "}
              {runDataLabel(selected)} · {formatWhen(selected.started_at)} ·{" "}
              <span className="font-mono text-[13px]">{selected.run_id}</span>
            </>
          )}
        </>
      }
    />
  );

  if (runsLoading && !selected)
    return (
      <>
        {header}
        <div className="panel">
          <Loading />
        </div>
      </>
    );
  if (runsError)
    return (
      <>
        {header}
        <ErrorBox message={runsError} onRetry={reload} />
      </>
    );
  if (!selected)
    return (
      <>
        {header}
        <section className="panel flex flex-col items-start gap-3">
          <h2 className="m-0 text-2xl font-extrabold">No check yet</h2>
          <p className="m-0 text-[15px] text-ink-muted">Start a check first: AEGIS saves its proof folder at the end.</p>
          <Link to="/" className="btn-primary">
            Start a check →
          </Link>
        </section>
      </>
    );

  const current = ev && ev.run_id === runId ? ev : null;
  const switcher = (
    <div className="flex flex-wrap items-end justify-between gap-4">
      <div className="w-full max-w-[420px]">
        <RunSwitcher />
      </div>
      {current && current.versions.length > 0 && (
        <div className="flex flex-col gap-1">
          <label htmlFor="version" className="text-xs font-semibold text-info">
            Version of the proof folder
          </label>
          <select
            id="version"
            value={current.version}
            onChange={(e) => {
              const v = Number(e.target.value);
              const next = new URLSearchParams(params);
              if (v === (current.latest_version ?? Math.max(...current.versions))) next.delete("version");
              else next.set("version", String(v));
              setParams(next, { replace: true });
            }}
            className="min-h-[44px] rounded-[10px] border border-field bg-card px-3 py-2 text-sm"
          >
            {[...current.versions].sort((a, b) => b - a).map((v) => (
              <option key={v} value={v}>
                Version {v}
                {v === (current.latest_version ?? Math.max(...current.versions)) ? " (latest)" : ""}
              </option>
            ))}
          </select>
        </div>
      )}
    </div>
  );

  if (error && !current)
    return (
      <>
        {header}
        {switcher}
        {error.status === 404 ? (
          <section className="panel flex flex-col gap-2">
            <h2 className="m-0 text-2xl font-extrabold">No proof folder yet</h2>
            <p className="m-0 text-[15px] text-ink-muted">{error.message}</p>
          </section>
        ) : (
          <ErrorBox message={error.message} onRetry={() => setTick((t) => t + 1)} />
        )}
      </>
    );
  if (!current)
    return (
      <>
        {header}
        {switcher}
        <div className="panel">
          <Loading text="Opening the proof folder…" />
        </div>
      </>
    );

  const complete = current.status === "COMPLETE";
  const items = current.items ?? [];
  const missing = current.missing ?? [];
  const blockers = current.blockers ?? [];
  const files = current.manifest?.files ?? [];
  const fq = fileQ.trim().toLowerCase();
  const shownFiles = fq
    ? files.filter((f) => `${f.path} ${f.component ?? ""} ${f.sha256 ?? ""}`.toLowerCase().includes(fq))
    : files;

  return (
    <>
      {header}
      {switcher}
      {current.trigger && (
        <p className="m-0 -mt-3 text-[13px] text-ink-muted">
          Version {current.version} was made {current.trigger === "review" ? "when the review was closed" : "at the end of the check"}
          {current.created_at ? ` · ${formatWhen(current.created_at)}` : ""}. Earlier versions are kept unchanged.
        </p>
      )}

      <div className="flex flex-wrap items-stretch gap-5">
        <section className="panel flex flex-[1_1_300px] flex-col items-center gap-3 p-6 text-center" aria-labelledby="ring-title">
          <h2 id="ring-title" className="sr-only">
            How complete the proof folder is
          </h2>
          <Ring pct={current.completion_pct} complete={complete} />
          <span className={`rounded-full px-3.5 py-1.5 text-sm font-bold ${complete ? "bg-done-bg text-done" : "bg-accent-soft text-accent"}`}>
            {complete ? "Complete — nothing missing" : "Incomplete — something required is missing"}
          </span>
          <span className="text-[13px] leading-normal text-ink-muted">
            The bank asks for at least {formatPct(current.threshold ?? null)}. Missing input, settings, software versions or file list
            would block the folder, whatever the score.
          </span>
          {current.status_reason && <span className="auditor">{current.status_reason}</span>}
        </section>

        <section className="panel flex min-w-0 flex-[2_1_420px] flex-col gap-1.5 p-6" aria-labelledby="inside-title">
          <h2 id="inside-title" className="m-0 text-[22px] font-extrabold">
            What's inside
          </h2>
          <ul className="m-0 list-none p-0">
            {items.map((it) => {
              const na = !it.applicable;
              const ok = it.present;
              return (
                <li key={it.id} className="flex items-center gap-3 border-b border-chip py-3 last:border-b-0">
                  <span
                    className={`flex h-6 w-6 flex-none items-center justify-center rounded-full text-[13px] font-bold ${
                      na ? "bg-chip text-info" : ok ? "bg-done-bg text-done" : "bg-accent-soft text-accent"
                    }`}
                    aria-hidden="true"
                  >
                    {na ? "–" : ok ? "✓" : "✗"}
                  </span>
                  <span className="flex-1 text-[15px]">
                    {label("evidenceItem", it.id)}
                    <span className="sr-only">: {na ? "not needed yet" : ok ? "present" : "something missing"}</span>
                    {na && <span className="block text-xs text-ink-muted">Not needed yet{it.id === "review" ? ": no decision recorded" : ""}</span>}
                    {!na && !ok && typeof it.missing === "number" && (
                      <span className="block text-xs font-semibold text-accent">{it.missing} required item(s) missing</span>
                    )}
                  </span>
                  <span className="text-xs text-[#5C6370]">{official("evidenceItem", it.id)}</span>
                </li>
              );
            })}
          </ul>
        </section>
      </div>

      {(blockers.length > 0 || missing.length > 0) && (
        <section className="panel flex flex-col gap-3 border-l-4 border-l-accent p-6" role="alert" aria-labelledby="missing-title">
          <h2 id="missing-title" className="m-0 text-[22px] font-extrabold text-accent">
            What is missing
          </h2>
          {blockers.length > 0 && (
            <div className="flex flex-col gap-1">
              <b className="text-sm">These block the folder, whatever the score:</b>
              <ul className="m-0 pl-5 text-sm text-accent">
                {blockers.map((b, i) => (
                  <li key={i}>{typeof b === "string" ? b : String((b as Record<string, unknown>).item ?? (b as Record<string, unknown>).name ?? JSON.stringify(b))}</li>
                ))}
              </ul>
            </div>
          )}
          {missing.length > 0 && (
            <ul className="m-0 flex flex-col gap-1 pl-5 text-sm">
              {missing.map((m, i) => (
                <li key={i}>
                  <span className="font-semibold text-accent">{m.item}</span>
                  {m.reason ? <span className="text-ink-muted"> — {m.reason}</span> : null}
                </li>
              ))}
            </ul>
          )}
        </section>
      )}

      <div className="grid grid-cols-1 gap-5 lg:grid-cols-2">
        <VerifyCard runId={selected.run_id} version={current.version} />
        <ReplayCard
          runId={selected.run_id}
          onDone={() => {
            reload();
            refreshSelected();
          }}
        />
      </div>

      <div className="flex flex-wrap gap-3">
        {current.report_path && (
          <a href={runFileUrl(selected.run_id, current.report_path)} target="_blank" rel="noopener" className="btn-primary">
            Open the report
            <span className="sr-only"> (opens in a new tab)</span>
          </a>
        )}
        <a href={evidenceZipUrl(selected.run_id, current.version)} download className="btn-secondary">
          Download the proof folder
        </a>
        <a href={evidenceZipUrl(selected.run_id, current.version, true)} download className="btn-secondary">
          Download everything (with fingerprints list)
        </a>
      </div>

      <details className="card rounded-panel p-5 [&_summary]:cursor-pointer">
        <summary className="min-h-[44px] py-2.5 text-[15px] font-semibold">For auditors: controls, files and fingerprints</summary>
        <div className="mt-3 flex flex-col gap-5">
          <div className="overflow-x-auto">
            <table className="stack-sm w-full min-w-[560px] border-collapse text-sm">
              <caption className="pb-2 text-left text-xs text-ink-muted">Evidence controls of version {current.version}</caption>
              <thead>
                <tr className="text-left text-xs text-ink-muted">
                  <th scope="col" className="border-b border-line px-2 py-2">Control</th>
                  <th scope="col" className="border-b border-line px-2 py-2">In simple words</th>
                  <th scope="col" className="border-b border-line px-2 py-2">Result</th>
                  <th scope="col" className="border-b border-line px-2 py-2">Detail</th>
                </tr>
              </thead>
              <tbody>
                {Object.entries(current.controls ?? {}).map(([id, c]) => (
                  <tr key={id}>
                    <th scope="row" className="border-b border-chip px-2 py-2 text-left font-mono text-xs">{id}</th>
                    <td data-label="In simple words" className="border-b border-chip px-2 py-2">{label("control", id)}</td>
                    <td data-label="Result" className={`border-b border-chip px-2 py-2 font-semibold ${c.result === "PASS" ? "text-done" : c.result === "FAIL" ? "text-accent" : "text-info"}`}>
                      {c.plain ?? c.result} <span className="font-mono text-[11px] font-normal text-ink-muted">{c.result}</span>
                    </td>
                    <td data-label="Detail" className="border-b border-chip px-2 py-2 text-xs text-ink-muted">{c.detail}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <p className="m-0 text-xs text-ink-muted">
            Manifest: {formatNumber(current.manifest?.file_count ?? files.length)} files, fingerprints {current.manifest?.hash_algorithm?.toUpperCase() ?? "SHA256"}.
            Completeness {formatNumber(current.numerator)} of {formatNumber(current.denominator)} applicable items
            {typeof current.excluded_count === "number" ? `, ${formatNumber(current.excluded_count)} not applicable` : ""}. Checklist v
            {String(current.checklist_version ?? "—")} · run {selected.run_id} · evidence v{current.version}.
          </p>
          <div className="flex flex-col gap-1 sm:max-w-[420px]">
            <label htmlFor="file-search" className="text-sm font-semibold text-ink">
              Search a file
            </label>
            <input
              id="file-search"
              type="search"
              value={fileQ}
              onChange={(e) => setFileQ(e.target.value)}
              placeholder="Name, part or fingerprint"
              className="min-h-[44px] rounded-[10px] border border-field bg-card px-3 py-2.5 text-base"
            />
            <span className="text-xs text-ink-muted" aria-live="polite">
              {formatNumber(shownFiles.length)} of {formatNumber(files.length)} files
            </span>
          </div>
          <div className="overflow-x-auto">
            <table className="stack-sm w-full min-w-[640px] border-collapse text-xs text-ink-muted">
              <caption className="pb-2 text-left text-xs">Files listed in the manifest, with their fingerprints (SHA-256)</caption>
              <thead>
                <tr className="text-left">
                  <th scope="col" className="border-b border-line px-2 py-2">File</th>
                  <th scope="col" className="border-b border-line px-2 py-2">Part</th>
                  <th scope="col" className="border-b border-line px-2 py-2 text-right">Size (bytes)</th>
                  <th scope="col" className="border-b border-line px-2 py-2">Fingerprint</th>
                </tr>
              </thead>
              <tbody>
                {shownFiles.map((f) => (
                  <tr key={f.path}>
                    <td className="border-b border-chip px-2 py-1.5 font-mono text-ink">{f.path}</td>
                    <td data-label="Part" className="border-b border-chip px-2 py-1.5">{f.component}</td>
                    <td data-label="Size (bytes)" className="border-b border-chip px-2 py-1.5 text-right">{formatNumber(f.bytes)}</td>
                    <td data-label="Fingerprint" className="break-all border-b border-chip px-2 py-1.5 font-mono">{f.sha256}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      </details>
    </>
  );
}
