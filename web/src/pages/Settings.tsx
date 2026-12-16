import { RecordedAs, useAccess, useIdentity } from "../lib/identity";
import { useSession } from "../lib/session";
import { useCallback, useEffect, useMemo, useRef, useState, type FormEvent } from "react";
import { PageHeader } from "../components/PageHeader";
import { ErrorBox, Loading } from "../components/States";
import { SelectField, TextArea, TextField, rememberName, rememberedName } from "../components/Form";
import { LimitsTable, valueText } from "../components/LimitsTable";
import { ModelServiceCard } from "../components/ModelOpinion";
import { StorageCard } from "../components/StorageCard";
import { AccessManagement } from "../components/AccessManagement";
import type { Permission } from "../lib/words";
import {
  ApiError,
  approvals,
  getJob,
  gov,
  type CatalogueAnswer,
  type ChangeRecord,
  type JobState,
  type ProfilesAnswer,
  type SettingsAnswer,
} from "../lib/api";
import { useRole } from "../lib/state";
import { useT, type I18n } from "../lib/i18n";
import { controlNameFor, OriginalText, OriginalTextTag } from "../components/OriginalText";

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
function settingLabelIn(label: I18n["label"]) {
  return (param: string, fallback?: string) => settingLabel(label, param, fallback);
}
function settingLabel(label: I18n["label"], param: string, fallback?: string): string {
  const l = label("setting", param);
  return l === param ? fallback ?? param : l;
}

function ReadOnlyNote({ perm }: { perm: Permission }) {
  const { why } = useAccess();
  const { t } = useT();
  return (
    <p className="m-0 rounded-xl bg-chip px-4 py-3 text-[15px]">
      {why(perm)} {t("This part is read-only for you.")}
    </p>
  );
}

/* ---------------------------------------------------------------- change request */
function ChangeForm({ settings, onDone }: { settings: SettingsAnswer; onDone: () => void }) {
  const { role } = useRole();
  const { can } = useAccess();
  const { email } = useIdentity();
  const { t, label, official, text, apiMsg, lang } = useT();
  const vt = (v: unknown) => valueText(v, lang);
  const settingLabel = settingLabelIn(label);
  const allowed = can("settings.request");
  const [param, setParam] = useState("");
  const [value, setValue] = useState("");
  const [reason, setReason] = useState("");
  const [by, setBy] = useState(rememberedName);
  // V2 four-eyes (D-076): a change is never put in use by the person who asks for it
  const activate = false;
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
            if (!list.some((x) => x.field)) setFormError(j.message ? apiMsg(j.message) : text("genericError"));
          } else if (s === "COMPLETED") {
            onDone();
          } else {
            setFormError(j.message ? apiMsg(j.message) : text("genericError"));
          }
        })
        .catch((e) => {
          setRunning(false);
          setFormError(e instanceof ApiError ? e.message : text("genericError"));
        });
    },
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [onDone, apiMsg, text],
  );

  async function submit(e: FormEvent) {
    e.preventDefault();
    setFields({});
    setFormError(null);
    setJob(null);
    const f: Record<string, string> = {};
    if (!param) f.param = t("Please choose the setting to change.");
    if (!value.trim()) f.value = t("Please give the new value.");
    if (!reason.trim()) f.reason = t("A reason is required.");
    const who = (email ?? by).trim();
    if (!who) f.requested_by = t("Please type your name or ID.");
    if (Object.keys(f).length) {
      setFields(f);
      return;
    }
    if (!email) rememberName(who);
    setRunning(true);
    try {
      const a = await gov.requestChange({
        param,
        value: value.trim(),
        requested_by: who,
        reason: reason.trim(),
        activate,
        role,
        approved_by: email ? undefined : approvedBy.trim() || undefined,
      });
      setJob({ job_id: a.job_id, status: a.status ?? "RUNNING" });
      poll(a.job_id);
    } catch (err) {
      setRunning(false);
      if (err instanceof ApiError && Object.keys(err.fields).length) setFields(err.fields);
      else setFormError(err instanceof ApiError ? err.message : text("genericError"));
    }
  }

  const done = job && String(job.status).toUpperCase() === "COMPLETED" ? job : null;
  const rec = (done?.result ?? null) as (ChangeRecord & { message?: string }) | null;

  return (
    <section className="panel flex flex-col gap-4 p-6" aria-labelledby="change-title">
      <h2 id="change-title" className="m-0 text-[22px] font-extrabold">
        {t("Ask for a change")}
      </h2>
      <p className="m-0 max-w-[760px] text-[15px] leading-relaxed text-ink-body">
        {t("A change never edits the current settings: AEGIS saves a new version and keeps the old one. It then runs a safety test (the original data is checked again with the old and the new settings, a few seconds) and records everything in the change log.")}
      </p>
      {!allowed ? (
        <ReadOnlyNote perm="settings.request" />
      ) : (
        <form onSubmit={submit} noValidate className="flex flex-col gap-4">
          <div className="grid grid-cols-1 gap-4 lg:grid-cols-[minmax(0,2fr)_minmax(0,1fr)]">
            <SelectField
              id="chg-param"
              label={t("Setting to change")}
              value={param}
              onChange={(e) => setParam(e.target.value)}
              disabled={running}
              error={fields.param}
              hint={current ? t("Today: {value} · {setting}", { value: vt(current.value), setting: current.setting === current.param ? current.param : `${current.setting} (${current.param})` }) : undefined}
            >
              <option value="">{t("Choose a setting…")}</option>
              <optgroup label={t("Key limits")}>
                {settings.thresholds.map((x) => (
                  <option key={x.param} value={x.param}>
                    {t("{name} (today {value})", { name: settingLabel(x.param, x.setting), value: vt(x.value) })}
                  </option>
                ))}
              </optgroup>
              {others.length > 0 && (
                <optgroup label={t("Other settings")}>
                  {others.map((x) => (
                    <option key={x.param} value={x.param}>
                      {t("{name} (today {value})", { name: settingLabel(x.param, x.setting), value: vt(x.value) })}
                    </option>
                  ))}
                </optgroup>
              )}
            </SelectField>
            <TextField
              id="chg-value"
              label={t("New value")}
              value={value}
              onChange={(e) => setValue(e.target.value)}
              disabled={running}
              error={fields.value}
              placeholder={current ? t("e.g. {value}", { value: vt(current.value) }) : ""}
              autoComplete="off"
            />
          </div>
          <TextArea
            id="chg-reason"
            label={t("Why is this change needed?")}
            value={reason}
            onChange={(e) => setReason(e.target.value)}
            disabled={running}
            error={fields.reason}
            placeholder={t("e.g. Too many false alarms on the credit gap")}
          />
          <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
            {email ? (
              <div className="flex flex-col gap-1 lg:col-span-2">
                <RecordedAs email={email} />
                {(fields.requested_by || fields.approved_by) && (
                  <span role="alert" className="text-[13px] font-semibold text-accent">
                    {fields.requested_by || fields.approved_by}
                  </span>
                )}
              </div>
            ) : (
              <>
            <TextField
              id="chg-by"
              label={t("Your name or ID")}
              value={by}
              onChange={(e) => setBy(e.target.value)}
              disabled={running}
              error={fields.requested_by}
              autoComplete="off"
            />
            <TextField
              id="chg-approved"
              label={t("Approved by (control owner)")}
              value={approvedBy}
              onChange={(e) => setApprovedBy(e.target.value)}
              disabled={running}
              error={fields.approved_by}
              hint={t("Optional. The name of the control owner who approved this change; written in the change log.")}
              autoComplete="off"
            />
              </>
            )}
            <p className="m-0 rounded-xl bg-chip px-4 py-3 text-[15px] lg:col-span-2">
              {t("Four-eyes rule: the new version is not used until another person with the Approver role approves it in the change log below.")}
            </p>
          </div>
          {formError && <ErrorBox message={formError} />}
          <div>
            <button type="submit" disabled={running} className="btn-primary disabled:opacity-60">
              {running ? t("Checking the change…") : t("Ask for this change")}
            </button>
          </div>
          {running && (
            <p role="status" className="m-0 text-[15px] text-ink-muted">
              {job?.message ? apiMsg(job.message) : t("The settings change is being checked.")}
            </p>
          )}
        </form>
      )}
      {rec && (
        <div role="status" className="flex flex-col gap-1 rounded-xl bg-done-bg px-4 py-3">
          <span className="text-[15px] font-semibold text-done">{done?.message ?? rec.message ? apiMsg((done?.message ?? rec.message)!) : t("The change is recorded.")}</span>
          <span className="text-sm">
            {t("{name}: {old} → {new} · version {ov} → {nv}", { name: settingLabel(rec.param), old: vt(rec.old_value), new: vt(rec.new_value), ov: rec.old_version, nv: rec.new_version })}
            {" · "}
            {rec.activated ? t("now in use") : t("saved, not in use")}
          </span>
          {rec.non_regression?.message && (
            <span className="auditor">
              {t("Safety test: {message}", { message: "" })}
              <OriginalText>{rec.non_regression.message}</OriginalText>
            </span>
          )}
        </div>
      )}
      <span className="auditor">{t("Official: {term} · change request (FR-GOV-03)", { term: official("term", "governance") })}</span>
    </section>
  );
}

/* ---------------------------------------------------------------- roll back */
function RollBack({ profiles, onDone }: { profiles: ProfilesAnswer; onDone: () => void }) {
  const { role } = useRole();
  const { can } = useAccess();
  const { email } = useIdentity();
  const { t, text, apiMsg, fmt } = useT();
  const allowed = can("settings.approve");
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
    if (!version) f.version = t("Please choose the settings version to make active.");
    const who = (email ?? by).trim();
    if (!who) f.by = t("Please type your name or ID.");
    if (!reason.trim()) f.reason = t("A reason is required.");
    if (Object.keys(f).length) {
      setFields(f);
      return;
    }
    if (!email) rememberName(who);
    setBusy(true);
    try {
      const r = await gov.activate({ version, by: who, reason: reason.trim(), role });
      setMsg(r.message ? apiMsg(r.message) : t("Version {v} is now active.", { v: version }));
      setVersion("");
      setReason("");
      onDone();
    } catch (err) {
      if (err instanceof ApiError && Object.keys(err.fields).length) setFields(err.fields);
      else setError(err instanceof ApiError ? err.message : text("genericError"));
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="panel flex flex-col gap-4 p-6" aria-labelledby="rollback-title">
      <h2 id="rollback-title" className="m-0 text-[22px] font-extrabold">
        {t("Go back to an older settings version")}
      </h2>
      <p className="m-0 max-w-[760px] text-[15px] leading-relaxed text-ink-body">
        {t("Choose another saved version to use from now on. Nothing is deleted: the switch is written down with who you are and reason.")}
      </p>
      {msg && (
        <p role="status" className="m-0 text-[15px] font-semibold text-done">
          {msg}
        </p>
      )}
      {choices.length === 0 ? (
        <p className="m-0 rounded-xl bg-chip px-4 py-3 text-[15px]">
          {t("There is only one settings version (version {v}), so there is nothing to go back to.", { v: profiles.active.version ?? "—" })}
        </p>
      ) : !allowed ? (
        <ReadOnlyNote perm="settings.approve" />
      ) : (
        <form onSubmit={submit} noValidate className="flex flex-col gap-4">
          <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
            <SelectField id="rb-version" label={t("Version to use")} value={version} onChange={(e) => setVersion(e.target.value)} error={fields.version ?? fields.path} disabled={busy}>
              <option value="">{t("Choose a version…")}</option>
              {choices.map((v) => (
                <option key={v.path} value={v.version}>
                  {v.effective_date ? t("Version {v} (from {date})", { v: v.version, date: fmt.date(v.effective_date) }) : t("Version {v}", { v: v.version })}
                </option>
              ))}
            </SelectField>
            {email ? (
              <div className="flex flex-col gap-1 lg:pt-[26px]">
                <RecordedAs email={email} />
                {fields.by && (
                  <span role="alert" className="text-[13px] font-semibold text-accent">
                    {fields.by}
                  </span>
                )}
              </div>
            ) : (
              <TextField id="rb-by" label={t("Your name or ID")} value={by} onChange={(e) => setBy(e.target.value)} error={fields.by} disabled={busy} autoComplete="off" />
            )}
          </div>
          <TextArea id="rb-reason" label={t("Why go back?")} value={reason} onChange={(e) => setReason(e.target.value)} error={fields.reason} disabled={busy} />
          {error && <ErrorBox message={error} />}
          <div>
            <button type="submit" disabled={busy} className="btn-primary disabled:opacity-60">
              {busy ? t("Switching…") : t("Use this version")}
            </button>
          </div>
        </form>
      )}
      <span className="auditor">{t("Official: activate profile version (roll back)")}</span>
    </section>
  );
}

/* ---------------------------------------------------------------- four-eyes approval (V2) */
/** Status chip of a change and, while it waits, Approve / Reject for a person with settings.approve. */
function Approval({ change, onDone }: { change: ChangeRecord; onDone: () => void }) {
  const { t, apiMsg, text, fmt } = useT();
  const { can, why } = useAccess();
  const { email } = useIdentity();
  const [mode, setMode] = useState<"view" | "approve" | "reject">("view");
  const [reason, setReason] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [fieldError, setFieldError] = useState<string | null>(null);
  const [msg, setMsg] = useState<string | null>(null);
  const a = change.approval;
  const status = a?.status ?? null;
  if (!status) return null;
  const own = !!email && !!change.requested_by && change.requested_by.toLowerCase() === email.toLowerCase();
  const allowed = can("settings.approve");

  async function decide(kind: "approve" | "reject") {
    setError(null);
    setFieldError(null);
    if (kind === "reject" && !reason.trim()) {
      setFieldError(t("A reason is required."));
      return;
    }
    setBusy(true);
    try {
      const r = kind === "approve" ? await approvals.approve(change.change_id, reason.trim()) : await approvals.reject(change.change_id, reason.trim());
      setMsg(r.message ? apiMsg(r.message) : kind === "approve" ? t("Change approved.") : t("Change rejected."));
      setMode("view");
      onDone();
    } catch (err) {
      if (err instanceof ApiError && err.fields.reason) setFieldError(err.fields.reason);
      else setError(err instanceof ApiError ? err.message : text("genericError"));
    } finally {
      setBusy(false);
    }
  }

  const chip =
    status === "approved"
      ? { cls: "bg-done-bg text-done", txt: t("Approved") }
      : status === "rejected"
        ? { cls: "bg-accent-soft text-accent", txt: t("Rejected") }
        : status === "waiting"
          ? { cls: "bg-soon-bg text-soon", txt: t("Waiting for approval") }
          : { cls: "bg-chip text-ink", txt: t("Before the four-eyes rule") };

  return (
    <div className="flex flex-col gap-2">
      <span className="flex flex-wrap items-center gap-2 text-sm">
        <span className={`rounded-full px-2.5 py-0.5 text-xs font-semibold ${chip.cls}`}>{chip.txt}</span>
        {a?.by && (status === "approved" || status === "rejected") && (
          <span className="text-ink-muted">
            {t("by {name}", { name: a.by })}
            {a.at ? `, ${fmt.when(a.at)}` : ""}
            {a.reason ? (
              <>
                {" – "}
                <OriginalText>{a.reason}</OriginalText>
              </>
            ) : null}
          </span>
        )}
      </span>
      {msg && (
        <p role="status" className="m-0 text-[15px] font-semibold text-done">
          {msg}
        </p>
      )}
      {status === "waiting" && mode === "view" && (
        <div className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            className="btn-primary min-h-[44px] px-4 py-2 text-[15px] disabled:cursor-not-allowed disabled:opacity-60"
            disabled={!allowed || own}
            title={!allowed ? why("settings.approve") : own ? t("You asked for this change, so another approver must decide on it (four-eyes rule).") : undefined}
            onClick={() => setMode("approve")}
          >
            <LockIcon show={!allowed || own} />
            {t("Approve")}
          </button>
          <button
            type="button"
            className="btn-secondary min-h-[44px] px-4 py-2 text-[15px] disabled:cursor-not-allowed disabled:opacity-60"
            disabled={!allowed || own}
            title={!allowed ? why("settings.approve") : own ? t("You asked for this change, so another approver must decide on it (four-eyes rule).") : undefined}
            onClick={() => setMode("reject")}
          >
            {t("Reject")}
          </button>
          {!allowed && <span className="text-[13px] text-ink-muted">{why("settings.approve")}</span>}
          {allowed && own && <span className="text-[13px] text-ink-muted">{t("You asked for this change, so another approver must decide on it (four-eyes rule).")}</span>}
        </div>
      )}
      {status === "waiting" && mode !== "view" && (
        <form
          className="flex flex-col gap-3 rounded-xl bg-page p-4"
          noValidate
          onSubmit={(e) => {
            e.preventDefault();
            void decide(mode);
          }}
        >
          <TextArea
            id={`appr-${change.change_id}`}
            label={mode === "approve" ? t("Note (optional)") : t("Why do you reject it?")}
            value={reason}
            onChange={(e) => setReason(e.target.value)}
            error={fieldError}
            disabled={busy}
          />
          {error && <ErrorBox message={error} />}
          <div className="flex flex-wrap gap-2">
            <button type="submit" className="btn-primary min-h-[44px] px-4 py-2 text-[15px] disabled:opacity-60" disabled={busy}>
              {busy ? t("Saving…") : mode === "approve" ? t("Approve and put in use") : t("Reject the change")}
            </button>
            <button type="button" className="btn-secondary min-h-[44px] px-4 py-2 text-[15px]" disabled={busy} onClick={() => setMode("view")}>
              {t("Cancel")}
            </button>
          </div>
        </form>
      )}
    </div>
  );
}

function LockIcon({ show }: { show: boolean }) {
  if (!show) return null;
  return (
    <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true" className="shrink-0">
      <rect x="4" y="11" width="16" height="10" rx="2" />
      <path d="M8 11V7a4 4 0 0 1 8 0v4" />
    </svg>
  );
}

/* ---------------------------------------------------------------- page */
/** Online demo (D-064): the change and roll-back forms are replaced by this note. */
function OnlineSettingsNote() {
  const { t } = useT();
  return (
    <section className="panel flex flex-col gap-3 p-6" aria-labelledby="change-title">
      <h2 id="change-title" className="m-0 text-[22px] font-extrabold">
        {t("Ask for a change")}
      </h2>
      <p className="m-0 rounded-xl bg-chip px-4 py-3 text-[15px]">
        {t("Settings can only be changed on the team PC. On this online demo you can see the settings in use and every change made so far.")}
      </p>
      <span className="auditor">{t("Official: Governance · change request and roll back are switched off online (D-064)")}</span>
    </section>
  );
}

export default function Settings() {
  const { session } = useSession();
  const canManageUsers = useAccess().can("users.manage");
  const { t, tn, tr, label, text, screen, lang, fmt } = useT();
  const vt = (v: unknown) => valueText(v, lang);
  const settingLabel = settingLabelIn(label);
  const formatWhen = fmt.when;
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
        setError(e instanceof ApiError ? e.message : text("genericError"));
      });
    return () => ctrl.abort();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [tick]);

  const active = settings?.active;
  const cq = controlQ.trim().toLowerCase();
  const shownControls = (catalogue?.controls ?? []).filter(
    (k) => !cq || Object.values(k).some((v) => typeof v === "string" && v.toLowerCase().includes(cq)),
  );
  const otherVersions = useMemo(() => profiles?.versions.length ?? 0, [profiles]);

  return (
    <>
      <PageHeader title={screen("settings")} purpose={t("The settings AEGIS uses today, how to ask for a change, and every change made so far.")} />
      {error && <ErrorBox message={error} onRetry={reload} />}
      {!error && !settings && (
        <div className="panel">
          <Loading text={t("Loading the settings…")} />
        </div>
      )}
      {!error && settings && profiles && (
        <>
          <section className="panel flex flex-col gap-4 p-6" aria-labelledby="active-title">
            <div className="flex flex-wrap items-baseline justify-between gap-3">
              <h2 id="active-title" className="m-0 text-[22px] font-extrabold">
                {t("Settings in use: version {v}", { v: active?.version ?? settings.version ?? "—" })}
              </h2>
              <span className="rounded-full bg-done-bg px-3 py-1.5 text-[13px] font-semibold text-done">{t("In use")}</span>
            </div>
            <p className="m-0 text-[15px] text-ink-body">
              {active?.set_at ? (
                <>
                  {active.set_by
                    ? t("Made active {when} by {name}", { when: formatWhen(active.set_at), name: active.set_by })
                    : t("Made active {when}", { when: formatWhen(active.set_at) })}
                  {active.reason ? (
                    <>
                      {lang === "fr" ? " : " : ": "}
                      <OriginalText>{active.reason}</OriginalText>
                    </>
                  ) : (
                    "."
                  )}
                </>
              ) : (
                t("These are the original settings delivered with AEGIS; nobody has changed them.")
              )}{" "}
              {tn(otherVersions, "{n} version is saved.", "{n} versions are saved.")}
            </p>
            <h3 className="m-0 mt-2 text-[17px] font-extrabold">{t("Key limits")}</h3>
            <LimitsTable rows={settings.thresholds} caption={t("Key limits of the settings in use")} />
            <span className="auditor break-words">
              {text("auditorPrefix")} {t("profile {id} v{v} · file {file} · source {source}", { id: settings.profile_id, v: settings.version, file: active?.path ?? "—", source: active?.source ?? "—" })}
              {active?.change_id ? t(" · change {id}", { id: active.change_id }) : ""}
            </span>
          </section>

          {changesOff ? <OnlineSettingsNote /> : <ChangeForm settings={settings} onDone={reload} />}

          <section className="panel flex flex-col gap-3 p-6" aria-labelledby="log-title">
            <h2 id="log-title" className="m-0 text-[22px] font-extrabold">
              {t("Change log")}
            </h2>
            {!changes || changes.length === 0 ? (
              <p className="m-0 text-[15px] text-ink-muted">{t("No change yet: the settings are still the original version.")}</p>
            ) : (
              <ul className="m-0 flex list-none flex-col gap-3 p-0">
                {changes.map((c) => (
                  <li key={c.change_id} className="flex flex-col gap-1 border-t border-chip pt-3">
                    <span className="text-[15px]">
                      <span className="font-semibold">{formatWhen(c.at)}</span> ·{" "}
                      {tr("{name} changed {setting} from {old} to {new}", {
                        name: c.requested_by ?? "—",
                        setting: <span className="font-semibold">{settingLabel(c.param)}</span>,
                        old: vt(c.old_value),
                        new: vt(c.new_value),
                      })}
                    </span>
                    <span className="text-sm text-ink-body">
                      {t("Why: {reason}", { reason: "" })}
                      {c.reason ? <OriginalText>{c.reason}</OriginalText> : "—"}
                    </span>
                    <span className="flex flex-wrap items-center gap-2 text-sm">
                      <span>
                        {t("Version {a} → {b}", { a: c.old_version, b: c.new_version })}
                      </span>
                      <span
                        className={`rounded-full px-2.5 py-0.5 text-xs font-semibold ${
                          c.non_regression?.result === "PASS" ? "bg-done-bg text-done" : "bg-soon-bg text-soon"
                        }`}
                      >
                        {c.non_regression?.result === "PASS" ? t("Safety test: passed") : c.non_regression?.result === "FAIL" ? t("Safety test: failed") : t("Safety test: not run")}
                      </span>
                      <span className="rounded-full bg-chip px-2.5 py-0.5 text-xs font-semibold">{c.activated ? t("Put in use") : t("Not put in use")}</span>
                    </span>
                    {!changesOff && <Approval change={c} onDone={reload} />}
                    {c.non_regression?.message && (
                      <span className="auditor">
                        <OriginalText>{c.non_regression.message}</OriginalText>
                      </span>
                    )}
                    <span className="auditor break-words">
                      {c.change_id} · {c.param} · {c.new_file} · <span className="font-mono">{c.new_file_sha256}</span>
                    </span>
                  </li>
                ))}
              </ul>
            )}
          </section>

          {!changesOff && <RollBack profiles={profiles} onDone={reload} />}

          {canManageUsers && <AccessManagement />}

          <ModelServiceCard />

          <StorageCard />

          <details className="card px-5 py-2">
            <summary className="min-h-[44px] cursor-pointer py-2.5 text-[15px] font-semibold">
              {catalogue ? t("For auditors: the list of controls ({n}) and every setting", { n: catalogue.controls.length }) : t("For auditors: the list of controls and every setting")}
            </summary>
            {catalogue && (
              <div className="flex flex-col gap-3 pb-4">
                <p className="m-0 text-sm text-ink-muted">
                  {t("Control catalogue version {v} ({file}), in force from {date}, owner {owner}.", { v: catalogue.version, file: catalogue.file, date: catalogue.effective_date, owner: catalogue.owner_role })}
                </p>
                <div className="flex flex-col gap-1 sm:max-w-[420px]">
                  <label htmlFor="control-search" className="text-sm font-semibold">
                    {t("Search a control")}
                  </label>
                  <input
                    id="control-search"
                    type="search"
                    value={controlQ}
                    onChange={(e) => setControlQ(e.target.value)}
                    placeholder={t("ID, name, step or owner")}
                    className="min-h-[44px] rounded-[10px] border border-field bg-card px-3 py-2.5 text-base"
                  />
                  <span className="text-xs text-ink-muted" aria-live="polite">
                    {t("{shown} of {total} controls", { shown: shownControls.length, total: catalogue.controls.length })}
                  </span>
                </div>
                <div className="overflow-x-auto">
                  <table className="stack-sm w-full min-w-[760px] border-collapse text-sm">
                    <caption className="sr-only">{t("Control catalogue")}</caption>
                    <thead>
                      <tr className="text-left text-xs text-ink-muted">
                        <th scope="col" className="border-b border-line p-2 font-semibold">{t("Control")}</th>
                        <th scope="col" className="border-b border-line p-2 font-semibold">
                          {t("What it makes sure")} <OriginalTextTag />
                        </th>
                        <th scope="col" className="border-b border-line p-2 font-semibold">{t("Step")}</th>
                        <th scope="col" className="border-b border-line p-2 font-semibold">{t("If it fails")}</th>
                        <th scope="col" className="border-b border-line p-2 font-semibold">{t("Owner")}</th>
                      </tr>
                    </thead>
                    <tbody>
                      {shownControls.map((k) => (
                        <tr key={k.id} className="align-top">
                          <th scope="row" className="border-b border-chip p-2 text-left font-semibold">
                            {k.id}
                            {(() => {
                              const n = controlNameFor(k, lang);
                              return (
                                <span lang={n.lang} className="block text-xs font-normal text-ink-muted">
                                  {n.text}
                                </span>
                              );
                            })()}
                          </th>
                          <td data-label={t("What it makes sure")} lang="en" className="border-b border-chip p-2">
                            {k.objective}
                            {k.threshold && <span className="block text-xs text-ink-muted">{t("Limit: {value}", { value: k.threshold })}</span>}
                          </td>
                          <td data-label={t("Step")} lang="en" className="border-b border-chip p-2">{k.stage}</td>
                          <td data-label={t("If it fails")} lang="en" className="border-b border-chip p-2">{k.on_failure}</td>
                          <td data-label={t("Owner")} className="border-b border-chip p-2">{k.owner}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
                {settings.content && (
                  <details className="rounded-xl border border-line px-4 py-2">
                    <summary className="min-h-[44px] cursor-pointer py-2.5 text-sm font-semibold">{t("Every setting of version {v} (read-only)", { v: settings.version })}</summary>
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
