import { useEffect, useRef } from "react";
import { Outlet } from "react-router-dom";
import { TopBar } from "./TopBar";
import { SideMenu } from "./SideMenu";
import { useSession } from "../lib/session";
import { useT } from "../lib/i18n";


/** Thin banner under the top bar, online demo only (D-064). */
function OnlineBanner() {
  const { session } = useSession();
  const { t, apiMsg } = useT();
  if (!session.public_mode) return null;
  return (
    <div className="border-b border-line bg-chip px-4 py-2 text-[13px] text-ink sm:px-7" role="note">
      {session.banner ? apiMsg(session.banner) : t("Online demo – anyone can look; changes need the team passcode and are temporary.")}
    </div>
  );
}

export function Layout() {
  const { t } = useT();
  // The top bar stays at the top (md+); the side menu sits right under it. Its height is measured so
  // the menu can fill the rest of the window and scroll on its own.
  const barRef = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const el = barRef.current;
    if (!el) return;
    const set = () => document.documentElement.style.setProperty("--topbar-h", `${Math.round(el.getBoundingClientRect().height)}px`);
    set();
    const ro = new ResizeObserver(set);
    ro.observe(el);
    return () => ro.disconnect();
  }, []);
  return (
    <div className="flex min-h-screen flex-col bg-page font-sans text-ink">
      <a
        href="#main"
        className="sr-only focus:not-sr-only focus:absolute focus:left-4 focus:top-4 focus:z-50 focus:rounded-lg focus:bg-ink focus:px-4 focus:py-3 focus:text-white"
      >
        {t("Skip to the page content")}
      </a>
      <div ref={barRef} className="md:sticky md:top-0 md:z-40">
        <TopBar />
        <OnlineBanner />
      </div>
      <div className="flex flex-1 flex-col md:flex-row md:items-start">
        <SideMenu />
        <main id="main" tabIndex={-1} className="flex min-w-0 max-w-[1180px] flex-1 flex-col gap-7 px-5 pb-14 pt-9 md:px-10">
          <Outlet />
        </main>
      </div>
    </div>
  );
}
