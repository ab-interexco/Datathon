import { useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { useIdentity } from "../lib/identity";
import { AegisShield, SgLogo } from "./Logo";
import { useRole } from "../lib/state";
import { useSession } from "../lib/session";
import { ROLES, type RoleCode } from "../lib/words";
import { useT } from "../lib/i18n";
import { LanguageSwitch } from "./LanguageSwitch";

function initials(text: string): string {
  return text
    .split(/\s+/)
    .filter(Boolean)
    .map((w) => w[0]!.toUpperCase())
    .slice(0, 2)
    .join("");
}

/** Online demo only (D-064): "Unlock editing" button, or a green "Editing unlocked" chip. */
function EditingControl() {
  const { session, askUnlock } = useSession();
  const { t } = useT();
  if (!session.public_mode) return null;
  if (session.can_edit)
    return (
      <span className="chip min-h-[34px] bg-done-bg text-done" title={t("You typed the team passcode: you can make changes on this online demo.")}>
        <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.4" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
          <rect x="4" y="11" width="16" height="10" rx="2" />
          <path d="M8 11V7a4 4 0 0 1 7.5-2" />
        </svg>
        {t("Editing unlocked")}
      </span>
    );
  return (
    <button type="button" className="btn-secondary min-h-[44px] rounded-full px-4 py-2 text-[13px]" onClick={() => askUnlock()}>
      <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.4" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
        <rect x="4" y="11" width="16" height="10" rx="2" />
        <path d="M8 11V7a4 4 0 0 1 8 0v4" />
      </svg>
      {t("Unlock editing")}
    </button>
  );
}

/** Signed-in email with a small menu holding "Sign out". */
function AccountMenu({ email }: { email: string }) {
  const { signOut } = useIdentity();
  const { t } = useT();
  const [open, setOpen] = useState(false);
  const boxRef = useRef<HTMLDivElement>(null);
  const btnRef = useRef<HTMLButtonElement>(null);
  const itemRef = useRef<HTMLButtonElement>(null);

  useEffect(() => {
    if (!open) return;
    itemRef.current?.focus();
    const onDown = (e: MouseEvent) => {
      if (boxRef.current && !boxRef.current.contains(e.target as Node)) setOpen(false);
    };
    document.addEventListener("mousedown", onDown);
    return () => document.removeEventListener("mousedown", onDown);
  }, [open]);

  return (
    <div
      ref={boxRef}
      className="relative"
      onKeyDown={(e) => {
        if (e.key === "Escape" && open) {
          e.preventDefault();
          setOpen(false);
          btnRef.current?.focus();
        }
      }}
    >
      <button
        ref={btnRef}
        type="button"
        id="account-button"
        aria-haspopup="menu"
        aria-expanded={open}
        aria-controls="account-menu"
        onClick={() => setOpen((v) => !v)}
        className="flex min-h-[44px] max-w-[260px] items-center gap-2 rounded-full border border-line bg-card py-1 pl-1 pr-3 text-[13px] font-semibold text-ink"
        title={t("Signed in as {email}", { email })}
      >
        <span className="flex h-[34px] w-[34px] shrink-0 items-center justify-center rounded-full bg-ink text-[13px] font-semibold uppercase text-white" aria-hidden="true">
          {email.charAt(0)}
        </span>
        <span className="sr-only">{t("Signed in as")} </span>
        <span className="min-w-0 max-w-[110px] truncate sm:max-w-[190px]">{email}</span>
        <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="#111111" strokeWidth="2.5" aria-hidden="true" className="shrink-0">
          <path d="M6 9l6 6 6-6" />
        </svg>
      </button>
      {open && (
        <div
          id="account-menu"
          role="menu"
          aria-labelledby="account-button"
          className="absolute right-0 top-[calc(100%+6px)] z-50 flex w-[260px] flex-col gap-1 rounded-card border border-line bg-card p-2 shadow-lg"
        >
          <span className="break-all px-3 py-2 text-xs text-ink-muted">{t("Signed in as {email}", { email })}</span>
          <button
            ref={itemRef}
            type="button"
            role="menuitem"
            className="min-h-[44px] rounded-xl px-3 text-left text-[15px] font-semibold hover:bg-chip focus-visible:bg-chip"
            onClick={() => {
              setOpen(false);
              void signOut();
            }}
          >
            {t("Sign out")}
          </button>
        </div>
      )}
    </div>
  );
}

export function TopBar() {
  const { email } = useIdentity();
  const { role, setRole } = useRole();
  const current = ROLES.find((r) => r.code === role) ?? ROLES[0];
  const { t, text, role: roleName } = useT();
  return (
    <header className="flex flex-wrap items-center justify-between gap-x-4 gap-y-3 border-b border-line bg-card px-4 py-3.5 sm:px-7">
      <div className="flex min-w-0 flex-wrap items-center gap-x-3.5 gap-y-2">
        <Link to="/" className="flex shrink-0 items-center gap-3 no-underline" aria-label={t("AEGIS home: Start a check")}>
          <AegisShield />
          <span className="flex flex-col">
            <span className="font-title text-[22px] font-extrabold tracking-[0.04em] text-ink">AEGIS</span>
            <span className="hidden whitespace-nowrap text-xs text-ink-muted min-[480px]:block">{text("tagline")}</span>
          </span>
        </Link>
        <span className="mx-0.5 h-8 w-px bg-line sm:mx-1.5" aria-hidden="true" />
        <SgLogo />
      </div>
      <div className="flex basis-full flex-wrap items-center gap-2.5 min-[480px]:basis-auto">
        <LanguageSwitch className="max-[479px]:order-last" />
        <EditingControl />
        <label htmlFor="role-select" className="text-[13px] text-ink-muted">
          {t("You are:")}
        </label>
        <div className="relative">
          <select
            id="role-select"
            value={role}
            onChange={(e) => setRole(e.target.value as RoleCode)}
            className="min-h-[44px] cursor-pointer appearance-none rounded-full border-0 bg-chip py-2 pl-4 pr-9 text-[13px] font-semibold text-ink"
            title={t("Your role decides what you can do. Only a Reviewer can save decisions.")}
          >
            {ROLES.map((r) => (
              <option key={r.code} value={r.code}>
                {roleName(r.code)}
              </option>
            ))}
          </select>
          <svg
            className="pointer-events-none absolute right-3 top-1/2 -translate-y-1/2"
            width="12"
            height="12"
            viewBox="0 0 24 24"
            fill="none"
            stroke="#111111"
            strokeWidth="2.5"
            aria-hidden="true"
          >
            <path d="M6 9l6 6 6-6" />
          </svg>
        </div>
        {email ? (
          <AccountMenu email={email} />
        ) : (
          <span
            className="flex h-[34px] w-[34px] items-center justify-center rounded-full bg-ink text-[13px] font-semibold text-white"
            aria-hidden="true"
            title={roleName(current.code)}
          >
            {initials(roleName(current.code))}
          </span>
        )}
      </div>
    </header>
  );
}
