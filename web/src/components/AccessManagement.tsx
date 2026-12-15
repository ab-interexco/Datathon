/**
 * Settings → "Access management" (V2, D-076 / D-078). Shown only with the users.manage permission.
 * People can be deactivated or deleted (D-081; the history is kept). A person an administrator adds signs in by typing that
 * email (no password, no link). The server checks every rule; this page only helps.
 */
import { useCallback, useEffect, useState, type FormEvent } from "react";
import { ApiError, auth, type AccountUser, type RoleInfo, type UsersAnswer } from "../lib/api";
import { accountRoleHelp, accountRoleLabel, RoleChips, useIdentity } from "../lib/identity";
import { useT } from "../lib/i18n";
import { ErrorBox, Loading } from "./States";



/* ------------------------------------------------------------------ role checkboxes */
function RolePicker({
  idBase,
  roles,
  value,
  onChange,
  adminRole,
  canGiveAdmin,
  disabled,
  error,
}: {
  idBase: string;
  roles: RoleInfo[];
  value: string[];
  onChange: (v: string[]) => void;
  adminRole: string;
  canGiveAdmin: boolean;
  disabled?: boolean;
  error?: string | null;
}) {
  const { t, lang } = useT();
  return (
    <fieldset className="m-0 flex min-w-0 flex-col gap-2 border-0 p-0" aria-describedby={error ? `${idBase}-error` : undefined}>
      <legend className="mb-1 p-0 text-sm font-semibold">{t("Roles")}</legend>
      <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
        {roles.map((r) => {
          const isAdmin = r.name === adminRole;
          const off = disabled || (isAdmin && !canGiveAdmin);
          const checked = value.includes(r.name);
          return (
            <label
              key={r.name}
              className={`flex min-h-[44px] items-start gap-3 rounded-xl border px-3 py-2.5 ${checked ? "border-ink" : "border-line"} ${off ? "cursor-not-allowed opacity-60" : "cursor-pointer"}`}
              title={isAdmin && !canGiveAdmin ? t("Only the superadmin can give or remove the administrator role.") : undefined}
            >
              <input
                type="checkbox"
                className="mt-0.5 h-5 w-5 shrink-0 accent-ink"
                checked={checked}
                disabled={off}
                onChange={(e) => onChange(e.target.checked ? [...value, r.name] : value.filter((x) => x !== r.name))}
              />
              <span className="flex min-w-0 flex-col">
                <span className="text-[15px] font-semibold">{accountRoleLabel(r.name, lang)}</span>
                <span className="text-xs text-ink-muted">{accountRoleHelp(r.name, lang, r.description)}</span>
                {isAdmin && !canGiveAdmin && <span className="text-xs text-ink-muted">{t("Only the superadmin can give this role.")}</span>}
              </span>
            </label>
          );
        })}
      </div>
      {error && (
        <span id={`${idBase}-error`} role="alert" className="text-[13px] font-semibold text-accent">
          {error}
        </span>
      )}
    </fieldset>
  );
}

/* ------------------------------------------------------------------ add a user */
function AddUser({ data, onAdded }: { data: UsersAnswer; onAdded: (message: string) => void }) {
  const { t, text, apiMsg } = useT();
  const { isSuperadmin } = useIdentity();
  const canGiveAdmin = data.can_grant_admin ?? isSuperadmin;
  const adminRole = data.admin_role ?? "admin";
  const [email, setEmail] = useState("");
  const [roles, setRoles] = useState<string[]>(data.default_roles ?? ["viewer"]);
  const [fields, setFields] = useState<Record<string, string>>({});
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const domains = data.allowed_domains ?? [];

  async function submit(e: FormEvent) {
    e.preventDefault();
    if (busy) return;
    setFields({});
    setError(null);
    const value = email.trim().toLowerCase();
    const f: Record<string, string> = {};
    if (!value || !/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(value)) f.email = t("Please type a valid email address, for example first.last@{domain}.", { domain: domains[0] ?? "societe-generale.fr" });
    else if (domains.length && !domains.some((d) => value.endsWith(`@${d.toLowerCase()}`)))
      f.email = t("Only addresses ending in {domains} can have an AEGIS account.", { domains: domains.map((d) => `@${d}`).join(", ") });
    if (!roles.length) f.roles = t("Choose at least one role.");
    if (Object.keys(f).length) {
      setFields(f);
      return;
    }
    setBusy(true);
    try {
      const out = await auth.addUser(value, roles);
      onAdded(out.message ? apiMsg(out.message) : t("{email} can now sign in to AEGIS by typing this email address.", { email: out.user?.email ?? value }));
      setEmail("");
      setRoles(data.default_roles ?? ["viewer"]);
    } catch (err) {
      if (err instanceof ApiError && Object.keys(err.fields).length) setFields(err.fields);
      else setError(err instanceof ApiError ? err.message : text("genericError"));
    } finally {
      setBusy(false);
    }
  }

  return (
    <form onSubmit={submit} noValidate className="flex flex-col gap-4 rounded-card border border-line p-4" aria-labelledby="add-user-title">
      <h3 id="add-user-title" className="m-0 text-[17px] font-extrabold">
        {t("Add a person")}
      </h3>
      <div className="flex flex-col gap-1 sm:max-w-[460px]">
        <label htmlFor="new-user-email" className="text-sm font-semibold">
          {t("Work email")}
        </label>
        <input
          id="new-user-email"
          type="email"
          inputMode="email"
          autoComplete="off"
          value={email}
          onChange={(e) => setEmail(e.target.value)}
          placeholder={t("first.last@{domain}", { domain: domains[0] ?? "societe-generale.fr" })}
          aria-invalid={fields.email ? true : undefined}
          aria-describedby={fields.email ? "new-user-email-error" : "new-user-email-hint"}
          disabled={busy}
          className={`min-h-[44px] w-full rounded-[10px] border bg-card px-3 py-2.5 text-base ${fields.email ? "border-accent" : "border-field"}`}
        />
        {fields.email ? (
          <span id="new-user-email-error" role="alert" className="text-[13px] font-semibold text-accent">
            {fields.email}
          </span>
        ) : (
          <span id="new-user-email-hint" className="text-xs text-ink-muted">
            {domains.length ? t("Only {domains} addresses.", { domains: domains.map((d) => `@${d}`).join(", ") }) : ""}
          </span>
        )}
      </div>
      <RolePicker idBase="new-user-roles" roles={data.roles} value={roles} onChange={setRoles} adminRole={adminRole} canGiveAdmin={canGiveAdmin} disabled={busy} error={fields.roles} />
      {error && <ErrorBox message={error} />}
      <div>
        <button type="submit" className="btn-primary disabled:opacity-60" disabled={busy}>
          {busy ? t("Adding…") : t("Add this person")}
        </button>
      </div>
    </form>
  );
}

/* ------------------------------------------------------------------ one person */
function UserRow({
  u,
  data,
  onChanged,
}: {
  u: AccountUser;
  data: UsersAnswer;
  onChanged: (message: string | null) => void;
}) {
  const { t, fmt, text, apiMsg } = useT();
  const { email: me, isSuperadmin: superFromMe } = useIdentity();
  const iAmSuper = data.can_grant_admin ?? superFromMe;
  const adminRole = data.admin_role ?? "admin";
  const isSuper = u.is_superadmin === true || (!!data.superadmin_email && u.email === data.superadmin_email);
  const you = data.you ?? me;
  const isSelf = !!you && u.email.toLowerCase() === you.toLowerCase();
  const isAdminRow = u.roles.includes(adminRole);
  const protectedAdmin = isAdminRow && !iAmSuper; // only the superadmin acts on administrators
  const [mode, setMode] = useState<"view" | "roles" | "confirm-off" | "confirm-delete">("view");
  const [gone, setGone] = useState(false);
  // D-081: never the superadmin or yourself (locked rows); administrators only by the superadmin
  const canDelete = !isSuper && !isSelf && (!isAdminRow || iAmSuper);
  const [roles, setRoles] = useState<string[]>(u.roles);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const run = async (fn: () => Promise<{ message?: string | null } | unknown>) => {
    setBusy(true);
    setError(null);
    try {
      const out = (await fn()) as { message?: string | null } | undefined;
      setMode("view");
      onChanged(out?.message ? apiMsg(out.message) : null);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : text("genericError"));
    } finally {
      setBusy(false);
    }
  };

  const lockReason = isSuper
    ? t("The superadmin account is locked: it always keeps every right.")
    : isSelf
      ? t("You cannot change your own roles or deactivate your own account. Ask another administrator.")
      : null;

  if (gone) return null;

  return (
    <li className={`flex flex-col gap-3 border-t border-chip py-4 ${u.active ? "" : "opacity-80"}`}>
      <div className="flex flex-wrap items-start justify-between gap-x-4 gap-y-2">
        <div className="flex min-w-0 flex-col gap-1.5">
          <span className="flex flex-wrap items-center gap-2">
            <b className="break-all text-[15px]">{u.email}</b>
            {isSuper && <span className="rounded-full bg-ink px-2 py-0.5 text-xs font-semibold text-white">{t("Superadmin")}</span>}
            {isSelf && <span className="rounded-full bg-chip px-2 py-0.5 text-xs font-semibold">{t("You")}</span>}
            <span className={`rounded-full px-2 py-0.5 text-xs font-semibold ${u.active ? "bg-done-bg text-done" : "bg-accent-soft text-accent"}`}>
              {u.active ? t("Active") : t("Deactivated")}
            </span>
          </span>
          <RoleChips roles={u.roles} />
          <span className="text-[13px] text-ink-muted">
            {u.last_sign_in_at ? t("Last sign-in {when}", { when: fmt.when(u.last_sign_in_at) }) : t("Never signed in")}
          </span>
        </div>
        {lockReason ? (
          <span className="flex max-w-[320px] items-center gap-1.5 text-[13px] text-ink-muted">
            <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true" className="shrink-0">
              <rect x="4" y="11" width="16" height="10" rx="2" />
              <path d="M8 11V7a4 4 0 0 1 8 0v4" />
            </svg>
            {lockReason}
          </span>
        ) : (
          mode === "view" && (
            <div className="flex flex-wrap gap-2">
              <button type="button" className="btn-secondary min-h-[44px] px-3.5 py-2 text-sm" disabled={busy} onClick={() => { setRoles(u.roles); setMode("roles"); }}>
                {t("Edit roles")}
              </button>
              {u.active ? (
                <>
                  <button
                    type="button"
                    className="btn-secondary min-h-[44px] border-accent px-3.5 py-2 text-sm text-accent disabled:cursor-not-allowed disabled:opacity-60"
                    disabled={busy || protectedAdmin}
                    title={protectedAdmin ? t("Only the superadmin can deactivate an administrator.") : undefined}
                    onClick={() => setMode("confirm-off")}
                  >
                    {t("Deactivate")}
                  </button>
                </>
              ) : (
                <button type="button" className="btn-secondary min-h-[44px] px-3.5 py-2 text-sm" disabled={busy} onClick={() => run(() => auth.updateUser(u.email, { active: true }))}>
                  {busy ? t("Saving…") : t("Reactivate")}
                </button>
              )}
              {canDelete && (
                <button
                  type="button"
                  className="btn-secondary min-h-[44px] border-accent bg-accent-soft px-3.5 py-2 text-sm text-accent disabled:opacity-60"
                  disabled={busy}
                  onClick={() => setMode("confirm-delete")}
                >
                  {t("Delete")}
                </button>
              )}
            </div>
          )
        )}
      </div>

      {mode === "roles" && (
        <form
          className="flex flex-col gap-3 rounded-xl bg-page p-4"
          onSubmit={(e) => {
            e.preventDefault();
            if (!roles.length) {
              setError(t("Choose at least one role."));
              return;
            }
            void run(() => auth.updateUser(u.email, { roles }));
          }}
        >
          <RolePicker idBase={`roles-${u.email}`} roles={data.roles} value={roles} onChange={setRoles} adminRole={adminRole} canGiveAdmin={iAmSuper} disabled={busy} />
          <div className="flex flex-wrap gap-2">
            <button type="submit" className="btn-primary min-h-[44px] px-4 py-2 text-[15px] disabled:opacity-60" disabled={busy}>
              {busy ? t("Saving…") : t("Save the roles")}
            </button>
            <button type="button" className="btn-secondary min-h-[44px] px-4 py-2 text-[15px]" disabled={busy} onClick={() => setMode("view")}>
              {t("Cancel")}
            </button>
          </div>
          <p className="m-0 text-xs text-ink-muted">{t("Changes apply at once, also to pages already open.")}</p>
        </form>
      )}

      {mode === "confirm-off" && (
        <div role="alertdialog" aria-labelledby={`off-${u.email}`} className="flex flex-col gap-3 rounded-xl border border-[#F5C2C7] bg-accent-soft p-4">
          <p id={`off-${u.email}`} className="m-0 text-[15px]">
            {t("Deactivate {email}? They are signed out at once and can no longer sign in. Nothing is deleted: you can reactivate them later.", { email: u.email })}
          </p>
          <div className="flex flex-wrap gap-2">
            <button
              type="button"
              className="btn-primary min-h-[44px] bg-accent px-4 py-2 text-[15px] hover:bg-accent disabled:opacity-60"
              disabled={busy}
              onClick={() => run(() => auth.updateUser(u.email, { active: false }))}
              autoFocus
            >
              {busy ? t("Saving…") : t("Yes, deactivate")}
            </button>
            <button type="button" className="btn-secondary min-h-[44px] bg-card px-4 py-2 text-[15px]" disabled={busy} onClick={() => setMode("view")}>
              {t("Cancel")}
            </button>
          </div>
        </div>
      )}
      {mode === "confirm-delete" && (
        <div role="alertdialog" aria-labelledby={`del-${u.email}`} className="flex flex-col gap-3 rounded-xl border border-accent bg-accent-soft p-4">
          <p id={`del-${u.email}`} className="m-0 text-[15px] font-semibold">
            {t("Delete {email}? They can no longer sign in. The history of their actions is kept.", { email: u.email })}
          </p>
          <div className="flex flex-wrap gap-2">
            <button type="button" className="btn-secondary min-h-[44px] bg-card px-4 py-2 text-[15px]" disabled={busy} onClick={() => setMode("view")} autoFocus>
              {t("Cancel")}
            </button>
            <button
              type="button"
              className="btn-primary min-h-[44px] bg-accent px-4 py-2 text-[15px] hover:bg-accent disabled:opacity-60"
              disabled={busy}
              onClick={() => run(() => auth.deleteUser(u.email).then((r) => { setGone(true); return r; }))}
            >
              {busy ? t("Deleting…") : t("Delete")}
            </button>
          </div>
        </div>
      )}
      {error && <ErrorBox message={error} />}
      {u.created_at && (
        <span className="auditor">
          {t("Added {when} by {name}", { when: fmt.when(u.created_at), name: u.created_by ?? "—" })}
          {u.updated_at ? ` · ${t("changed {when} by {name}", { when: fmt.when(u.updated_at), name: u.updated_by ?? "—" })}` : ""}
        </span>
      )}
    </li>
  );
}

/* ------------------------------------------------------------------ the section */
export function AccessManagement() {
  const { t, tn, text } = useT();
  const [data, setData] = useState<UsersAnswer | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [tick, setTick] = useState(0);
  const [notice, setNotice] = useState<string | null>(null);
  const reload = useCallback(() => setTick((n) => n + 1), []);

  useEffect(() => {
    const ctrl = new AbortController();
    setError(null);
    auth
      .users(ctrl.signal)
      .then(setData)
      .catch((e: unknown) => {
        if ((e as Error)?.name === "AbortError") return;
        setError(e instanceof ApiError ? e.message : text("genericError"));
      });
    return () => ctrl.abort();
  }, [tick, text]);

  const users = data ? [...data.users].sort((a, b) => Number(b.is_superadmin === true) - Number(a.is_superadmin === true) || Number(b.active) - Number(a.active) || a.email.localeCompare(b.email)) : [];

  return (
    <section className="panel flex flex-col gap-4 p-6" aria-labelledby="access-title">
      <div className="flex flex-col gap-1">
        <h2 id="access-title" className="m-0 text-[22px] font-extrabold">
          {t("Access management")}
        </h2>
        <p className="m-0 max-w-[760px] text-[15px] leading-relaxed text-ink-body">
          {t("Who can use AEGIS and what they may do. A person you add signs in by typing their email; there is no password. You can deactivate someone for a while or delete them; every change is written down and their past actions are kept.")}
        </p>
      </div>
      {error && <ErrorBox message={error} onRetry={reload} />}
      {!error && !data && <Loading text={t("Loading the people…")} />}
      {data && (
        <>
          {notice && (
            <p role="status" className="m-0 flex items-start gap-2.5 rounded-xl bg-done-bg px-4 py-3 text-[15px] font-semibold text-done">
              <span className="flex-1">{notice}</span>
              <button type="button" className="min-h-[28px] rounded-full px-2 text-sm font-semibold text-done underline" onClick={() => setNotice(null)}>
                {t("Hide")}
              </button>
            </p>
          )}
          <AddUser data={data} onAdded={(m) => { setNotice(m); reload(); }} />
          <div className="flex flex-col">
            <h3 className="m-0 pb-1 text-[17px] font-extrabold">{tn(users.length, "{n} person", "{n} people")}</h3>
            <ul className="m-0 flex list-none flex-col p-0">
              {users.map((u) => (
                <UserRow key={u.email} u={u} data={data} onChanged={(m) => { setNotice(m); reload(); }} />
              ))}
            </ul>
          </div>
          <span className="auditor">
            {t("A sign-in lasts {d} days on a browser. Known limit: typing an allowed email is identification, not proof of identity (D-078).", { d: data.session_days ?? "—" })}
          </span>
        </>
      )}
    </section>
  );
}
