/**
 * Who is using AEGIS (V2, D-076 / D-078): the signed-in AEGIS account, read from GET /api/auth/me.
 * There are no passwords and no links: a person signs in by typing the email an administrator added
 * (POST /api/auth/login); only active accounts get in. Every page needs a signed-in account; without it
 * the app goes to /sign-in and comes back to the page asked for.
 *
 * Roles and permissions only hide or disable buttons (useAccess): the server is the real guard.
 * If the API is older (no /api/auth/me), nothing is gated, as before.
 */
import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from "react";
import { api, ApiError, auth, SIGNIN_EVENT, type Me } from "./api";
import { useT } from "./i18n";
import { ACCOUNT_ROLES, PERMISSION_ROLES, type Permission } from "./words";
import { ACCOUNT_ROLES_FR } from "./words.v2.fr";

export interface IdentityState {
  /** false while GET /api/auth/me is pending */
  ready: boolean;
  /** false when the API has no accounts (older version): nothing is gated */
  supported: boolean;
  signedIn: boolean;
  email: string | null;
  roles: string[];
  permissions: string[];
  isSuperadmin: boolean;
}

interface IdentityCtx extends IdentityState {
  /** Sign in by email (POST /api/auth/login): only an active account an administrator added. */
  signIn: (email: string) => Promise<Me>;
  signOut: () => Promise<void>;
  refresh: () => Promise<void>;
}

const START: IdentityState = {
  ready: false,
  supported: true,
  signedIn: false,
  email: null,
  roles: [],
  permissions: [],
  isSuperadmin: false,
};
const SIGNED_OUT: IdentityState = { ...START, ready: true };

const Ctx = createContext<IdentityCtx>({
  ...START,
  signIn: async () => ({ email: "", roles: [], permissions: [] }),
  signOut: async () => {},
  refresh: async () => {},
});

function fromMe(d: Me | null | undefined): IdentityState {
  const email = typeof d?.email === "string" && d.email ? d.email : null;
  if (!email) return SIGNED_OUT;
  return {
    ready: true,
    supported: true,
    signedIn: true,
    email,
    roles: Array.isArray(d?.roles) ? d!.roles.map(String) : [],
    permissions: Array.isArray(d?.permissions) ? d!.permissions.map(String) : [],
    isSuperadmin: d?.is_superadmin === true,
  };
}

export function IdentityProvider({ children }: { children: ReactNode }) {
  const [st, setSt] = useState<IdentityState>(START);

  const refresh = useCallback(async () => {
    try {
      setSt(fromMe(await auth.me()));
    } catch (e) {
      if (e instanceof ApiError && (e.status === 404 || e.status === 405)) {
        // older API without accounts: nothing is gated
        setSt({ ...SIGNED_OUT, supported: false, signedIn: true, permissions: ["*"] });
      } else {
        setSt(SIGNED_OUT);
      }
    }
  }, []);

  useEffect(() => {
    void refresh();
  }, [refresh]);

  // Any API answer 401 ("Please sign in first"): back to the sign-in page.
  useEffect(() => {
    const on = () => setSt((s) => (s.supported ? SIGNED_OUT : s));
    window.addEventListener(SIGNIN_EVENT, on);
    return () => window.removeEventListener(SIGNIN_EVENT, on);
  }, []);

  const signIn = useCallback(async (email: string) => {
    const me = await auth.login(email);
    const next = fromMe(me);
    if (next.signedIn) setSt(next);
    else await refresh();
    return me;
  }, [refresh]);

  const signOut = useCallback(async () => {
    try {
      await api.post("/api/auth/logout", {});
    } catch {
      /* the cookie is gone or the server is down: the page still goes back to sign-in */
    } finally {
      setSt((s) => (s.supported ? SIGNED_OUT : s));
    }
  }, []);

  const value = useMemo<IdentityCtx>(() => ({ ...st, signIn, signOut, refresh }), [st, signIn, signOut, refresh]);
  return <Ctx.Provider value={value}>{children}</Ctx.Provider>;
}

export function useIdentity(): IdentityCtx {
  return useContext(Ctx);
}

/**
 * What the signed-in person may do (to hide or disable buttons; the server is the real guard).
 *   const { can, why } = useAccess();
 *   can("reviews.decide")  -> true / false
 *   why("reviews.decide")  -> "Needs the Reviewer role." (empty when allowed)
 */
export function useAccess(): { can: (p: Permission) => boolean; why: (p: Permission) => string; isAdmin: boolean } {
  const { permissions, isSuperadmin, supported } = useIdentity();
  const { t, lang } = useT();
  return useMemo(() => {
    const all = !supported || permissions.includes("*");
    const can = (p: Permission) => all || permissions.includes(p);
    const roleName = (code: string) => accountRoleLabel(code, lang);
    const why = (p: Permission) => {
      if (can(p)) return "";
      const roles = PERMISSION_ROLES[p] ?? ["admin"];
      const names = roles.map(roleName);
      if (names.length === 1) return t("Needs the {role} role. Ask an administrator if you need it.", { role: names[0] });
      return t("Needs the {roles} role. Ask an administrator if you need it.", {
        roles: names.slice(0, -1).join(", ") + (lang === "fr" ? " ou " : " or ") + names[names.length - 1],
      });
    };
    return { can, why, isAdmin: all || isSuperadmin || permissions.includes("users.manage") };
  }, [permissions, isSuperadmin, supported, t, lang]);
}

/** Name of an account role (viewer, reviewer, ...) in the given language; unknown codes as they are. */
export function accountRoleLabel(code: string, lang: "en" | "fr"): string {
  if (lang === "fr" && ACCOUNT_ROLES_FR[code]) return ACCOUNT_ROLES_FR[code]!.label;
  return ACCOUNT_ROLES.find((r) => r.code === code)?.label ?? code;
}
/** One-line description of an account role; `fallback` = the server's text for roles we do not know. */
export function accountRoleHelp(code: string, lang: "en" | "fr", fallback?: string | null): string {
  if (lang === "fr" && ACCOUNT_ROLES_FR[code]) return ACCOUNT_ROLES_FR[code]!.help;
  return ACCOUNT_ROLES.find((r) => r.code === code)?.help ?? fallback ?? "";
}

/** Small grey chips with the person's roles. */
export function RoleChips({ roles, className = "" }: { roles: string[]; className?: string }) {
  const { lang } = useT();
  if (!roles.length) return null;
  return (
    <span className={`flex flex-wrap gap-1 ${className}`}>
      {roles.map((r) => (
        <span key={r} className={`rounded-full px-2 py-0.5 text-xs font-semibold ${r === "admin" ? "bg-ink text-white" : "bg-chip text-ink"}`}>
          {accountRoleLabel(r, lang)}
        </span>
      ))}
    </span>
  );
}

/** Read-only line shown where a form used to ask for a name: "Recorded as <email>". */
export function RecordedAs({ email, className = "" }: { email: string; className?: string }) {
  const { tr } = useT();
  return (
    <p className={`m-0 flex min-h-[44px] flex-wrap items-center gap-x-1.5 text-[15px] text-ink-body ${className}`}>
      <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
        <circle cx="12" cy="8" r="4" />
        <path d="M4 21c1.5-4 4.5-6 8-6s6.5 2 8 6" />
      </svg>
      {/* one text run, so the sentence reads (and copies) as one line: "Recorded as <email>" */}
      <span className="min-w-0">{tr("Recorded as {email}", { email: <b className="break-all font-semibold text-ink">{email}</b> })}</span>
    </p>
  );
}
