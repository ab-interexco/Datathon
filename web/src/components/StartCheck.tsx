import { RecordedAs, useIdentity } from "../lib/identity";
import { LockMark, NeedsRole, useEditGate } from "../lib/session";
import { useCallback, useEffect, useRef, useState, type FormEvent } from "react";
import { useSearchParams } from "react-router-dom";
import { ImportPanel, importName, UploadIcon } from "./ImportPanel";
import {
  ApiError,
  getJob,
  getProfiles,
  jobStatus,
  listDatasets,
  listJobs,
  startRun,
  type DatasetInfo,
  type ImportInfo,
  type JobState,
  type ProfilesInfo,
} from "../lib/api";
import { yearOf } from "../lib/format";
import { useT, type I18n, type UiKey } from "../lib/i18n";
import { StepProgress, STAGE_KEYS } from "./StepProgress";

const JOB_KEY = "aegis.activeJob";
const NAME_KEY = "aegis.runBy";
const POLL_MS = 1000;
const MAX_POLL_FAILURES = 5;

type DatasetKey = "reference" | "test" | "imported";

interface ActiveJob {
  job_id: string;
  dataset: DatasetKey;
  run_by: string;
  started: number;
  /** Name of the imported file (D-060), for the progress line. */
  file?: string;
}

function load<T>(key: string): T | null {
  try {
    const raw = window.localStorage.getItem(key);
    return raw ? (JSON.parse(raw) as T) : null;
  } catch {
    return null;
  }
}
function save(key: string, value: unknown) {
  try {
    if (value == null) window.localStorage.removeItem(key);
    else window.localStorage.setItem(key, JSON.stringify(value));
  } catch {
    /* ignore */
  }
}

/** Card text built only from facts sent by GET /api/datasets (D-042: no count of hidden mistakes). */
function datasetFacts(d: DatasetInfo | undefined, { t, tn, fmt }: I18n): string {
  if (!d) return "";
  const parts: string[] = [];
  const n = Array.isArray(d.countries) ? d.countries.length : typeof d.countries === "number" ? d.countries : null;
  if (n) parts.push(tn(n, "{n} country", "{n} countries"));
  if (d.first_period && d.last_period) parts.push(t("{from} to {to}", { from: yearOf(d.first_period), to: yearOf(d.last_period) }));
  if (typeof d.rows === "number") parts.push(t("{n} numbers", { n: fmt.number(d.rows) }));
  return parts.join(", ");
}

const CARD_TEXT: Record<DatasetKey, UiKey> = {
  reference: "The real BIS numbers, untouched.",
  test: "A copy of the original data with a sealed list of known issues, to measure how well AEGIS finds them.",
  imported: "A file in the AEGIS format (CSV), or the files downloaded from the BIS data portal.",
};

interface Props {
  /** Called when a check starts (or is picked up again) and when it ends. */
  onRunningChange?: (running: boolean) => void;
  /** Called once the check has finished (or stopped) and its ID is known. */
  onFinished: (runId: string | null, ok: boolean) => void;
  /** Called as soon as the run ID is known (the check becomes the selected one). */
  onRunId?: (runId: string) => void;
}

export function StartCheck({ onFinished, onRunId, onRunningChange }: Props) {
  const { guard, locked, why } = useEditGate("runs.start");
  const { email } = useIdentity();
  const i18n = useT();
  const { t, label, official, text, apiMsg } = i18n;
  const [datasets, setDatasets] = useState<DatasetInfo[] | null>(null);
  const [datasetsError, setDatasetsError] = useState(false);
  const [profiles, setProfiles] = useState<ProfilesInfo | null>(null);
  const [profile, setProfile] = useState<string>("");

  const [params, setParams] = useSearchParams();
  const [choice, setChoice] = useState<DatasetKey>(() => (params.get("import") ? "imported" : "test"));
  const [importInfo, setImportInfo] = useState<ImportInfo | null>(null);
  const sectionRef = useRef<HTMLElement>(null);
  // "Import new data" buttons (Home, All past checks) open this form on "Your own file"
  useEffect(() => {
    if (!params.get("import")) return;
    setChoice("imported");
    sectionRef.current?.scrollIntoView({ block: "start" });
    const next = new URLSearchParams(params);
    next.delete("import");
    setParams(next, { replace: true });
  }, [params, setParams]);
  const [name, setName] = useState<string>(() => load<string>(NAME_KEY) ?? "");
  const [fieldErrors, setFieldErrors] = useState<Record<string, string>>({});
  const [formError, setFormError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  const [active, setActive] = useState<ActiveJob | null>(() => load<ActiveJob>(JOB_KEY));
  const [job, setJob] = useState<JobState | null>(null);
  const [outcome, setOutcome] = useState<{ ok: boolean; message: string | null; job: JobState | null } | null>(null);
  const [now, setNow] = useState(Date.now());
  const nameRef = useRef<HTMLInputElement>(null);
  const announcedRun = useRef<string | null>(null);

  /* facts for the two cards + settings versions */
  useEffect(() => {
    const ctrl = new AbortController();
    listDatasets(ctrl.signal)
      .then(setDatasets)
      .catch((e) => {
        if ((e as Error)?.name !== "AbortError") setDatasetsError(true);
      });
    getProfiles(ctrl.signal)
      .then((p) => {
        setProfiles(p);
        setProfile(p.active ?? "");
      })
      .catch(() => {
        /* optional: the backend uses the active settings by default */
      });
    return () => ctrl.abort();
  }, []);

  /* a check started elsewhere (other tab, page reloaded without saved job) is picked up again */
  useEffect(() => {
    if (active) return;
    const ctrl = new AbortController();
    listJobs(ctrl.signal)
      .then((jobs) => {
        const j = jobs.find((x) => jobStatus(x) === "running" && x.job_id);
        if (!j) return;
        const aj: ActiveJob = {
          job_id: String(j.job_id),
          dataset: (j.dataset === "reference" || j.dataset === "imported" ? j.dataset : "test") as DatasetKey,
          run_by: String(j.run_by ?? ""),
          started: j.created_at ? Date.parse(String(j.created_at)) || Date.now() : Date.now(),
        };
        save(JOB_KEY, aj);
        setActive(aj);
      })
      .catch(() => {
        /* optional */
      });
    return () => ctrl.abort();
    // only on first display
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  /* live progress: poll GET /api/jobs/{id} about once a second */
  useEffect(() => {
    if (!active) return;
    let stopped = false;
    let failures = 0;
    let timer: number | undefined;
    const ctrl = new AbortController();

    const finish = (ok: boolean, j: JobState | null, message: string | null) => {
      stopped = true;
      save(JOB_KEY, null);
      setActive(null);
      setOutcome({ ok, message, job: j });
      onFinished(j?.run_id ?? j?.result?.run_id ?? null, ok);
    };

    const tick = async () => {
      try {
        const j = await getJob(active.job_id, ctrl.signal);
        if (stopped) return;
        failures = 0;
        setJob(j);
        const rid = j.run_id ?? j.result?.run_id ?? null;
        if (rid && announcedRun.current !== rid) {
          announcedRun.current = rid;
          onRunId?.(rid);
        }
        const st = jobStatus(j);
        if (st === "done") {
          const resStatus = j.result?.status;
          const ok = !resStatus || resStatus === "COMPLETED";
          finish(ok, j, ok ? null : apiMsg(j.message ?? j.result?.message ?? null) || null);
          return;
        }
        if (st === "failed") {
          finish(false, j, apiMsg(j.message ?? j.detail ?? j.result?.message ?? null) || null);
          return;
        }
      } catch (e) {
        if ((e as Error)?.name === "AbortError" || stopped) return;
        if (e instanceof ApiError && e.status === 404) {
          finish(false, null, t("AEGIS lost track of this check, probably because the app was restarted. Look for it in All past checks, or start it again."));
          return;
        }
        failures += 1;
        if (failures >= MAX_POLL_FAILURES) {
          finish(false, null, e instanceof ApiError ? e.message : text("serverDown"));
          return;
        }
      }
      if (!stopped) timer = window.setTimeout(tick, POLL_MS);
    };
    void tick();
    return () => {
      stopped = true;
      ctrl.abort();
      if (timer) window.clearTimeout(timer);
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [active?.job_id]);

  useEffect(() => {
    onRunningChange?.(!!active);
  }, [active, onRunningChange]);

  /* elapsed seconds while running */
  useEffect(() => {
    if (!active) return;
    const t = window.setInterval(() => setNow(Date.now()), 1000);
    return () => window.clearInterval(t);
  }, [active]);

  const submit = useCallback(
    async (e: FormEvent) => {
      e.preventDefault();
      if (active || submitting) return;
      if (guard()) return;
      const runBy = (email ?? name).trim();
      setFormError(null);
      if (!runBy) {
        setFieldErrors({ run_by: t("Please type your name or ID, so the proof folder says who ran the check.") });
        nameRef.current?.focus();
        return;
      }
      if (choice === "imported" && !importInfo) {
        setFieldErrors({ dataset: t("Please upload a file, or choose one you imported before.") });
        return;
      }
      setFieldErrors({});
      setSubmitting(true);
      try {
        const body: { dataset: string; run_by: string; profile_version?: string; import_id?: string } = { dataset: choice, run_by: runBy };
        if (choice === "imported" && importInfo) body.import_id = importInfo.import_id;
        if (profile && profiles && profiles.versions.length > 1) body.profile_version = profile;
        const ans = await startRun(body);
        save(NAME_KEY, runBy);
        const aj: ActiveJob = {
          job_id: ans.job_id,
          dataset: choice,
          run_by: runBy,
          started: Date.now(),
          file: choice === "imported" ? importName(importInfo) : undefined,
        };
        save(JOB_KEY, aj);
        setOutcome(null);
        setJob({ status: ans.status ?? "queued", run_id: ans.run_id ?? null });
        announcedRun.current = null;
        if (ans.run_id) {
          announcedRun.current = ans.run_id;
          onRunId?.(ans.run_id);
        }
        setNow(Date.now());
        setActive(aj);
      } catch (err) {
        if (err instanceof ApiError) {
          if (err.status === 409) setFormError(err.message || t("Another check is already running. Wait until it finishes, then try again."));
          else if (Object.keys(err.fields).length) {
            setFieldErrors(err.fields);
            if (!err.fields.run_by) setFormError(err.message);
          } else setFormError(err.message);
        } else setFormError(text("genericError"));
      } finally {
        setSubmitting(false);
      }
    },
    [active, submitting, name, choice, profile, profiles, onRunId, importInfo, guard, email],
  );

  const running = !!active;
  const byKey = (k: string) => datasets?.find((d) => d.key === k);
  const elapsed = active ? Math.max(0, Math.round((now - active.started) / 1000)) : 0;
  const nameError = fieldErrors.run_by;
  const datasetError = fieldErrors.dataset;
  const otherFieldErrors = Object.entries(fieldErrors).filter(([k]) => k !== "run_by" && k !== "dataset");

  // failure details for the "stopped" panel
  const failedStage = outcome?.job?.stages?.find((s) => s.status === "failed");
  const failedIndex = failedStage ? STAGE_KEYS.indexOf(failedStage.key as (typeof STAGE_KEYS)[number]) : -1;

  return (
    <>
      <section ref={sectionRef} className="panel flex flex-col gap-5" aria-labelledby="start-title">
        <h2 id="start-title" className="m-0 text-2xl font-extrabold">
          {t("Start a new check")}
        </h2>
        <form onSubmit={submit} noValidate className="flex flex-col gap-5">
          <fieldset className="m-0 grid min-w-0 grid-cols-1 gap-3.5 border-0 p-0 md:grid-cols-2 xl:grid-cols-3" disabled={running}>
            <legend className="mb-2.5 text-sm font-semibold">{t("Which data do you want to check?")}</legend>
            {(["reference", "test", "imported"] as DatasetKey[]).map((k) => {
              const on = choice === k;
              const facts = datasetFacts(byKey(k), i18n);
              return (
                <label
                  key={k}
                  className={`flex min-h-[44px] cursor-pointer flex-col gap-1.5 rounded-choice border-2 p-[18px] has-[:focus-visible]:outline has-[:focus-visible]:outline-[3px] has-[:focus-visible]:outline-offset-2 has-[:focus-visible]:outline-accent ${
                    on ? "border-ink bg-chip" : "border-line bg-card hover:border-field"
                  } ${running ? "cursor-not-allowed" : ""}`}
                >
                  <input
                    type="radio"
                    name="dataset"
                    value={k}
                    checked={on}
                    onChange={() => setChoice(k)}
                    className="sr-only"
                    aria-describedby={`ds-${k}-text`}
                  />
                  <span className="flex items-center justify-between gap-2">
                    <span className="flex items-center gap-2 text-base font-bold">
                      {k === "imported" && <UploadIcon size={18} />}
                      {k === "imported" ? t("Your own file") : label("dataset", k)}
                    </span>
                    <span
                      className={`flex h-5 w-5 items-center justify-center rounded-full border-2 ${on ? "border-ink bg-ink" : "border-field"}`}
                      aria-hidden="true"
                    >
                      {on && <span className="h-2 w-2 rounded-full bg-white" />}
                    </span>
                  </span>
                  <span id={`ds-${k}-text`} className="text-sm leading-[1.45] text-ink-muted">
                    {k === "reference" ? `${t(CARD_TEXT.reference)}${facts ? ` ${facts}.` : ""}` : t(CARD_TEXT[k])}
                    {k === "test" && facts && <span className="mt-1 block">{facts}.</span>}
                  </span>
                  {byKey(k)?.file_name && (
                    <span className="auditor">
                      {official("dataset", k)} · <span className="mono">{String(byKey(k)?.file_name)}</span>
                      {byKey(k)?.download_date ? t(" · downloaded {date}", { date: i18n.fmt.date(String(byKey(k)?.download_date)) }) : ""}
                    </span>
                  )}
                </label>
              );
            })}
          </fieldset>
          {choice === "imported" && (
            <ImportPanel
              name={email ?? name}
              onNeedName={() => {
                setFieldErrors({ run_by: t("Please type your name or ID first: it is saved with the file.") });
                nameRef.current?.focus();
              }}
              selected={importInfo}
              onSelect={(i) => {
                setImportInfo(i);
                setFieldErrors((f) => ({ ...f, dataset: "" }));
              }}
              disabled={running}
              reference={byKey("reference")}
            />
          )}
          {datasetError && (
            <p className="m-0 text-sm font-semibold text-accent" role="alert">
              {datasetError}
            </p>
          )}
          {datasetsError && (
            <p className="auditor m-0">{t("The details of the two datasets could not be loaded; you can still start a check.")}</p>
          )}

          <div className="flex flex-wrap items-start gap-3.5">
            {email ? (
              <div className="flex flex-[1_1_260px] flex-col pt-[26px]">
                <RecordedAs email={email} />
              </div>
            ) : (
            <div className="flex flex-[1_1_260px] flex-col gap-1.5">
              <label htmlFor="run-by" className="text-sm font-semibold">
                {t("Your name or ID")}
              </label>
              <input
                id="run-by"
                ref={nameRef}
                value={name}
                onChange={(e) => {
                  setName(e.target.value);
                  if (nameError) setFieldErrors((f) => ({ ...f, run_by: "" }));
                }}
                placeholder={t("e.g. ahlem.b")}
                autoComplete="username"
                disabled={running}
                aria-invalid={nameError ? true : undefined}
                aria-describedby={nameError ? "run-by-error" : "run-by-help"}
                className={`min-h-[44px] rounded-[10px] border px-3.5 py-3 text-base font-normal disabled:bg-page ${
                  nameError ? "border-accent" : "border-field"
                }`}
              />
              {nameError ? (
                <span id="run-by-error" className="text-[13px] font-semibold text-accent" role="alert">
                  {nameError}
                </span>
              ) : (
                <span id="run-by-help" className="text-[13px] text-ink-muted">
                  {t("Saved in the proof folder as the person who ran the check.")}
                </span>
              )}
            </div>
            )}

            {profiles && profiles.versions.length > 1 && (
              <div className="flex flex-col gap-1.5">
                <label htmlFor="profile" className="text-sm font-semibold">
                  {t("Settings version")}
                </label>
                <select
                  id="profile"
                  value={profile}
                  onChange={(e) => setProfile(e.target.value)}
                  disabled={running}
                  className="min-h-[44px] rounded-[10px] border border-field bg-card px-3.5 py-3 text-base"
                >
                  {profiles.versions.map((v) => (
                    <option key={v} value={v}>
                      {v}
                      {v === profiles.active ? t(" (in use)") : ""}
                    </option>
                  ))}
                </select>
              </div>
            )}

            <div className="flex flex-wrap items-center gap-3.5 pt-[26px]">
              <button type="submit" className="btn-primary disabled:cursor-not-allowed disabled:opacity-60" disabled={running || submitting || locked} title={why || undefined}>
                {running || submitting ? (
                  <>
                    <svg className="motion-safe:animate-spin" width="18" height="18" viewBox="0 0 24 24" fill="none" aria-hidden="true">
                      <circle cx="12" cy="12" r="9" stroke="#5C5C5C" strokeWidth="3" />
                      <path d="M21 12a9 9 0 0 0-9-9" stroke="#FFFFFF" strokeWidth="3" strokeLinecap="round" />
                    </svg>
                    {t("Checking…")}
                  </>
                ) : (
                  <>
                    <LockMark perm="runs.start" />
                    {t("Start the check →")}
                  </>
                )}
              </button>
              <span className="text-[13px] text-ink-muted">
                {running ? t("Running for {s} s", { s: elapsed }) : t("Takes less than a minute.")}
              </span>
              <NeedsRole perm="runs.start" className="basis-full" />
            </div>
          </div>

          {otherFieldErrors.length > 0 && (
            <ul className="m-0 list-none p-0 text-sm font-semibold text-accent" role="alert">
              {otherFieldErrors.map(([k, v]) => v && <li key={k}>{v}</li>)}
            </ul>
          )}
          {formError && (
            <p className="m-0 rounded-card bg-accent-soft px-4 py-3 text-[15px] text-ink" role="alert">
              {formError}
            </p>
          )}
          {profiles?.active && !(profiles.versions.length > 1) && (
            <p className="auditor m-0">{t("Settings version {v} (the one in use) will be applied.", { v: profiles.active })}</p>
          )}
        </form>
      </section>

      {running && (
        <section className="panel flex flex-col gap-5" aria-labelledby="progress-title" aria-busy="true">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="flex flex-col gap-1">
              <h2 id="progress-title" className="m-0 text-2xl font-extrabold">
                {t("Your check is running")}
              </h2>
              <span className="text-sm text-ink-muted">
                {active.dataset === "imported" && active.file ? t("Your file: {name}", { name: active.file }) : label("dataset", active.dataset)}{t(" · by {name}", { name: active.run_by })} · {elapsed} s
              </span>
            </div>
            <span className="chip bg-chip text-ink">{t("In progress")}</span>
          </div>
          <StepProgress stages={job?.stages} icons />
          <p className="m-0 text-[13px] text-ink-muted">
            {t("You can stay on this page: the steps update by themselves. Step 5, “You decide”, is your part once the check is finished.")}
          </p>
          {job?.run_id && (
            <p className="auditor m-0">
              {text("auditorPrefix")} {t("run")} <span className="mono">{job.run_id}</span>
            </p>
          )}
        </section>
      )}

      {!running && outcome && !outcome.ok && (
        <section className="panel flex flex-col gap-4 border-l-4 border-l-accent" role="alert" aria-labelledby="stopped-title">
          <h2 id="stopped-title" className="m-0 text-2xl font-extrabold">
            {t("The check stopped before the end")}
          </h2>
          <p className="m-0 text-[15px] leading-relaxed text-ink">
            {failedStage
              ? `${t("It stopped at step {i}, “{stage}”.", { i: failedIndex + 1, stage: label("stage", failedStage.key) })} `
              : outcome.job?.result?.status
                ? `${label("runStatus", outcome.job.result.status)}. `
                : ""}
            {apiMsg(failedStage?.message) || outcome.message || t("Nothing was lost: what was done so far is saved in the proof folder.")}
          </p>
          {outcome.job?.stages && <StepProgress stages={outcome.job.stages} icons />}
          <p className="m-0 text-sm text-ink-muted">
            {t("You can try again with the button above. If it stops again, show this message to the data specialist.")}
          </p>
          {(outcome.job?.run_id || outcome.job?.result?.status) && (
            <p className="auditor m-0">
              {text("auditorPrefix")}
              {outcome.job?.run_id && (
                <>
                  {" "}
                  {t("run")} <span className="mono">{outcome.job.run_id}</span>
                </>
              )}
              {outcome.job?.result?.status
                ? outcome.job?.run_id
                  ? t(" · status {status}", { status: outcome.job.result.status })
                  : ` ${t(" · status {status}", { status: outcome.job.result.status }).slice(3)}`
                : ""}
            </p>
          )}
        </section>
      )}
    </>
  );
}
