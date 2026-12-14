/**
 * Tiny API client for the AEGIS FastAPI layer (docs/API.md).
 * Every failure becomes an ApiError with a friendly message; the technical detail is kept
 * in `detail` and logged to the console, never shown as a stack trace.
 */
import { TEXT } from "./words";

export class ApiError extends Error {
  status: number;
  detail: unknown;
  /** Field-level errors (e.g. review validation): field name -> message. */
  fields: Record<string, string>;
  constructor(message: string, status: number, detail?: unknown, fields: Record<string, string> = {}) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.detail = detail;
    this.fields = fields;
  }
}

function friendlyFromBody(body: unknown, status: number): { message: string; fields: Record<string, string> } {
  const fields: Record<string, string> = {};
  let message = "";
  if (body && typeof body === "object") {
    const b = body as Record<string, unknown>;
    const d = b.detail ?? b;
    if (typeof d === "string") message = d;
    else if (d && typeof d === "object" && !Array.isArray(d)) {
      const dd = d as Record<string, unknown>;
      if (typeof dd.message === "string") message = dd.message;
      if (dd.errors && typeof dd.errors === "object") {
        for (const [k, v] of Object.entries(dd.errors as Record<string, unknown>)) fields[k] = String(v);
      }
    } else if (Array.isArray(d)) {
      // FastAPI validation errors: [{loc: [...], msg: "..."}]
      for (const item of d as Array<Record<string, unknown>>) {
        const loc = Array.isArray(item.loc) ? String(item.loc[item.loc.length - 1]) : "form";
        fields[loc] = String(item.msg ?? "Please check this field.");
      }
      message = "Some fields need your attention.";
    }
    // AEGIS API shape: {"detail": "...", "fields": [{"field": "reason", "message": "..."}]}
    if (Array.isArray(b.fields)) {
      for (const f of b.fields as Array<Record<string, unknown>>) {
        fields[String(f.field ?? "form")] = String(f.message ?? "Please check this field.");
      }
    }
    if (!message && typeof b.message === "string") message = b.message;
  }
  if (!message) {
    if (status === 404) message = "We could not find what you asked for. It may have been moved or never existed.";
    else if (status >= 500) message = TEXT.genericError;
    else message = "The request could not be completed. Please check your input and try again.";
  }
  // Never show something that looks like a traceback.
  if (/Traceback|File ".*", line \d+/.test(message)) message = TEXT.genericError;
  return { message, fields };
}

async function request<T>(method: string, path: string, body?: unknown, signal?: AbortSignal): Promise<T> {
  let res: Response;
  try {
    res = await fetch(path, {
      method,
      headers: body !== undefined ? { "Content-Type": "application/json", Accept: "application/json" } : { Accept: "application/json" },
      body: body !== undefined ? JSON.stringify(body) : undefined,
      signal,
    });
  } catch (err) {
    if ((err as Error)?.name === "AbortError") throw err;
    console.error("[AEGIS] network error", method, path, err);
    throw new ApiError(TEXT.serverDown, 0, err);
  }
  const text = await res.text();
  let parsed: unknown = undefined;
  if (text) {
    try {
      parsed = JSON.parse(text);
    } catch {
      parsed = text;
    }
  }
  if (!res.ok) {
    const { message, fields } = friendlyFromBody(parsed, res.status);
    console.error("[AEGIS] API error", method, path, res.status, parsed);
    throw new ApiError(message, res.status, parsed, fields);
  }
  if (typeof parsed === "string" && res.headers.get("content-type")?.includes("text/html")) {
    // The SPA fallback answered: the API route does not exist (yet).
    console.error("[AEGIS] expected JSON, got HTML", method, path);
    throw new ApiError(TEXT.serverDown, res.status, parsed);
  }
  return parsed as T;
}

export const api = {
  get: <T>(path: string, signal?: AbortSignal) => request<T>("GET", path, undefined, signal),
  post: <T>(path: string, body?: unknown) => request<T>("POST", path, body ?? {}),
};

/* ------------------------------------------------------------------ types */
export type Severity = "High" | "Medium" | "Low";

/** One row of GET /api/runs (fields may be missing for old or failed runs). */
export interface RunSummary {
  run_id: string;
  started_at?: string | null;
  ended_at?: string | null;
  dataset?: "reference" | "test" | string | null;
  run_by?: string | null;
  status?: string | null;
  evidence_version?: number | null;
  completion_pct?: number | null;
  evidence_status?: "COMPLETE" | "INCOMPLETE" | string | null;
  alerts_total?: number | null;
  alerts_by_severity?: Partial<Record<Severity, number>> | null;
  rows_loaded?: number | null;
  replay_of?: string | null;
  [key: string]: unknown;
}

/** One of the 6 steps of a check (GET /api/runs/{run_id} -> stages). */
export type StageStatus = "done" | "failed" | "running" | "waiting" | "not_needed" | "not_run";
export interface Stage {
  key: "load" | "quality" | "detect" | "explain" | "review" | "evidence" | string;
  status: StageStatus | string;
  started_at?: string | null;
  ended_at?: string | null;
  duration_s?: number | null;
  warnings?: number;
  message?: string | null;
}

/** Body of GET /api/runs/{run_id} (docs/API.md). */
export interface RunDetail extends RunSummary {
  failure_message?: string | null;
  stages?: Stage[];
  counts?: {
    rows_loaded?: number | null;
    rows_excluded?: number | null;
    rows_clean?: number | null;
    alerts_total?: number | null;
    groups_total?: number | null;
    alerts_by_severity?: Partial<Record<Severity, number>> | null;
    alerts_by_method?: Record<string, number> | null;
    review_status?: Record<string, number> | null;
    alerts_decided?: number | null;
    alerts_open?: number | null;
    decisions_recorded?: number | null;
  };
  evidence?: {
    version?: number | null;
    versions?: number[];
    status?: string | null;
    completion_pct?: number | null;
    threshold_pct?: number | null;
    missing_count?: number | null;
    blockers?: unknown[] | null;
    status_reason?: string | null;
  };
  frozen?: boolean;
  evaluated?: boolean;
}

export interface Health {
  ok: boolean;
  aegis_version?: string;
  api_version?: string;
  [key: string]: unknown;
}

/** GET /api/runs may return a bare list or {runs: [...]}: accept both. */
export async function listRuns(signal?: AbortSignal): Promise<RunSummary[]> {
  const data = await api.get<RunSummary[] | { runs: RunSummary[] }>("/api/runs", signal);
  const runs = Array.isArray(data) ? data : Array.isArray(data?.runs) ? data.runs : [];
  return [...runs].sort((a, b) => String(b.started_at ?? b.run_id).localeCompare(String(a.started_at ?? a.run_id)));
}

export function getRun(runId: string, signal?: AbortSignal): Promise<RunDetail> {
  return api.get<RunDetail>(`/api/runs/${encodeURIComponent(runId)}`, signal);
}

export function getHealth(signal?: AbortSignal): Promise<Health> {
  return api.get<Health>("/api/health", signal);
}
