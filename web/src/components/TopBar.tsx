import { Link } from "react-router-dom";
import { AegisShield, SgLogo } from "./Logo";
import { useRole } from "../lib/state";
import { useSession } from "../lib/session";
import { ROLES, TEXT, type RoleCode } from "../lib/words";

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
  if (!session.public_mode) return null;
  if (session.can_edit)
    return (
      <span className="chip min-h-[34px] bg-done-bg text-done" title="You typed the team passcode: you can make changes on this online demo.">
        <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.4" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
          <rect x="4" y="11" width="16" height="10" rx="2" />
          <path d="M8 11V7a4 4 0 0 1 7.5-2" />
        </svg>
        Editing unlocked
      </span>
    );
  return (
    <button type="button" className="btn-secondary min-h-[44px] rounded-full px-4 py-2 text-[13px]" onClick={() => askUnlock()}>
      <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.4" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
        <rect x="4" y="11" width="16" height="10" rx="2" />
        <path d="M8 11V7a4 4 0 0 1 8 0v4" />
      </svg>
      Unlock editing
    </button>
  );
}

export function TopBar() {
  const { role, setRole } = useRole();
  const current = ROLES.find((r) => r.code === role) ?? ROLES[0];
  return (
    <header className="flex flex-wrap items-center justify-between gap-x-4 gap-y-3 border-b border-line bg-card px-4 py-3.5 sm:px-7">
      <div className="flex min-w-0 flex-wrap items-center gap-x-3.5 gap-y-2">
        <Link to="/" className="flex shrink-0 items-center gap-3 no-underline" aria-label="AEGIS home: Start a check">
          <AegisShield />
          <span className="flex flex-col">
            <span className="font-title text-[22px] font-extrabold tracking-[0.04em] text-ink">AEGIS</span>
            <span className="hidden whitespace-nowrap text-xs text-ink-muted min-[480px]:block">{TEXT.tagline}</span>
          </span>
        </Link>
        <span className="mx-0.5 h-8 w-px bg-line sm:mx-1.5" aria-hidden="true" />
        <SgLogo />
      </div>
      <div className="flex basis-full flex-wrap items-center gap-2.5 min-[480px]:basis-auto">
        <EditingControl />
        <label htmlFor="role-select" className="text-[13px] text-ink-muted">
          You are:
        </label>
        <div className="relative">
          <select
            id="role-select"
            value={role}
            onChange={(e) => setRole(e.target.value as RoleCode)}
            className="min-h-[44px] cursor-pointer appearance-none rounded-full border-0 bg-chip py-2 pl-4 pr-9 text-[13px] font-semibold text-ink"
            title="Your role decides what you can do. Only a Reviewer can save decisions."
          >
            {ROLES.map((r) => (
              <option key={r.code} value={r.code}>
                {r.label}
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
        <span
          className="flex h-[34px] w-[34px] items-center justify-center rounded-full bg-ink text-[13px] font-semibold text-white"
          aria-hidden="true"
          title={current.label}
        >
          {initials(current.label)}
        </span>
      </div>
    </header>
  );
}
