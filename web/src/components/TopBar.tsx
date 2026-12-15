import { useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { RoleChips, useIdentity } from "../lib/identity";
import { AegisShield, SgLogo } from "./Logo";
import { useT } from "../lib/i18n";
import { LanguageSwitch } from "./LanguageSwitch";

/** Signed-in email with a small menu holding "Sign out". */
function AccountMenu({ email }: { email: string }) {
  const { signOut, roles } = useIdentity();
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
          className="absolute right-0 top-[calc(100%+6px)] z-50 flex w-[280px] flex-col gap-1 rounded-card border border-line bg-card p-2 shadow-lg"
        >
          <span className="flex flex-col gap-1.5 px-3 py-2">
            <span className="break-all text-xs text-ink-muted">{t("Signed in as {email}", { email })}</span>
            <RoleChips roles={roles} />
          </span>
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
  const { email, roles } = useIdentity();
  const { t, text } = useT();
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
        {roles.length > 0 && (
          <span role="group" className="hidden items-center gap-1.5 lg:flex" aria-label={t("Your roles")}>
            <span className="text-[13px] text-ink-muted">{t("Your roles:")}</span>
            <RoleChips roles={roles} />
          </span>
        )}
        {email && <AccountMenu email={email} />}
      </div>
    </header>
  );
}
