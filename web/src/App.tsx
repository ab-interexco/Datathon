import { useEffect } from "react";
import { Route, Routes, useLocation } from "react-router-dom";
import { Layout } from "./components/Layout";
import { RoleProvider, RunsProvider } from "./lib/state";
import { SCREENS } from "./lib/words";
import Home from "./pages/Home";
import Alerts from "./pages/Alerts";
import Decide from "./pages/Decide";
import Proof from "./pages/Proof";
import Practice from "./pages/Practice";
import Checks from "./pages/Checks";
import TimingTest from "./pages/TimingTest";
import Trends from "./pages/Trends";
import Settings from "./pages/Settings";
import { NotFound } from "./pages/Placeholders";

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
            <Route path="trends" element={<Trends />} />
            <Route path="settings" element={<Settings />} />
            <Route path="*" element={<NotFound />} />
          </Route>
        </Routes>
      </RunsProvider>
    </RoleProvider>
  );
}
