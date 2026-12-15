import { RecordedAs, useIdentity } from "../lib/identity";
import { LockMark, NeedsRole, useEditGate } from "../lib/session";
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
import { useT, type UiKey } from "../lib/i18n";
import { OriginalText, OriginalTextTag } from "../components/OriginalText";

const PLAIN_RESULT: Record<string, UiKey> = { Passed: "Passed", Failed: "Failed", Warning: "Warning", "Not run yet": "Not run yet" };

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
  const { t, fmt } = useT();
  const formatPct = fmt.pct;
  const r = 70;
  const c = 2 * Math.PI * r;
  const p = typeof pct === "number" ? Math.max(0, Math.min(100, pct)) : 0;
  const color = complete ? "#067647" : "#C8102E";
  const track = complete ? "#E7F6EE" : "#FDECEC";
  return (
    <svg width="170" height="170" viewBox="0 0 170 170" role="img" aria-label={t("Proof folder {pct} complete", { pct: formatPct(pct) })}>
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
  const { t, tn, official, text, fmt } = useT();
  const formatNumber = fmt.number;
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
      setError(e instanceof ApiError ? e.message : text("genericError"));
    } finally {
      setBusy(false);
    }
  }
  const allowed = (res?.appended?.length ?? 0) + (res?.extra?.length ?? 0);
  return (
    <section className="panel flex flex-col gap-3 p-6" aria-labelledby="verify-title">
      <h2 id="verify-title" className="m-0 text-[22px] font-extrabold">
        {t("Check nothing was changed")}
      </h2>
      <p className="m-0 text-sm leading-normal text-ink-muted">
        {t("AEGIS recalculates the fingerprint of every file and compares it with the list saved at the end of the check.")}
      </p>
      <button type="button" onClick={run} disabled={busy} className="btn-primary self-start px-5 text-[15px] disabled:opacity-60">
        {busy ? t("Checking the files…") : t("Check the files")}
      </button>
      <div aria-live="polite" className="flex flex-col gap-2">
        {error && <ErrorBox message={error} />}
        {res && res.intact && (
          <span className="rounded-[10px] bg-done-bg px-3.5 py-2.5 text-sm font-semibold text-done">
            {t("✓ Every file matches its fingerprint ({ok} of {checked} files unchanged)", { ok: formatNumber(res.ok), checked: formatNumber(res.checked) })}
          </span>
        )}
        {res && !res.intact && (
          <div className="flex flex-col gap-1.5 rounded-[10px] bg-accent-soft px-3.5 py-2.5 text-sm text-ink" role="alert">
            <b className="text-accent">
              {t("✗ Some files no longer match their fingerprint. Do not use this folder: AEGIS must make a new version.")}
            </b>
            {res.changed.length > 0 && (
              <span>
                {t("Changed:")} <span className="mono break-all">{res.changed.join(", ")}</span>
              </span>
            )}
            {res.missing.length > 0 && (
              <span>
                {t("Missing:")} <span className="mono break-all">{res.missing.join(", ")}</span>
              </span>
            )}
          </div>
        )}
        {res && allowed > 0 && (
          <span className="text-xs text-ink-muted">
            {tn(allowed, "{n} file only grew or was added after this version (allowed, e.g. new decisions or a run-again comparison).", "{n} files only grew or were added after this version (allowed, e.g. new decisions or a run-again comparison).")}
          </span>
        )}
        {res?.message && (
          <span className="auditor">
            <OriginalText>{res.message}</OriginalText>
          </span>
        )}
      </div>
      <span className="auditor">{t("Official: {verify} · fingerprint = {hash}", { verify: official("term", "verify"), hash: official("term", "hash") })}</span>
    </section>
  );
}

/* ------------------------------------------------- run it again and compare */
function ReplayCard({ runId, onDone }: { runId: string; onDone: (replayRunId: string | null) => void }) {
  const { guard, locked, why } = useEditGate("runs.replay");
  const { email } = useIdentity();
  const { selectedDetail, selectRun } = useRuns();
  const navigate = useNavigate();
  const { t, official, text, apiMsg, fmt } = useT();
  const formatNumber = fmt.number;
  const formatWhen = fmt.when;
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
          setError(e instanceof ApiError ? e.message : text("serverDown"));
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
    const who = (email ?? name).trim();
    if (!who) {
      setNameError(t("Please type your name or ID."));
      return;
    }
    try {
      const ans = await startReplay(runId, who);
      started.current = Date.now();
      setJob(null);
      setJobId(ans.job_id);
    } catch (err) {
      if (err instanceof ApiError) {
        if (err.fields.run_by) setNameError(err.fields.run_by);
        else setError(err.message);
      } else setError(text("genericError"));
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
        {t("Run it again and compare")}
      </h2>
      <p className="m-0 text-sm leading-normal text-ink-muted">
        {t("AEGIS runs the same check again with the saved file and settings, then compares the results. This adds a check to All past checks.")}
      </p>
      <form onSubmit={submit} noValidate className="flex flex-wrap items-start gap-3">
        {email ? (
          <div className="flex min-w-0 flex-[1_1_180px] flex-col gap-1 pt-[25px]">
            <RecordedAs email={email} />
            {nameError && (
              <span role="alert" className="text-[13px] font-semibold text-accent">
                {nameError}
              </span>
            )}
          </div>
        ) : (
        <div className="flex min-w-0 flex-[1_1_180px] flex-col gap-1">
          <label htmlFor="replay-by" className="text-sm font-semibold">
            {t("Your name or ID")}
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
        )}
        <div className="pt-[25px]">
          <button type="submit" disabled={running || locked} title={why || undefined} className="btn-primary px-5 text-[15px] disabled:cursor-not-allowed disabled:opacity-60">
            {running ? t("Running it again…") : (
              <>
                <LockMark perm="runs.replay" />
                {t("Run it again")}
              </>
            )}
          </button>
        </div>
      </form>
      <NeedsRole perm="runs.replay" />

      {running && (
        <div className="flex flex-col gap-2" aria-busy="true">
          <span className="text-[13px] text-ink-muted">
            {t("Running for {s} s", { s: Math.max(0, Math.round((Date.now() - started.current) / 1000)) })}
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
                {t("✓ Same results: {compared} of {total} alerts identical, biggest score difference {diff} (limit {tol})", {
                  compared: formatNumber(r.alerts_compared ?? r.alerts_original),
                  total: formatNumber(r.alerts_original),
                  diff: fmtDiff(r.max_score_diff),
                  tol: fmtTol(r.tolerance),
                })}
              </span>
            ) : (
              <div className="flex flex-col gap-1 rounded-[10px] bg-accent-soft px-3.5 py-2.5 text-sm" role="alert">
                <b className="text-accent">{t("✗ The results are not the same.")}</b>
                {r.message && <span>{apiMsg(r.message)}</span>}
                {(r.only_in_original?.length ?? 0) > 0 && <span>{t("Only in the first check: {n} alerts", { n: r.only_in_original!.length })}</span>}
                {(r.only_in_replay?.length ?? 0) > 0 && <span>{t("Only in the new check: {n} alerts", { n: r.only_in_replay!.length })}</span>}
              </div>
            )}
            {r.replay_run_id && (
              <button
                type="button"
                onClick={() => openReplay(r.replay_run_id!)}
                className="min-h-[44px] cursor-pointer self-start border-0 bg-transparent p-0 text-left text-sm font-semibold text-ink underline underline-offset-[3px] hover:text-accent"
              >
                {t("Open the new check →")}
              </button>
            )}
            {r.message && r.identical && (
              <span className="auditor">
                <OriginalText>{r.message}</OriginalText>
              </span>
            )}
          </>
        )}
        {result && result.status !== "COMPLETED" && (
          <div className="rounded-[10px] bg-accent-soft px-3.5 py-2.5 text-sm" role="alert">
            <b className="text-accent">
              {result.status === "REFUSED" ? t("AEGIS could not run this check again.") : t("Running it again stopped before the end.")}
            </b>{" "}
            {apiMsg(result.message)}
          </div>
        )}
        {!result && !running && last && (
          <span className={`text-[13px] ${last.identical ? "text-done" : "text-accent"}`}>
            {t(
              last.identical
                ? "Last time ({when}): same results, biggest score difference {diff} (limit {tol})."
                : "Last time ({when}): different results, biggest score difference {diff} (limit {tol}).",
              { when: formatWhen(last.replayed_at), diff: fmtDiff(last.max_score_diff), tol: fmtTol(last.tolerance) },
            )}
          </span>
        )}
      </div>
      <span className="auditor">{t("Official: {term}", { term: official("term", "replay") })}</span>
    </section>
  );
}

/* --------------------------------------------------------------------- page */
export default function Proof() {
  const { t, label, official, text, runDataLabel, screen, fmt } = useT();
  const formatNumber = fmt.number;
  const formatPct = fmt.pct;
  const formatWhen = fmt.when;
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
        setError({ status: e instanceof ApiError ? e.status : 0, message: e instanceof ApiError ? e.message : text("genericError") });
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
      title={screen("proof")}
      purpose={
        <>
          {t("Everything AEGIS did is saved here, so anyone can check it later or run it again.")}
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
          <h2 className="m-0 text-2xl font-extrabold">{t("No check yet")}</h2>
          <p className="m-0 text-[15px] text-ink-muted">{t("Start a check first: AEGIS saves its proof folder at the end.")}</p>
          <Link to="/" className="btn-primary">
            {t("Start a check →")}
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
            {t("Version of the proof folder")}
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
                {t("Version {v}", { v })}
                {v === (current.latest_version ?? Math.max(...current.versions)) ? t(" (latest)") : ""}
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
            <h2 className="m-0 text-2xl font-extrabold">{t("No proof folder yet")}</h2>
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
          <Loading text={t("Opening the proof folder…")} />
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
          {t(
            current.trigger === "review"
              ? "Version {v} was made when the review was closed{when}. Earlier versions are kept unchanged."
              : "Version {v} was made at the end of the check{when}. Earlier versions are kept unchanged.",
            { v: current.version, when: current.created_at ? ` · ${formatWhen(current.created_at)}` : "" },
          )}
        </p>
      )}

      <div className="flex flex-wrap items-stretch gap-5">
        <section className="panel flex flex-[1_1_300px] flex-col items-center gap-3 p-6 text-center" aria-labelledby="ring-title">
          <h2 id="ring-title" className="sr-only">
            {t("How complete the proof folder is")}
          </h2>
          <Ring pct={current.completion_pct} complete={complete} />
          <span className={`rounded-full px-3.5 py-1.5 text-sm font-bold ${complete ? "bg-done-bg text-done" : "bg-accent-soft text-accent"}`}>
            {complete ? t("Complete — nothing missing") : t("Incomplete — something required is missing")}
          </span>
          <span className="text-[13px] leading-normal text-ink-muted">
            {t("The bank asks for at least {pct}. Missing input, settings, software versions or file list would block the folder, whatever the score.", { pct: formatPct(current.threshold ?? null) })}
          </span>
          {current.status_reason && (
            <span className="auditor">
              <OriginalText>{current.status_reason}</OriginalText>
            </span>
          )}
        </section>

        <section className="panel flex min-w-0 flex-[2_1_420px] flex-col gap-1.5 p-6" aria-labelledby="inside-title">
          <h2 id="inside-title" className="m-0 text-[22px] font-extrabold">
            {t("What's inside")}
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
                    <span className="sr-only">: {na ? t("not needed yet") : ok ? t("present") : t("something missing")}</span>
                    {na && <span className="block text-xs text-ink-muted">{it.id === "review" ? t("Not needed yet: no decision recorded") : t("Not needed yet")}</span>}
                    {!na && !ok && typeof it.missing === "number" && (
                      <span className="block text-xs font-semibold text-accent">{t("{n} required item(s) missing", { n: it.missing })}</span>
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
            {t("What is missing")} <OriginalTextTag />
          </h2>
          {blockers.length > 0 && (
            <div className="flex flex-col gap-1">
              <b className="text-sm">{t("These block the folder, whatever the score:")}</b>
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
            {t("Open the report")}
            <span className="sr-only"> {t("(opens in a new tab)")}</span>
          </a>
        )}
        <a href={evidenceZipUrl(selected.run_id, current.version)} download className="btn-secondary">
          {t("Download the proof folder")}
        </a>
        <a href={evidenceZipUrl(selected.run_id, current.version, true)} download className="btn-secondary">
          {t("Download everything (with fingerprints list)")}
        </a>
      </div>

      <details className="card rounded-panel p-5 [&_summary]:cursor-pointer">
        <summary className="min-h-[44px] py-2.5 text-[15px] font-semibold">{t("For auditors: controls, files and fingerprints")}</summary>
        <div className="mt-3 flex flex-col gap-5">
          <div className="overflow-x-auto">
            <table className="stack-sm w-full min-w-[560px] border-collapse text-sm">
              <caption className="pb-2 text-left text-xs text-ink-muted">{t("Evidence controls of version {v}", { v: current.version })}</caption>
              <thead>
                <tr className="text-left text-xs text-ink-muted">
                  <th scope="col" className="border-b border-line px-2 py-2">{t("Control")}</th>
                  <th scope="col" className="border-b border-line px-2 py-2">{t("In simple words")}</th>
                  <th scope="col" className="border-b border-line px-2 py-2">{t("Result")}</th>
                  <th scope="col" className="border-b border-line px-2 py-2">
                    {t("Detail")} <OriginalTextTag />
                  </th>
                </tr>
              </thead>
              <tbody>
                {Object.entries(current.controls ?? {}).map(([id, c]) => (
                  <tr key={id}>
                    <th scope="row" className="border-b border-chip px-2 py-2 text-left font-mono text-xs">{id}</th>
                    <td data-label={t("In simple words")} className="border-b border-chip px-2 py-2">{label("control", id)}</td>
                    <td data-label={t("Result")} className={`border-b border-chip px-2 py-2 font-semibold ${c.result === "PASS" ? "text-done" : c.result === "FAIL" ? "text-accent" : "text-info"}`}>
                      {c.plain && PLAIN_RESULT[c.plain] ? t(PLAIN_RESULT[c.plain]!) : (c.plain ?? c.result)} <span className="font-mono text-[11px] font-normal text-ink-muted">{c.result}</span>
                    </td>
                    <td data-label={t("Detail")} lang="en" className="border-b border-chip px-2 py-2 text-xs text-ink-muted">{c.detail}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <p className="m-0 text-xs text-ink-muted">
            {t("Manifest: {n} files, fingerprints {algo}.", { n: formatNumber(current.manifest?.file_count ?? files.length), algo: current.manifest?.hash_algorithm?.toUpperCase() ?? "SHA256" })}{" "}
            {t("Completeness {num} of {den} applicable items", { num: formatNumber(current.numerator), den: formatNumber(current.denominator) })}
            {typeof current.excluded_count === "number" ? t(", {n} not applicable", { n: formatNumber(current.excluded_count) }) : ""}
            {t(". Checklist v{v} · run {run} · evidence v{ev}.", { v: String(current.checklist_version ?? "—"), run: selected.run_id, ev: current.version })}
          </p>
          <div className="flex flex-col gap-1 sm:max-w-[420px]">
            <label htmlFor="file-search" className="text-sm font-semibold text-ink">
              {t("Search a file")}
            </label>
            <input
              id="file-search"
              type="search"
              value={fileQ}
              onChange={(e) => setFileQ(e.target.value)}
              placeholder={t("Name, part or fingerprint")}
              className="min-h-[44px] rounded-[10px] border border-field bg-card px-3 py-2.5 text-base"
            />
            <span className="text-xs text-ink-muted" aria-live="polite">
              {t("{shown} of {total} files", { shown: formatNumber(shownFiles.length), total: formatNumber(files.length) })}
            </span>
          </div>
          <div className="overflow-x-auto">
            <table className="stack-sm w-full min-w-[640px] border-collapse text-xs text-ink-muted">
              <caption className="pb-2 text-left text-xs">{t("Files listed in the manifest, with their fingerprints (SHA-256)")}</caption>
              <thead>
                <tr className="text-left">
                  <th scope="col" className="border-b border-line px-2 py-2">{t("File")}</th>
                  <th scope="col" className="border-b border-line px-2 py-2">{t("Part")}</th>
                  <th scope="col" className="border-b border-line px-2 py-2 text-right">{t("Size (bytes)")}</th>
                  <th scope="col" className="border-b border-line px-2 py-2">{t("Fingerprint")}</th>
                </tr>
              </thead>
              <tbody>
                {shownFiles.map((f) => (
                  <tr key={f.path}>
                    <td className="border-b border-chip px-2 py-1.5 font-mono text-ink">{f.path}</td>
                    <td data-label={t("Part")} className="border-b border-chip px-2 py-1.5">{f.component}</td>
                    <td data-label={t("Size (bytes)")} className="border-b border-chip px-2 py-1.5 text-right">{formatNumber(f.bytes)}</td>
                    <td data-label={t("Fingerprint")} className="break-all border-b border-chip px-2 py-1.5 font-mono">{f.sha256}</td>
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
