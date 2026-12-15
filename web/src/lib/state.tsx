/**
 * Shared UI state: the current role (from the signed-in account, V2) and the list of
 * checks (runs) with the selected one. Nothing here computes business results.
 */
import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from "react";
import { ApiError, getRun, listRuns, type RunDetail, type RunSummary } from "./api";
import type { RoleCode } from "./words";
import { useAccess } from "./identity";
import { fixedText } from "./i18n";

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
/**
 * V2 (D-076): the role comes from the signed-in account (no more "You are:" choice). `role` is the
 * legacy role code still sent in some request bodies (the server ignores it and uses the account);
 * `canDecide` / `canClose` follow the account permissions.
 */
interface RoleState {
  role: RoleCode;
  /** Saving a decision needs the reviews.decide permission (Reviewer role). */
  canDecide: boolean;
  /** Closing a review needs the reviews.close permission (Reviewer role). */
  canClose: boolean;
}
const RoleCtx = createContext<RoleState | null>(null);

export function RoleProvider({ children }: { children: ReactNode }) {
  const { can } = useAccess();
  const canDecide = can("reviews.decide");
  const canClose = can("reviews.close");
  const role: RoleCode = canDecide ? "reviewer" : can("settings.request") ? "control_owner" : "auditor";
  const value = useMemo(() => ({ role, canDecide, canClose }), [role, canDecide, canClose]);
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
  /** Detail of the selected check (counts, steps, evidence); refreshed with refreshSelected(). */
  selectedDetail: RunDetail | null;
  refreshSelected: () => void;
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
        setError(e instanceof ApiError ? e.message : fixedText("genericError"));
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

  const [selectedDetail, setSelectedDetail] = useState<RunDetail | null>(null);
  const [detailTick, setDetailTick] = useState(0);
  const selectedId2 = selected?.run_id;
  useEffect(() => {
    if (!selectedId2) {
      setSelectedDetail(null);
      return;
    }
    const ctrl = new AbortController();
    getRun(selectedId2, ctrl.signal)
      .then(setSelectedDetail)
      .catch(() => {
        /* the pages show their own errors */
      });
    return () => ctrl.abort();
  }, [selectedId2, detailTick, tick]);
  const refreshSelected = useCallback(() => setDetailTick((t) => t + 1), []);
  const detailForSelected = selectedDetail?.run_id === selectedId2 ? selectedDetail : null;

  const value = useMemo(
    () => ({ runs, loading, error, selected, selectRun, reload, selectedDetail: detailForSelected, refreshSelected }),
    [runs, loading, error, selected, selectRun, reload, detailForSelected, refreshSelected],
  );
  return <RunsCtx.Provider value={value}>{children}</RunsCtx.Provider>;
}

export function useRuns(): RunsState {
  const v = useContext(RunsCtx);
  if (!v) throw new Error("useRuns outside RunsProvider");
  return v;
}
