/**
 * Shared UI state: the current role (FR-UI-11, stored in localStorage) and the list of
 * checks (runs) with the selected one. Nothing here computes business results.
 */
import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from "react";
import { ApiError, listRuns, type RunSummary } from "./api";
import { ROLES, TEXT, type RoleCode } from "./words";

const ROLE_KEY = "aegis.role";
const RUN_KEY = "aegis.selectedRun";

function readStorage(key: string): string | null {
  try {
    return window.localStorage.getItem(key);
  } catch {
    return null;
  }
}
function writeStorage(key: string, value: string | null) {
  try {
    if (value === null) window.localStorage.removeItem(key);
    else window.localStorage.setItem(key, value);
  } catch {
    /* private mode: keep in memory only */
  }
}

/* ------------------------------------------------------------------- role */
interface RoleState {
  role: RoleCode;
  setRole: (r: RoleCode) => void;
  /** Only the Reviewer can save decisions (FR-UI-11). */
  canDecide: boolean;
}
const RoleCtx = createContext<RoleState | null>(null);

export function RoleProvider({ children }: { children: ReactNode }) {
  const [role, setRoleState] = useState<RoleCode>(() => {
    const saved = readStorage(ROLE_KEY);
    return (ROLES.find((r) => r.code === saved)?.code ?? "reviewer") as RoleCode;
  });
  const setRole = useCallback((r: RoleCode) => {
    setRoleState(r);
    writeStorage(ROLE_KEY, r);
  }, []);
  const value = useMemo(() => ({ role, setRole, canDecide: role === "reviewer" }), [role, setRole]);
  return <RoleCtx.Provider value={value}>{children}</RoleCtx.Provider>;
}

export function useRole(): RoleState {
  const v = useContext(RoleCtx);
  if (!v) throw new Error("useRole outside RoleProvider");
  return v;
}

/* ------------------------------------------------------------------- runs */
interface RunsState {
  runs: RunSummary[];
  loading: boolean;
  error: string | null;
  /** The check the user is working on: the one they picked, else the newest. */
  selected: RunSummary | null;
  selectRun: (runId: string | null) => void;
  reload: () => void;
}
const RunsCtx = createContext<RunsState | null>(null);

export function RunsProvider({ children }: { children: ReactNode }) {
  const [runs, setRuns] = useState<RunSummary[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [selectedId, setSelectedId] = useState<string | null>(() => readStorage(RUN_KEY));
  const [tick, setTick] = useState(0);

  useEffect(() => {
    const ctrl = new AbortController();
    setLoading(true);
    listRuns(ctrl.signal)
      .then((r) => {
        setRuns(r);
        setError(null);
      })
      .catch((e: unknown) => {
        if ((e as Error)?.name === "AbortError") return;
        setError(e instanceof ApiError ? e.message : TEXT.genericError);
      })
      .finally(() => {
        if (!ctrl.signal.aborted) setLoading(false);
      });
    return () => ctrl.abort();
  }, [tick]);

  const selectRun = useCallback((runId: string | null) => {
    setSelectedId(runId);
    writeStorage(RUN_KEY, runId);
  }, []);
  const reload = useCallback(() => setTick((t) => t + 1), []);

  const selected = useMemo(
    () => runs.find((r) => r.run_id === selectedId) ?? runs[0] ?? null,
    [runs, selectedId],
  );

  const value = useMemo(
    () => ({ runs, loading, error, selected, selectRun, reload }),
    [runs, loading, error, selected, selectRun, reload],
  );
  return <RunsCtx.Provider value={value}>{children}</RunsCtx.Provider>;
}

export function useRuns(): RunsState {
  const v = useContext(RunsCtx);
  if (!v) throw new Error("useRuns outside RunsProvider");
  return v;
}
