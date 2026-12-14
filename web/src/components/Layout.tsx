import { Outlet } from "react-router-dom";
import { TopBar } from "./TopBar";
import { SideMenu } from "./SideMenu";

export function Layout() {
  return (
    <div className="flex min-h-screen flex-col bg-page font-sans text-ink">
      <a
        href="#main"
        className="sr-only focus:not-sr-only focus:absolute focus:left-4 focus:top-4 focus:z-50 focus:rounded-lg focus:bg-ink focus:px-4 focus:py-3 focus:text-white"
      >
        Skip to the page content
      </a>
      <TopBar />
      <div className="flex flex-1 flex-col md:flex-row">
        <SideMenu />
        <main id="main" tabIndex={-1} className="flex min-w-0 max-w-[1180px] flex-1 flex-col gap-7 px-5 pb-14 pt-9 md:px-10">
          <Outlet />
        </main>
      </div>
    </div>
  );
}
