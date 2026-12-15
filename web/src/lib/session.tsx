/**
 * Online demo "public mode" (D-063 / D-064). GET /api/session is read once at start (and after an
 * unlock). When the API is older or the call fails, the app behaves as on the team PC: nothing locked.
 * Any API answer 401 (editing locked) opens the "Unlock editing" dialog with the API message.
 */
import { useT } from "./i18n";
import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from "react";
import { api, LOCKED_EVENT } from "./api";
import { UnlockDialog } from "../components/UnlockDialog";

export interface SessionInfo {
  public_mode: boolean;
  can_edit: boolean;
  banner: string | null;
  settings_changes_enabled: boolean;
  compare_available: boolean;
  passcode_set?: boolean | null;
}

/** Team PC (or an older API without /api/session): everything as today. */
const LOCAL: SessionInfo = {
  public_mode: false,
  can_edit: true,
  banner: null,
  settings_changes_enabled: true,
  compare_available: true,
  passcode_set: null,
};

interface SessionCtx {
  session: SessionInfo;
  /** Online demo and editing not unlocked yet. */
  locked: boolean;
  refresh: () => Promise<void>;
  /** Open the unlock dialog (optional message from the API, shown as is). */
  askUnlock: (message?: string) => void;
}

const Ctx = createContext<SessionCtx>({ session: LOCAL, locked: false, refresh: async () => {}, askUnlock: () => {} });

function normalise(d: unknown): SessionInfo {
  if (!d || typeof d !== "object") return LOCAL;
  const b = d as Record<string, unknown>;
  if (b.public_mode !== true) return LOCAL; // nothing changes on the team PC
  return {
    public_mode: true,
    can_edit: b.can_edit === true,
    banner: typeof b.banner === "string" && b.banner ? b.banner : null,
    settings_changes_enabled: b.settings_changes_enabled === true,
    compare_available: b.compare_available === true,
    passcode_set: typeof b.passcode_set === "boolean" ? b.passcode_set : null,
  };
}

export function SessionProvider({ children }: { children: ReactNode }) {
  const [session, setSession] = useState<SessionInfo>(LOCAL);
  const [dialog, setDialog] = useState<{ open: boolean; message?: string }>({ open: false });

  const refresh = useCallback(async () => {
    try {
      setSession(normalise(await api.get<unknown>("/api/session")));
    } catch {
      setSession(LOCAL); // older API: no public mode
    }
  }, []);

  useEffect(() => {
    void refresh();
  }, [refresh]);

  const askUnlock = useCallback((message?: string) => setDialog({ open: true, message }), []);

  // A write refused with 401 anywhere in the app: open the dialog with the API message.
  useEffect(() => {
    const on = (e: Event) => {
      const msg = (e as CustomEvent<string>).detail;
      void refresh();
      setDialog({ open: true, message: typeof msg === "string" ? msg : undefined });
    };
    window.addEventListener(LOCKED_EVENT, on);
    return () => window.removeEventListener(LOCKED_EVENT, on);
  }, [refresh]);

  const value = useMemo<SessionCtx>(
    () => ({ session, locked: session.public_mode && !session.can_edit, refresh, askUnlock }),
    [session, refresh, askUnlock],
  );

  return (
    <Ctx.Provider value={value}>
      {children}
      {dialog.open && (
        <UnlockDialog
          message={dialog.message}
          onClose={() => setDialog({ open: false })}
          onUnlocked={async () => {
            await refresh();
            setDialog({ open: false });
          }}
        />
      )}
    </Ctx.Provider>
  );
}

export function useSession(): SessionCtx {
  return useContext(Ctx);
}

/**
 * For buttons that write: `if (guard()) return;` at the start of the click / submit handler.
 * When editing is locked online it opens the unlock dialog and returns true.
 */
export function useEditGate(): { locked: boolean; guard: () => boolean } {
  const { locked, askUnlock } = useSession();
  const guard = useCallback(() => {
    if (!locked) return false;
    askUnlock();
    return true;
  }, [locked, askUnlock]);
  return { locked, guard };
}

/** Small lock icon put inside a write button while editing is locked (nothing on the team PC). */
export function LockMark() {
  const { locked } = useSession();
  const { t } = useT();
  if (!locked) return null;
  return (
    <>
      <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true" className="shrink-0">
        <rect x="4" y="11" width="16" height="10" rx="2" />
        <path d="M8 11V7a4 4 0 0 1 8 0v4" />
      </svg>
      <span className="sr-only"> {t("(locked: needs the team passcode)")}</span>
    </>
  );
}
