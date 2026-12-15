import { useSession } from "../lib/session";
import { useCallback, useEffect, useMemo, useRef, useState, type FormEvent } from "react";
import { PageHeader } from "../components/PageHeader";
import { ErrorBox, Loading } from "../components/States";
import { SelectField, TextArea, TextField, rememberName, rememberedName } from "../components/Form";
import { LimitsTable, valueText } from "../components/LimitsTable";
import {
  ApiError,
  getJob,
  gov,
  type CatalogueAnswer,
  type ChangeRecord,
  type JobState,
  type ProfilesAnswer,
  type SettingsAnswer,
} from "../lib/api";
import { useRole } from "../lib/state";
import { label, official, ROLES, TEXT } from "../lib/words";
import { formatWhen } from "../lib/format";

const POLL_MS = 1000;
/** Sections whose numeric settings can be changed (same rule as the classic Governance page). */
const CHANGEABLE_SECTIONS = ["detection", "load", "quality", "evidence", "review", "ranking"];

/** Numeric settings of the profile content (paths like detection.robust_z.threshold) with their value. */
function numericSettings(raw: unknown, prefix = ""): Array<{ param: string; value: number }> {
  const out: Array<{ param: string; value: number }> = [];
  if (!raw || typeof raw !== "object" || Array.isArray(raw)) return out;
  for (const [k, v] of Object.entries(raw as Record<string, unknown>)) {
    const path = prefix ? `${prefix}.${k}` : k;
    if (v && typeof v === "object" && !Array.isArray(v)) out.push(...numericSettings(v, path));
    else if (typeof v === "number") out.push({ param: path, value: v });
  }
  return out;
}
const CHANGE_ROLE = "control_owner";
const roleLabel = (code: string) => ROLES.find((r) => r.code === code)?.label ?? code;

function settingLabel(param: string, fallback?: string): string {
  const l = label("setting", param);
  return l === param ? fallback ?? param : l;
}

function ReadOnlyNote({ what }: { what: string }) {
  const { role } = useRole();
  return (
    <p className="m-0 rounded-xl bg-chip px-4 py-3 text-[15px]">
      Only the {roleLabel(CHANGE_ROLE)} can {what}. You are using AEGIS as {roleLabel(role)}, so this part is read-only. If you are the{" "}
      {roleLabel(CHANGE_ROLE).toLowerCase()}, choose that role at the top right.
    </p>
  );
}

/* ---------------------------------------------------------------- change request */
function ChangeForm({ settings, onDone }: { settings: SettingsAnswer; onDone: () => void }) {
  const { role } = useRole();
  const allowed = role === CHANGE_ROLE;
  const [param, setParam] = useState("");
  const [value, setValue] = useState("");
  const [reason, setReason] = useState("");
  const [by, setBy] = useState(rememberedName);
  const [activate, setActivate] = useState(true);
  const [fields, setFields] = useState<Record<string, string>>({});
  const [formError, setFormError] = useState<string | null>(null);
  const [job, setJob] = useState<JobState | null>(null);
  const [running, setRunning] = useState(false);
  const timer = useRef<number | null>(null);
  useEffect(() => () => {
    if (timer.current) window.clearTimeout(timer.current);
  }, []);

  const [approvedBy, setApprovedBy] = useState("");
  // the key limits first (as on Trends), then every other numeric setting of the profile
  const others = useMemo(() => {
    const known = new Set(settings.thresholds.map((t) => t.param));
    return numericSettings(settings.content)
      .filter((x) => CHANGEABLE_SECTIONS.includes(x.param.split(".")[0]!) && !known.has(x.param))
      .map((x) => ({ method: "", control_id: null, param: x.param, setting: x.param, value: x.value as unknown }));
  }, [settings]);
  const current = settings.thresholds.find((t) => t.param === param) ?? others.find((t) => t.param === param);

  const poll = useCallback(
    (id: string) => {
      getJob(id)
        .then((j) => {
          setJob(j);
          const s = String(j.status ?? "").toUpperCase();
          if (s === "RUNNING" || s === "QUEUED") {
            timer.current = window.setTimeout(() => poll(id), POLL_MS);
            return;
          }
          setRunning(false);
          if (s === "REFUSED") {
            const f: Record<string, string> = {};
            const list = ((j.result as { fields?: Array<{ field?: string | null; message?: string }> } | null)?.fields ?? []);
            for (const x of list) if (x.field) f[x.field] = x.message ?? "";
            setFields(f);
            if (!list.some((x) => x.field)) setFormError(j.message ?? TEXT.genericError);
          } else if (s === "COMPLETED") {
            onDone();
          } else {
            setFormError(j.message ?? TEXT.genericError);
          }
        })
        .catch((e) => {
          setRunning(false);
          setFormError(e instanceof ApiError ? e.message : TEXT.genericError);
        });
    },
    [onDone],
  );

  async function submit(e: FormEvent) {
    e.preventDefault();
    setFields({});
    setFormError(null);
    setJob(null);
    const f: Record<string, string> = {};
    if (!param) f.param = "Please choose the setting to change.";
    if (!value.trim()) f.value = "Please give the new value.";
    if (!reason.trim()) f.reason = "A reason is required.";
    if (!by.trim()) f.requested_by = "Please type your name or ID.";
    if (Object.keys(f).length) {
      setFields(f);
      return;
    }
    rememberName(by.trim());
    setRunning(true);
    try {
      const a = await gov.requestChange({
        param,
        value: value.trim(),
        requested_by: by.trim(),
        reason: reason.trim(),
        activate,
        role,
        approved_by: approvedBy.trim() || undefined,
      });
      setJob({ job_id: a.job_id, status: a.status ?? "RUNNING" });
      poll(a.job_id);
    } catch (err) {
      setRunning(false);
      if (err instanceof ApiError && Object.keys(err.fields).length) setFields(err.fields);
      else setFormError(err instanceof ApiError ? err.message : TEXT.genericError);
    }
  }

  const done = job && String(job.status).toUpperCase() === "COMPLETED" ? job : null;
  const rec = (done?.result ?? null) as (ChangeRecord & { message?: string }) | null;

  return (
    <section className="panel flex flex-col gap-4 p-6" aria-labelledby="change-title">
      <h2 id="change-title" className="m-0 text-[22px] font-extrabold">
        Ask for a change
      </h2>
      <p className="m-0 max-w-[760px] text-[15px] leading-relaxed text-ink-body">
        A change never edits the current settings: AEGIS saves a new version and keeps the old one. It then runs a safety test
        (the original data is checked again with the old and the new settings, a few seconds) and records everything in the
        change log.
      </p>
      {!allowed ? (
        <ReadOnlyNote what="ask for a settings change" />
      ) : (
        <form onSubmit={submit} noValidate className="flex flex-col gap-4">
          <div className="grid grid-cols-1 gap-4 lg:grid-cols-[minmax(0,2fr)_minmax(0,1fr)]">
            <SelectField
              id="chg-param"
              label="Setting to change"
              value={param}
              onChange={(e) => setParam(e.target.value)}
              disabled={running}
              error={fields.param}
              hint={current ? `Today: ${valueText(current.value)} · ${current.setting === current.param ? current.param : `${current.setting} (${current.param})`}` : undefined}
            >
              <option value="">Choose a setting…</option>
              <optgroup label="Key limits">
                {settings.thresholds.map((t) => (
                  <option key={t.param} value={t.param}>
                    {settingLabel(t.param, t.setting)} (today {valueText(t.value)})
                  </option>
                ))}
              </optgroup>
              {others.length > 0 && (
                <optgroup label="Other settings">
                  {others.map((t) => (
                    <option key={t.param} value={t.param}>
                      {settingLabel(t.param, t.setting)} (today {valueText(t.value)})
                    </option>
                  ))}
                </optgroup>
              )}
            </SelectField>
            <TextField
              id="chg-value"
              label="New value"
              value={value}
              onChange={(e) => setValue(e.target.value)}
              disabled={running}
              error={fields.value}
              placeholder={current ? `e.g. ${valueText(current.value)}` : ""}
              autoComplete="off"
            />
          </div>
          <TextArea
            id="chg-reason"
            label="Why is this change needed?"
            value={reason}
            onChange={(e) => setReason(e.target.value)}
            disabled={running}
            error={fields.reason}
            placeholder="e.g. Too many false alarms on the credit gap"
          />
          <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
            <TextField
              id="chg-by"
              label="Your name or ID"
              value={by}
              onChange={(e) => setBy(e.target.value)}
              disabled={running}
              error={fields.requested_by}
              autoComplete="off"
            />
            <TextField
              id="chg-approved"
              label="Approved by (control owner)"
              value={approvedBy}
              onChange={(e) => setApprovedBy(e.target.value)}
              disabled={running}
              error={fields.approved_by}
              hint="Optional. The name of the control owner who approved this change; written in the change log."
              autoComplete="off"
            />
            <label className="flex min-h-[44px] cursor-pointer items-start gap-3 text-[15px] lg:col-span-2">
              <input
                type="checkbox"
                className="mt-0.5 h-5 w-5 shrink-0 accent-ink"
                checked={activate}
                onChange={(e) => setActivate(e.target.checked)}
                disabled={running}
              />
              <span>
                Use the new version straight away if the safety test passes
                <span className="block text-xs text-ink-muted">Official: activate if the non-regression test passes</span>
              </span>
            </label>
          </div>
          {formError && <ErrorBox message={formError} />}
          <div>
            <button type="submit" disabled={running} className="btn-primary disabled:opacity-60">
              {running ? "Checking the change…" : "Ask for this change"}
            </button>
          </div>
          {running && (
            <p role="status" className="m-0 text-[15px] text-ink-muted">
              {job?.message ?? "The settings change is being checked."}
            </p>
          )}
        </form>
      )}
      {rec && (
        <div role="status" className="flex flex-col gap-1 rounded-xl bg-done-bg px-4 py-3">
          <span className="text-[15px] font-semibold text-done">{done?.message ?? rec.message ?? "The change is recorded."}</span>
          <span className="text-sm">
            {settingLabel(rec.param)}: {valueText(rec.old_value)} → {valueText(rec.new_value)} · version {rec.old_version} → {rec.new_version}
            {" · "}
            {rec.activated ? "now in use" : "saved, not in use"}
          </span>
          {rec.non_regression?.message && <span className="auditor">Safety test: {rec.non_regression.message}</span>}
        </div>
      )}
      <span className="auditor">Official: {official("term", "governance")} · change request (FR-GOV-03)</span>
    </section>
  );
}

/* ---------------------------------------------------------------- roll back */
function RollBack({ profiles, onDone }: { profiles: ProfilesAnswer; onDone: () => void }) {
  const { role } = useRole();
  const allowed = role === CHANGE_ROLE;
  const choices = profiles.versions.filter((v) => v.valid !== false && !v.active);
  const [version, setVersion] = useState("");
  const [by, setBy] = useState(rememberedName);
  const [reason, setReason] = useState("");
  const [fields, setFields] = useState<Record<string, string>>({});
  const [error, setError] = useState<string | null>(null);
  const [msg, setMsg] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function submit(e: FormEvent) {
    e.preventDefault();
    setFields({});
    setError(null);
    setMsg(null);
    const f: Record<string, string> = {};
    if (!version) f.version = "Please choose the settings version to make active.";
    if (!by.trim()) f.by = "Please type your name or ID.";
    if (!reason.trim()) f.reason = "A reason is required.";
    if (Object.keys(f).length) {
      setFields(f);
      return;
    }
    rememberName(by.trim());
    setBusy(true);
    try {
      const r = await gov.activate({ version, by: by.trim(), reason: reason.trim(), role });
      setMsg(r.message ?? `Version ${version} is now active.`);
      setVersion("");
      setReason("");
      onDone();
    } catch (err) {
      if (err instanceof ApiError && Object.keys(err.fields).length) setFields(err.fields);
      else setError(err instanceof ApiError ? err.message : TEXT.genericError);
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="panel flex flex-col gap-4 p-6" aria-labelledby="rollback-title">
      <h2 id="rollback-title" className="m-0 text-[22px] font-extrabold">
        Go back to an older settings version
      </h2>
      <p className="m-0 max-w-[760px] text-[15px] leading-relaxed text-ink-body">
        Choose another saved version to use from now on. Nothing is deleted: the switch is written down with your name and
        reason.
      </p>
      {msg && (
        <p role="status" className="m-0 text-[15px] font-semibold text-done">
          {msg}
        </p>
      )}
      {choices.length === 0 ? (
        <p className="m-0 rounded-xl bg-chip px-4 py-3 text-[15px]">
          There is only one settings version (version {profiles.active.version ?? "—"}), so there is nothing to go back to.
        </p>
      ) : !allowed ? (
        <ReadOnlyNote what="switch the settings version" />
      ) : (
        <form onSubmit={submit} noValidate className="flex flex-col gap-4">
          <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
            <SelectField id="rb-version" label="Version to use" value={version} onChange={(e) => setVersion(e.target.value)} error={fields.version ?? fields.path} disabled={busy}>
              <option value="">Choose a version…</option>
              {choices.map((v) => (
                <option key={v.path} value={v.version}>
                  Version {v.version}
                  {v.effective_date ? ` (from ${v.effective_date})` : ""}
                </option>
              ))}
            </SelectField>
            <TextField id="rb-by" label="Your name or ID" value={by} onChange={(e) => setBy(e.target.value)} error={fields.by} disabled={busy} autoComplete="off" />
          </div>
          <TextArea id="rb-reason" label="Why go back?" value={reason} onChange={(e) => setReason(e.target.value)} error={fields.reason} disabled={busy} />
          {error && <ErrorBox message={error} />}
          <div>
            <button type="submit" disabled={busy} className="btn-primary disabled:opacity-60">
              {busy ? "Switching…" : "Use this version"}
            </button>
          </div>
        </form>
      )}
      <span className="auditor">Official: activate profile version (roll back)</span>
    </section>
  );
}

/* ---------------------------------------------------------------- page */
/** Online demo (D-064): the change and roll-back forms are replaced by this note. */
function OnlineSettingsNote() {
  return (
    <section className="panel flex flex-col gap-3 p-6" aria-labelledby="change-title">
      <h2 id="change-title" className="m-0 text-[22px] font-extrabold">
        Ask for a change
      </h2>
      <p className="m-0 rounded-xl bg-chip px-4 py-3 text-[15px]">
        Settings can only be changed on the team PC. On this online demo you can see the settings in use and every change made so
        far.
      </p>
      <span className="auditor">Official: Governance · change request and roll back are switched off online (D-064)</span>
    </section>
  );
}

export default function Settings() {
  const { session } = useSession();
  const changesOff = session.public_mode && !session.settings_changes_enabled;
  const [settings, setSettings] = useState<SettingsAnswer | null>(null);
  const [profiles, setProfiles] = useState<ProfilesAnswer | null>(null);
  const [changes, setChanges] = useState<ChangeRecord[] | null>(null);
  const [catalogue, setCatalogue] = useState<CatalogueAnswer | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [controlQ, setControlQ] = useState("");
  const [tick, setTick] = useState(0);
  const reload = useCallback(() => setTick((t) => t + 1), []);

  useEffect(() => {
    const ctrl = new AbortController();
    setError(null);
    Promise.all([gov.settings(ctrl.signal), gov.profiles(ctrl.signal), gov.changes(ctrl.signal), gov.catalogue(ctrl.signal)])
      .then(([s, p, c, k]) => {
        setSettings(s);
        setProfiles(p);
        setChanges(c);
        setCatalogue(k);
      })
      .catch((e: unknown) => {
        if ((e as Error)?.name === "AbortError") return;
        setError(e instanceof ApiError ? e.message : TEXT.genericError);
      });
    return () => ctrl.abort();
  }, [tick]);

  const active = settings?.active;
  const cq = controlQ.trim().toLowerCase();
  const shownControls = (catalogue?.controls ?? []).filter(
    (k) => !cq || Object.values(k).some((v) => typeof v === "string" && v.toLowerCase().includes(cq)),
  );
  const otherVersions = useMemo(() => profiles?.versions.length ?? 0, [profiles]);

  return (
    <>
      <PageHeader title="Settings & changes" purpose="The settings AEGIS uses today, how to ask for a change, and every change made so far." />
      {error && <ErrorBox message={error} onRetry={reload} />}
      {!error && !settings && (
        <div className="panel">
          <Loading text="Loading the settings…" />
        </div>
      )}
      {!error && settings && profiles && (
        <>
          <section className="panel flex flex-col gap-4 p-6" aria-labelledby="active-title">
            <div className="flex flex-wrap items-baseline justify-between gap-3">
              <h2 id="active-title" className="m-0 text-[22px] font-extrabold">
                Settings in use: version {active?.version ?? settings.version ?? "—"}
              </h2>
              <span className="rounded-full bg-done-bg px-3 py-1.5 text-[13px] font-semibold text-done">In use</span>
            </div>
            <p className="m-0 text-[15px] text-ink-body">
              {active?.set_at
                ? `Made active ${formatWhen(active.set_at)}${active.set_by ? ` by ${active.set_by}` : ""}${active.reason ? `: ${active.reason}` : "."}`
                : "These are the original settings delivered with AEGIS; nobody has changed them."}{" "}
              {otherVersions} {otherVersions === 1 ? "version is" : "versions are"} saved.
            </p>
            <h3 className="m-0 mt-2 text-[17px] font-extrabold">Key limits</h3>
            <LimitsTable rows={settings.thresholds} caption="Key limits of the settings in use" />
            <span className="auditor break-words">
              {TEXT.auditorPrefix} profile {settings.profile_id} v{settings.version} · file {active?.path ?? "—"} · source{" "}
              {active?.source ?? "—"}
              {active?.change_id ? ` · change ${active.change_id}` : ""}
            </span>
          </section>

          {changesOff ? <OnlineSettingsNote /> : <ChangeForm settings={settings} onDone={reload} />}

          <section className="panel flex flex-col gap-3 p-6" aria-labelledby="log-title">
            <h2 id="log-title" className="m-0 text-[22px] font-extrabold">
              Change log
            </h2>
            {!changes || changes.length === 0 ? (
              <p className="m-0 text-[15px] text-ink-muted">No change yet: the settings are still the original version.</p>
            ) : (
              <ul className="m-0 flex list-none flex-col gap-3 p-0">
                {changes.map((c) => (
                  <li key={c.change_id} className="flex flex-col gap-1 border-t border-chip pt-3">
                    <span className="text-[15px]">
                      <span className="font-semibold">{formatWhen(c.at)}</span> · {c.requested_by ?? "—"} changed{" "}
                      <span className="font-semibold">{settingLabel(c.param)}</span> from {valueText(c.old_value)} to {valueText(c.new_value)}
                    </span>
                    <span className="text-sm text-ink-body">Why: {c.reason ?? "—"}</span>
                    <span className="flex flex-wrap items-center gap-2 text-sm">
                      <span>
                        Version {c.old_version} → {c.new_version}
                      </span>
                      <span
                        className={`rounded-full px-2.5 py-0.5 text-xs font-semibold ${
                          c.non_regression?.result === "PASS" ? "bg-done-bg text-done" : "bg-soon-bg text-soon"
                        }`}
                      >
                        Safety test: {c.non_regression?.result === "PASS" ? "passed" : c.non_regression?.result === "FAIL" ? "failed" : "not run"}
                      </span>
                      <span className="rounded-full bg-chip px-2.5 py-0.5 text-xs font-semibold">{c.activated ? "Put in use" : "Not put in use"}</span>
                    </span>
                    {c.non_regression?.message && <span className="auditor">{c.non_regression.message}</span>}
                    <span className="auditor break-words">
                      {c.change_id} · {c.param} · {c.new_file} · <span className="font-mono">{c.new_file_sha256}</span>
                    </span>
                  </li>
                ))}
              </ul>
            )}
          </section>

          {!changesOff && <RollBack profiles={profiles} onDone={reload} />}

          <details className="card px-5 py-2">
            <summary className="min-h-[44px] cursor-pointer py-2.5 text-[15px] font-semibold">
              For auditors: the list of controls{catalogue ? ` (${catalogue.controls.length})` : ""} and every setting
            </summary>
            {catalogue && (
              <div className="flex flex-col gap-3 pb-4">
                <p className="m-0 text-sm text-ink-muted">
                  Control catalogue version {catalogue.version} ({catalogue.file}), in force from {catalogue.effective_date}, owner{" "}
                  {catalogue.owner_role}.
                </p>
                <div className="flex flex-col gap-1 sm:max-w-[420px]">
                  <label htmlFor="control-search" className="text-sm font-semibold">
                    Search a control
                  </label>
                  <input
                    id="control-search"
                    type="search"
                    value={controlQ}
                    onChange={(e) => setControlQ(e.target.value)}
                    placeholder="ID, name, step or owner"
                    className="min-h-[44px] rounded-[10px] border border-field bg-card px-3 py-2.5 text-base"
                  />
                  <span className="text-xs text-ink-muted" aria-live="polite">
                    {shownControls.length} of {catalogue.controls.length} controls
                  </span>
                </div>
                <div className="overflow-x-auto">
                  <table className="stack-sm w-full min-w-[760px] border-collapse text-sm">
                    <caption className="sr-only">Control catalogue</caption>
                    <thead>
                      <tr className="text-left text-xs text-ink-muted">
                        <th scope="col" className="border-b border-line p-2 font-semibold">Control</th>
                        <th scope="col" className="border-b border-line p-2 font-semibold">What it makes sure</th>
                        <th scope="col" className="border-b border-line p-2 font-semibold">Step</th>
                        <th scope="col" className="border-b border-line p-2 font-semibold">If it fails</th>
                        <th scope="col" className="border-b border-line p-2 font-semibold">Owner</th>
                      </tr>
                    </thead>
                    <tbody>
                      {shownControls.map((k) => (
                        <tr key={k.id} className="align-top">
                          <th scope="row" className="border-b border-chip p-2 text-left font-semibold">
                            {k.id}
                            <span className="block text-xs font-normal text-ink-muted">{k.name}</span>
                          </th>
                          <td data-label="What it makes sure" className="border-b border-chip p-2">
                            {k.objective}
                            {k.threshold && <span className="block text-xs text-ink-muted">Limit: {k.threshold}</span>}
                          </td>
                          <td data-label="Step" className="border-b border-chip p-2">{k.stage}</td>
                          <td data-label="If it fails" className="border-b border-chip p-2">{k.on_failure}</td>
                          <td data-label="Owner" className="border-b border-chip p-2">{k.owner}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
                {settings.content && (
                  <details className="rounded-xl border border-line px-4 py-2">
                    <summary className="min-h-[44px] cursor-pointer py-2.5 text-sm font-semibold">Every setting of version {settings.version} (read-only)</summary>
                    <pre className="m-0 max-h-[420px] overflow-auto whitespace-pre-wrap break-words pb-3 font-mono text-xs text-ink-body">
                      {JSON.stringify(settings.content, null, 2)}
                    </pre>
                  </details>
                )}
              </div>
            )}
          </details>
        </>
      )}
    </>
  );
}
