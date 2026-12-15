import { lazy, Suspense, useEffect } from "react";
import { Route, Routes, useLocation } from "react-router-dom";
import { Layout } from "./components/Layout";
import { RoleProvider, RunsProvider } from "./lib/state";
import { SessionProvider } from "./lib/session";
import { SCREENS } from "./lib/words";
import Home from "./pages/Home";
import Alerts from "./pages/Alerts";
import Decide from "./pages/Decide";
import Proof from "./pages/Proof";
import Practice from "./pages/Practice";
import Checks from "./pages/Checks";
import TimingTest from "./pages/TimingTest";
import Settings from "./pages/Settings";
import { NotFound } from "./pages/Placeholders";
import { Loading } from "./components/States";

// The charts library is only downloaded when Trends is opened (keeps the first download small).
const Trends = lazy(() => import("./pages/Trends"));

/** Browser tab title per page; move focus to the content after navigation (screen readers). */
function RouteEffects() {
  const { pathname } = useLocation();
  useEffect(() => {
    const screen = Object.values(SCREENS)
      .filter((s) => (s.path === "/" ? pathname === "/" : pathname.startsWith(s.path)))
      .sort((a, b) => b.path.length - a.path.length)[0];
    document.title = screen ? `${screen.label} · AEGIS` : "AEGIS";
    const main = document.getElementById("main");
    if (main && document.activeElement && document.activeElement !== document.body) main.focus({ preventScroll: true });
    window.scrollTo(0, 0);
  }, [pathname]);
  return null;
}

export default function App() {
  return (
    <SessionProvider>
    <RoleProvider>
      <RunsProvider>
        <RouteEffects />
        <Routes>
          <Route element={<Layout />}>
            <Route index element={<Home />} />
            <Route path="alerts" element={<Alerts />} />
            <Route path="alerts/*" element={<Alerts />} />
            <Route path="decide" element={<Decide />} />
            <Route path="decide/*" element={<Decide />} />
            <Route path="proof" element={<Proof />} />
            <Route path="practice" element={<Practice />} />
            <Route path="checks" element={<Checks />} />
            <Route path="timing-test" element={<TimingTest />} />
            <Route
              path="trends"
              element={
                <Suspense fallback={<div className="panel"><Loading text="Loading the trends…" /></div>}>
                  <Trends />
                </Suspense>
              }
            />
            <Route path="settings" element={<Settings />} />
            <Route path="*" element={<NotFound />} />
          </Route>
        </Routes>
      </RunsProvider>
    </RoleProvider>
    </SessionProvider>
  );
}
