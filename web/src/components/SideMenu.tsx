import { useEffect, useRef, type KeyboardEvent } from "react";
import { NavLink, useLocation } from "react-router-dom";
import { SCREENS, type ScreenKey } from "../lib/words";
import { useRuns } from "../lib/state";
import { useT } from "../lib/i18n";

const MOVES: ScreenKey[] = ["home", "alerts", "decide", "proof"];
const MORE: ScreenKey[] = ["practice", "checks", "timing", "trends", "settings"];

export function SideMenu() {
  const navRef = useRef<HTMLElement>(null);
  const { t, tn, screen } = useT();
  const { selectedDetail } = useRuns();
  // Alerts of the selected check still waiting for a decision (from the API).
  const open = selectedDetail?.counts?.alerts_open;
  const badge = typeof open === "number" && open > 0 ? open : null;
  const { pathname } = useLocation();

  // narrow screens: the menu is one sideways row; keep the current page centred in it. Runs again
  // when the badge appears (the pill gets wider) - QA D-10. Only the row scrolls, never the page.
  useEffect(() => {
    if (window.innerWidth >= 768) return;
    const nav = navRef.current;
    const a = nav?.querySelector<HTMLAnchorElement>("a[aria-current=page]");
    if (!nav || !a) return;
    const centre = () => {
      nav.scrollLeft = Math.max(0, a.offsetLeft - (nav.clientWidth - a.offsetWidth) / 2);
    };
    centre();
    const t = window.setTimeout(centre, 250); // after fonts and the badge have settled
    return () => window.clearTimeout(t);
  }, [pathname, badge]);

  // Arrow keys move between menu links (Tab also works).
  function onKeyDown(e: KeyboardEvent<HTMLElement>) {
    if (!["ArrowDown", "ArrowUp", "ArrowLeft", "ArrowRight", "Home", "End"].includes(e.key)) return;
    const links = Array.from(navRef.current?.querySelectorAll<HTMLAnchorElement>("a[data-menu]") ?? []);
    const i = links.indexOf(document.activeElement as HTMLAnchorElement);
    if (i < 0) return;
    e.preventDefault();
    let next = i;
    if (e.key === "ArrowDown" || e.key === "ArrowRight") next = (i + 1) % links.length;
    if (e.key === "ArrowUp" || e.key === "ArrowLeft") next = (i - 1 + links.length) % links.length;
    if (e.key === "Home") next = 0;
    if (e.key === "End") next = links.length - 1;
    links[next]?.focus();
  }

  return (
    <nav
      ref={navRef}
      aria-label={t("Main menu")}
      onKeyDown={onKeyDown}
      className={
        // narrow screens: one compact row that scrolls sideways; md+: fixed column under the top bar
        "relative flex w-full flex-row items-center gap-1 overflow-x-auto border-b border-line bg-card px-3 py-2 " +
        "md:sticky md:top-[var(--topbar-h,77px)] md:h-[calc(100vh_-_var(--topbar-h,77px))] md:w-[260px] md:shrink-0 " +
        "md:flex-col md:items-stretch md:gap-1.5 md:overflow-y-auto md:overflow-x-hidden md:border-b-0 md:border-r md:px-4 md:py-6"
      }
    >
      <span className="hidden px-3 pb-2 text-[11px] font-semibold tracking-[0.08em] text-ink-faint md:block">{t("YOUR 3 MOVES")}</span>
      {MOVES.map((key) => {
        const s = SCREENS[key];
        return (
          <NavLink
            key={key}
            to={s.path}
            end={s.path === "/"}
            data-menu
            className={({ isActive }) =>
              `flex min-h-[44px] shrink-0 items-center gap-2 whitespace-nowrap rounded-[10px] px-3 py-2 text-[15px] no-underline md:gap-3 md:p-3 ${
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
                <span>{screen(key)}</span>
                {key === "alerts" && badge !== null && (
                  <span className="ml-auto rounded-full bg-accent px-2 py-0.5 text-xs font-semibold text-white">
                    <span aria-hidden="true">{badge}</span>
                    <span className="sr-only">{tn(badge, "({n} alert not decided yet)", "({n} alerts not decided yet)")}</span>
                  </span>
                )}
                {isActive && <span className="sr-only">{t("(current page)")}</span>}
              </>
            )}
          </NavLink>
        );
      })}
      <span className="mx-1 h-6 w-px shrink-0 bg-line md:mx-2 md:my-3.5 md:h-px md:w-auto" aria-hidden="true" />
      <span className="hidden px-3 pb-2 text-[11px] font-semibold tracking-[0.08em] text-ink-faint md:block">{t("MORE")}</span>
      {MORE.map((key) => {
        const s = SCREENS[key];
        return (
          <NavLink
            key={key}
            to={s.path}
            data-menu
            className={({ isActive }) =>
              `flex min-h-[44px] shrink-0 items-center whitespace-nowrap rounded-[10px] px-3 py-2.5 text-sm no-underline ${
                isActive ? "bg-ink font-semibold text-white hover:text-white" : "text-ink-soft hover:bg-page hover:text-accent"
              }`
            }
          >
            {screen(key)}
          </NavLink>
        );
      })}
    </nav>
  );
}
