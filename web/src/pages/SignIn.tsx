import { useEffect, useRef, useState, type FormEvent, type ReactNode } from "react";
import { Navigate, useSearchParams } from "react-router-dom";
import { AegisShield, SgLogo } from "../components/Logo";
import { Loading } from "../components/States";
import { ApiError } from "../lib/api";
import { useIdentity } from "../lib/identity";
import { useSession } from "../lib/session";
import { useT } from "../lib/i18n";
import { LanguageSwitch } from "../components/LanguageSwitch";

/** Only pages of this app may be returned to after sign-in (no outside address). */
export function safeNext(raw: string | null): string {
  // Only a same-site path starting with a single "/" (D-22): no backslash,
  // no control or whitespace character, no "//" anywhere, never the sign-in pages.
  if (!raw || !raw.startsWith("/") || raw.includes("//")) return "/";
  // eslint-disable-next-line no-control-regex
  if (/[\\\s\u0000-\u001f\u007f-\u009f]/.test(raw)) return "/";
  try {
    const origin = window.location.origin;
    const u = new URL(raw, origin);
    if (u.origin !== origin) return "/";
    const path = u.pathname + u.search + u.hash;
    if (!path.startsWith("/") || path.startsWith("//") || u.pathname.startsWith("/sign-in")) return "/";
    return path;
  } catch {
    return "/";
  }
}

/** Card of the sign-in page: AEGIS and Société Générale logos, language switch, content. */
export function SignInCard({ children }: { children: ReactNode }) {
  const { text } = useT();
  return (
    <div className="flex min-h-screen flex-col items-center justify-center bg-page px-4 py-10 font-sans text-ink">
      <main id="main" className="flex w-full max-w-[460px] flex-col gap-6 rounded-panel border border-line bg-card p-7 sm:p-9">
        <div className="flex items-center justify-between gap-4">
          <span className="flex items-center gap-3">
            <AegisShield />
            <span className="flex flex-col">
              <span className="font-title text-[26px] font-extrabold tracking-[0.04em]">AEGIS</span>
              <span className="text-xs text-ink-muted">{text("tagline")}</span>
            </span>
          </span>
          <SgLogo />
        </div>
        <LanguageSwitch className="self-end" />
        {children}
      </main>
    </div>
  );
}

/**
 * Sign-in page (V2, D-078): type the work email an administrator added; no password, no link.
 * Only active accounts get in; the server says so in plain words otherwise.
 */
export default function SignIn() {
  const { ready, signedIn, signIn } = useIdentity();
  const { session } = useSession();
  const { t, text, apiMsg } = useT();
  const [params] = useSearchParams();
  const next = safeNext(params.get("next"));
  const [email, setEmail] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const inputRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    document.title = t("Sign in · AEGIS");
  }, [t]);
  useEffect(() => {
    inputRef.current?.focus();
  }, [ready]);

  if (ready && signedIn) return <Navigate to={next} replace />;

  async function submit(e: FormEvent) {
    e.preventDefault();
    if (busy) return;
    setError(null);
    if (!email.trim()) {
      setError(t("Please type your email address."));
      inputRef.current?.focus();
      return;
    }
    setBusy(true);
    try {
      await signIn(email.trim());
    } catch (err) {
      setError(err instanceof ApiError ? apiMsg(err.fields.email || err.message) : text("genericError"));
      inputRef.current?.focus();
    } finally {
      setBusy(false);
    }
  }

  return (
    <SignInCard>
      {!ready ? (
        <Loading text={t("Checking who is signed in…")} />
      ) : (
        <form onSubmit={submit} noValidate className="flex flex-col gap-4">
          <div className="flex flex-col gap-1.5">
            <h1 className="m-0 font-title text-[28px] font-extrabold leading-tight">{t("Sign in")}</h1>
            <p className="m-0 text-[15px] leading-relaxed text-ink-body">
              {t("Sign in with your work email.")}
            </p>
          </div>
          <div className="flex flex-col gap-1.5">
            <label htmlFor="signin-email" className="text-sm font-semibold">
              {t("Work email")}
            </label>
            <input
              ref={inputRef}
              id="signin-email"
              name="email"
              type="email"
              inputMode="email"
              autoComplete="email"
              placeholder={t("first.last@{domain}", { domain: "societe-generale.fr" })}
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              aria-invalid={error ? true : undefined}
              aria-describedby={error ? "signin-error signin-note" : "signin-note"}
              disabled={busy}
              className={`min-h-[48px] w-full rounded-xl border bg-card px-4 text-base ${error ? "border-accent" : "border-field"}`}
            />
            {error && (
              <p id="signin-error" role="alert" className="m-0 text-sm font-semibold text-accent">
                {error}
              </p>
            )}
          </div>
          <button type="submit" className="btn-primary w-full disabled:opacity-60" disabled={busy}>
            {busy ? t("Signing in…") : t("Sign in")}
          </button>
          <div id="signin-note" className="flex flex-col gap-1 text-xs leading-normal text-ink-muted">
            <p className="m-0">{session.sign_in_text ? apiMsg(session.sign_in_text) : t("There is no password.")}</p>
            <p className="m-0">{t("Your email names you in the records (decisions, proof folder). No access yet? Ask your administrator to add you.")}</p>
          </div>
        </form>
      )}
    </SignInCard>
  );
}
