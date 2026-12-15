/**
 * Online demo "public mode" (D-063) and the session flags of GET /api/session. Read once at start
 * (and again after sign-in). When the API is older or the call fails, the app behaves as on the team PC.
 *
 * V2 (D-076): the team passcode and the "Unlock editing" dialog are gone. What a person may change
 * comes from the roles of their account (lib/identity.tsx useAccess); useEditGate and LockMark now
 * take the permission a button needs. The server is always the real guard.
 */
import { useT } from "./i18n";
import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from "react";
import { api } from "./api";
import { useAccess, useIdentity } from "./identity";
import type { Permission } from "./words";

export interface SessionInfo {
  public_mode: boolean;
  banner: string | null;
  settings_changes_enabled: boolean;
  compare_available: boolean;
  /** Optional text for the sign-in page (from the server settings, when it sends one). */
  sign_in_text?: string | null;
}

/** Team PC (or an older API without /api/session): everything as today. */
const LOCAL: SessionInfo = {
  public_mode: false,
  banner: null,
  settings_changes_enabled: true,
  compare_available: true,
  sign_in_text: null,
};

interface SessionCtx {
  session: SessionInfo;
  refresh: () => Promise<void>;
}

const Ctx = createContext<SessionCtx>({ session: LOCAL, refresh: async () => {} });

function normalise(d: unknown): SessionInfo {
  if (!d || typeof d !== "object") return LOCAL;
  const b = d as Record<string, unknown>;
  const signInText =
    typeof b.sign_in_text === "string" && b.sign_in_text
      ? b.sign_in_text
      : typeof b.sign_in_note === "string" && b.sign_in_note
        ? b.sign_in_note
        : null;
  if (b.public_mode !== true) return { ...LOCAL, sign_in_text: signInText }; // nothing else changes on the team PC
  return {
    public_mode: true,
    banner: typeof b.banner === "string" && b.banner ? b.banner : null,
    settings_changes_enabled: b.settings_changes_enabled === true,
    compare_available: b.compare_available === true,
    sign_in_text: signInText,
  };
}

export function SessionProvider({ children }: { children: ReactNode }) {
  const [session, setSession] = useState<SessionInfo>(LOCAL);
  const { email } = useIdentity();

  const refresh = useCallback(async () => {
    try {
      setSession(normalise(await api.get<unknown>("/api/session")));
    } catch {
      setSession(LOCAL); // older API: no public mode
    }
  }, []);

  // read at start and whenever the signed-in person changes
  useEffect(() => {
    void refresh();
  }, [refresh, email]);

  const value = useMemo<SessionCtx>(() => ({ session, refresh }), [session, refresh]);
  return <Ctx.Provider value={value}>{children}</Ctx.Provider>;
}

export function useSession(): SessionCtx {
  return useContext(Ctx);
}

/**
 * For buttons that write: `if (guard()) return;` at the start of the click / submit handler.
 * `locked` is true when the person's roles do not give `perm`; `why` names the role needed
 * (use it as the button's title). The server refuses anyway; this only avoids a useless click.
 */
export function useEditGate(perm: Permission): { locked: boolean; guard: () => boolean; why: string } {
  const { can, why } = useAccess();
  const locked = !can(perm);
  const guard = useCallback(() => locked, [locked]);
  return { locked, guard, why: why(perm) };
}

/** Small lock icon put inside a write button when the person's roles do not allow it. */
export function LockMark({ perm }: { perm: Permission }) {
  const { can, why } = useAccess();
  const { t } = useT();
  if (can(perm)) return null;
  return (
    <>
      <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true" className="shrink-0">
        <rect x="4" y="11" width="16" height="10" rx="2" />
        <path d="M8 11V7a4 4 0 0 1 8 0v4" />
      </svg>
      <span className="sr-only"> {t("(not allowed: {why})", { why: why(perm) })}</span>
    </>
  );
}

/** Grey line under a locked button, so the reason is visible without hovering (touch screens too). */
export function NeedsRole({ perm, className = "" }: { perm: Permission; className?: string }) {
  const { can, why } = useAccess();
  if (can(perm)) return null;
  return <p className={`m-0 text-sm text-ink-muted ${className}`}>{why(perm)}</p>;
}
