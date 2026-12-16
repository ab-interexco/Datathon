import { lazy, Suspense, useEffect } from "react";
import { Navigate, Route, Routes, useLocation } from "react-router-dom";
import { Layout } from "./components/Layout";
import { RoleProvider, RunsProvider } from "./lib/state";
import { SessionProvider } from "./lib/session";
import { IdentityProvider, useIdentity } from "./lib/identity";
import SignIn from "./pages/SignIn";
import { SCREENS, type ScreenKey } from "./lib/words";
import { useT } from "./lib/i18n";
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

/** The detection validation page used to live at /practice: old links and bookmarks keep working. */
function OldPracticeAddress() {
  const { search, hash } = useLocation();
  return <Navigate to={`/validation${search}${hash}`} replace />;
}

/** Browser tab title per page; move focus to the content after navigation (screen readers). */
function RouteEffects() {
  const { pathname } = useLocation();
  const { screen: screenName } = useT();
  useEffect(() => {
    if (pathname.startsWith("/sign-in")) return; // the sign-in page sets its own title
    const screen = (Object.keys(SCREENS) as ScreenKey[])
      .filter((k) => (SCREENS[k].path === "/" ? pathname === "/" : pathname.startsWith(SCREENS[k].path)))
      .sort((a, b) => SCREENS[b].path.length - SCREENS[a].path.length)[0];
    document.title = screen ? `${screenName(screen)} · AEGIS` : "AEGIS";
  }, [pathname, screenName]);
  useEffect(() => {
    const main = document.getElementById("main");
    if (main && document.activeElement && document.activeElement !== document.body) main.focus({ preventScroll: true });
    window.scrollTo(0, 0);
  }, [pathname]);
  return null;
}

/** Every page needs a signed-in account; otherwise go to /sign-in and come back afterwards. */
function RequireIdentity({ children }: { children: JSX.Element }) {
  const { ready, signedIn } = useIdentity();
  const { t } = useT();
  const { pathname, search, hash } = useLocation();
  if (!ready)
    return (
      <div className="flex min-h-screen items-center justify-center bg-page">
        <Loading text={t("Checking who is signed in…")} />
      </div>
    );
  if (!signedIn) return <Navigate to={`/sign-in?next=${encodeURIComponent(pathname + search + hash)}`} replace />;
  return children;
}

function TrendsLoading() {
  const { t } = useT();
  return <Loading text={t("Loading the trends…")} />;
}

export default function App() {
  return (
    <IdentityProvider>
    <SessionProvider>
    <RoleProvider>
        <RouteEffects />
        <Routes>
          <Route path="sign-in" element={<SignIn />} />
          <Route
            element={
              <RequireIdentity>
                <RunsProvider>
                  <Layout />
                </RunsProvider>
              </RequireIdentity>
            }
          >
            <Route index element={<Home />} />
            <Route path="alerts" element={<Alerts />} />
            <Route path="alerts/*" element={<Alerts />} />
            <Route path="decide" element={<Decide />} />
            <Route path="decide/*" element={<Decide />} />
            <Route path="proof" element={<Proof />} />
            <Route path="validation" element={<Practice />} />
            <Route path="practice" element={<OldPracticeAddress />} />
            <Route path="checks" element={<Checks />} />
            <Route path="timing-test" element={<TimingTest />} />
            <Route
              path="trends"
              element={
                <Suspense fallback={<div className="panel"><TrendsLoading /></div>}>
                  <Trends />
                </Suspense>
              }
            />
            <Route path="settings" element={<Settings />} />
            <Route path="*" element={<NotFound />} />
          </Route>
        </Routes>
    </RoleProvider>
    </SessionProvider>
    </IdentityProvider>
  );
}
