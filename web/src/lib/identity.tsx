/**
 * Who is using AEGIS: the work email typed on the sign-in page (GET/POST /api/identity).
 * The email names the person in the records; it is not a password check. Every page needs it:
 * without it the app goes to /sign-in and comes back to the page asked for.
 * If the API has no /api/identity (older version), nothing is gated and forms keep their name fields.
 */
import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from "react";
import { api, ApiError, SIGNIN_EVENT } from "./api";
import { useT } from "./i18n";

export interface IdentityState {
  /** false while GET /api/identity is pending */
  ready: boolean;
  /** false when the API does not know /api/identity (older version) */
  supported: boolean;
  signedIn: boolean;
  email: string | null;
}

interface IdentityCtx extends IdentityState {
  signIn: (email: string) => Promise<void>;
  signOut: () => Promise<void>;
  refresh: () => Promise<void>;
}

const START: IdentityState = { ready: false, supported: true, signedIn: false, email: null };
const Ctx = createContext<IdentityCtx>({ ...START, signIn: async () => {}, signOut: async () => {}, refresh: async () => {} });

interface IdentityAnswer {
  signed_in?: boolean;
  email?: string | null;
}

export function IdentityProvider({ children }: { children: ReactNode }) {
  const [st, setSt] = useState<IdentityState>(START);

  const refresh = useCallback(async () => {
    try {
      const d = await api.get<IdentityAnswer>("/api/identity");
      const email = typeof d?.email === "string" && d.email ? d.email : null;
      setSt({ ready: true, supported: true, signedIn: d?.signed_in === true && !!email, email });
    } catch (e) {
      if (e instanceof ApiError && (e.status === 404 || e.status === 405)) {
        setSt({ ready: true, supported: false, signedIn: true, email: null }); // older API: no sign-in
      } else {
        setSt({ ready: true, supported: true, signedIn: false, email: null });
      }
    }
  }, []);

  useEffect(() => {
    void refresh();
  }, [refresh]);

  // Any API answer "Please sign in with your email first." (401): back to the sign-in page.
  useEffect(() => {
    const on = () => setSt((s) => (s.supported ? { ...s, ready: true, signedIn: false, email: null } : s));
    window.addEventListener(SIGNIN_EVENT, on);
    return () => window.removeEventListener(SIGNIN_EVENT, on);
  }, []);

  const signIn = useCallback(async (email: string) => {
    const d = await api.post<IdentityAnswer>("/api/identity", { email });
    const got = typeof d?.email === "string" && d.email ? d.email : email;
    setSt({ ready: true, supported: true, signedIn: true, email: got });
  }, []);

  const signOut = useCallback(async () => {
    try {
      await api.post("/api/identity/sign-out", {});
    } finally {
      setSt((s) => ({ ...s, ready: true, signedIn: !s.supported, email: null }));
    }
  }, []);

  const value = useMemo<IdentityCtx>(() => ({ ...st, signIn, signOut, refresh }), [st, signIn, signOut, refresh]);
  return <Ctx.Provider value={value}>{children}</Ctx.Provider>;
}

export function useIdentity(): IdentityCtx {
  return useContext(Ctx);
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
