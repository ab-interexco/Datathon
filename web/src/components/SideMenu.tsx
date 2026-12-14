import { useRef, type KeyboardEvent } from "react";
import { NavLink } from "react-router-dom";
import { SCREENS, type ScreenKey } from "../lib/words";
import { useRuns } from "../lib/state";

const MOVES: ScreenKey[] = ["home", "alerts", "decide", "proof"];
const MORE: ScreenKey[] = ["practice", "checks", "timing", "trends", "settings"];

export function SideMenu() {
  const navRef = useRef<HTMLElement>(null);
  const { selectedDetail } = useRuns();
  // Alerts of the selected check still waiting for a decision (from the API).
  const open = selectedDetail?.counts?.alerts_open;
  const badge = typeof open === "number" && open > 0 ? open : null;

  // Arrow keys move between menu links (Tab also works).
  function onKeyDown(e: KeyboardEvent<HTMLElement>) {
    if (!["ArrowDown", "ArrowUp", "Home", "End"].includes(e.key)) return;
    const links = Array.from(navRef.current?.querySelectorAll<HTMLAnchorElement>("a[data-menu]") ?? []);
    const i = links.indexOf(document.activeElement as HTMLAnchorElement);
    if (i < 0) return;
    e.preventDefault();
    let next = i;
    if (e.key === "ArrowDown") next = (i + 1) % links.length;
    if (e.key === "ArrowUp") next = (i - 1 + links.length) % links.length;
    if (e.key === "Home") next = 0;
    if (e.key === "End") next = links.length - 1;
    links[next]?.focus();
  }

  return (
    <nav
      ref={navRef}
      aria-label="Main menu"
      onKeyDown={onKeyDown}
      className="flex w-full flex-col gap-1.5 border-b border-line bg-card px-4 py-6 md:w-[260px] md:shrink-0 md:border-b-0 md:border-r"
    >
      <span className="px-3 pb-2 text-[11px] font-semibold tracking-[0.08em] text-ink-faint">YOUR 3 MOVES</span>
      {MOVES.map((key) => {
        const s = SCREENS[key];
        return (
          <NavLink
            key={key}
            to={s.path}
            end={s.path === "/"}
            data-menu
            className={({ isActive }) =>
              `flex min-h-[44px] items-center gap-3 rounded-[10px] p-3 text-[15px] no-underline ${
                isActive ? "bg-ink font-bold text-white hover:text-white" : "text-ink-soft hover:bg-page hover:text-accent"
              }`
            }
          >
            {({ isActive }) => (
              <>
                <span
                  className={`flex h-[26px] w-[26px] shrink-0 items-center justify-center rounded-full text-[13px] ${
                    isActive ? "bg-accent text-white" : "border-[1.5px] border-[#BDBDBD]"
                  }`}
                  aria-hidden="true"
                >
                  {"step" in s ? s.step : ""}
                </span>
                <span>{s.label}</span>
                {key === "alerts" && badge !== null && (
                  <span className="ml-auto rounded-full bg-accent px-2 py-0.5 text-xs font-semibold text-white">
                    <span aria-hidden="true">{badge}</span>
                    <span className="sr-only">({badge} {badge === 1 ? "alert" : "alerts"} not decided yet)</span>
                  </span>
                )}
                {isActive && <span className="sr-only">(current page)</span>}
              </>
            )}
          </NavLink>
        );
      })}
      <span className="mx-2 my-3.5 h-px bg-line" aria-hidden="true" />
      <span className="px-3 pb-2 text-[11px] font-semibold tracking-[0.08em] text-ink-faint">MORE</span>
      {MORE.map((key) => {
        const s = SCREENS[key];
        return (
          <NavLink
            key={key}
            to={s.path}
            data-menu
            className={({ isActive }) =>
              `flex min-h-[44px] items-center rounded-[10px] px-3 py-2.5 text-sm no-underline ${
                isActive ? "bg-ink font-semibold text-white hover:text-white" : "text-ink-soft hover:bg-page hover:text-accent"
              }`
            }
          >
            {s.label}
          </NavLink>
        );
      })}
      <div className="mt-6 rounded border-l-[3px] border-accent bg-page px-3.5 py-3 text-[13px] leading-normal text-ink-body" role="note">
        An <b className="text-ink">alert</b> is something unusual to look at. It is never a proven mistake: a person decides.
      </div>
    </nav>
  );
}
