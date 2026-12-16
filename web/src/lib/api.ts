/**
 * Tiny API client for the AEGIS FastAPI layer (docs/API.md).
 * Every failure becomes an ApiError with a friendly message; the technical detail is kept
 * in `detail` and logged to the console, never shown as a stack trace.
 */
import { apiText, fixedText, tNow } from "./i18n";

/** Window event sent when the API asks the person to sign in first (401): back to the sign-in page. */
export const SIGNIN_EVENT = "aegis:signin";

/**
 * V2 (D-076/D-077): every /api address needs a signed-in account, so any 401 means "not signed in"
 * (except the sign-in link pages themselves, which answer 410 for a bad link).
 */
export function isSignInRefusal(status: number): boolean {
  return status === 401;
}

function signalLocked(path: string, status: number, _message: string, _body?: unknown, shown: string = _message): void {
  if (!isSignInRefusal(status) || path.startsWith("/api/auth/") || path.startsWith("/api/identity")) return;
  window.dispatchEvent(new CustomEvent(SIGNIN_EVENT, { detail: shown }));
}

export class ApiError extends Error {
  status: number;
  detail: unknown;
  /** Field-level errors (e.g. review validation): field name -> message ("form" = not about one field). */
  fields: Record<string, string>;
  /** Every plain message, in order (e.g. the verbatim validate_decision messages). */
  messages: string[];
  constructor(message: string, status: number, detail?: unknown, fields: Record<string, string> = {}) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.detail = detail;
    this.fields = fields;
    const b = detail && typeof detail === "object" ? (detail as Record<string, unknown>) : {};
    this.messages = Array.isArray(b.errors)
      ? (b.errors as unknown[]).map(String)
      : Array.isArray(b.fields)
        ? (b.fields as Array<Record<string, unknown>>).map((f) => String(f.message ?? ""))
        : [];
    this.messages = this.messages.map(apiText); // French when the message is known (English unchanged)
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
        fields[loc] = String(item.msg ?? tNow("Please check this field."));
      }
      message = tNow("Some fields need your attention.");
    }
    // AEGIS API shape: {"detail": "...", "fields": [{"field": "reason", "message": "..."}]}
    if (Array.isArray(b.fields)) {
      for (const f of b.fields as Array<Record<string, unknown>>) {
        const key = String(f.field ?? "form");
        const msg = apiText(String(f.message ?? tNow("Please check this field.")));
        fields[key] = fields[key] ? `${fields[key]} ${msg}` : msg;
      }
    }
    if (!message && typeof b.message === "string") message = b.message;
  }
  if (!message) {
    if (status === 404) message = tNow("We could not find what you asked for. It may have been moved or never existed.");
    else if (status >= 500) message = fixedText("genericError");
    else message = tNow("The request could not be completed. Please check your input and try again.");
  }
  // Never show something that looks like a traceback.
  if (/Traceback|File ".*", line \d+/.test(message)) message = fixedText("genericError");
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
    throw new ApiError(fixedText("serverDown"), 0, err);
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
    const shown = apiText(message); // French when known; the English text is still used to recognise the answer
    signalLocked(path, res.status, message, parsed, shown);
    throw new ApiError(shown, res.status, parsed, fields);
  }
  if (typeof parsed === "string" && res.headers.get("content-type")?.includes("text/html")) {
    // The SPA fallback answered: the API route does not exist (yet).
    console.error("[AEGIS] expected JSON, got HTML", method, path);
    throw new ApiError(fixedText("serverDown"), res.status, parsed);
  }
  return parsed as T;
}

export const api = {
  get: <T>(path: string, signal?: AbortSignal) => request<T>("GET", path, undefined, signal),
  post: <T>(path: string, body?: unknown, signal?: AbortSignal) => request<T>("POST", path, body ?? {}, signal),
  patch: <T>(path: string, body?: unknown, signal?: AbortSignal) => request<T>("PATCH", path, body ?? {}, signal),
  del: <T>(path: string, signal?: AbortSignal) => request<T>("DELETE", path, undefined, signal),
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
  replays?: {
    count?: number;
    last?: {
      original_run_id?: string;
      replay_run_id?: string;
      identical?: boolean;
      max_score_diff?: number | null;
      tolerance?: number | null;
      replayed_at?: string;
      message?: string;
    } | null;
  } | null;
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

/* ------------------------------------------------------- B2: start a check */
/** One dataset the user can check (GET /api/datasets). */
export interface DatasetInfo {
  key: "reference" | "test" | string;
  file_name?: string | null;
  rows?: number | null;
  /** List of country codes, or a count. */
  countries?: string[] | number | null;
  first_period?: string | null;
  last_period?: string | null;
  download_date?: string | null;
  units?: unknown;
  [key: string]: unknown;
}

export async function listDatasets(signal?: AbortSignal): Promise<DatasetInfo[]> {
  const data = await api.get<DatasetInfo[] | { datasets: DatasetInfo[] }>("/api/datasets", signal);
  return Array.isArray(data) ? data : Array.isArray(data?.datasets) ? data.datasets : [];
}

/** GET /api/profiles: active settings version and the list of versions (shape kept loose). */
export interface ProfilesInfo {
  active: string | null;
  versions: string[];
}

export async function getProfiles(signal?: AbortSignal): Promise<ProfilesInfo> {
  const data = await api.get<unknown>("/api/profiles", signal);
  const pick = (v: unknown): string | null =>
    v == null ? null : typeof v === "object" ? String((v as Record<string, unknown>).version ?? (v as Record<string, unknown>).profile_version ?? "") || null : String(v);
  if (Array.isArray(data)) {
    const versions = data.map(pick).filter((v): v is string => !!v);
    const act = data.find((d) => d && typeof d === "object" && (d as Record<string, unknown>).active === true);
    return { active: act ? pick(act) : versions[versions.length - 1] ?? null, versions };
  }
  const d = (data ?? {}) as Record<string, unknown>;
  const active = pick(d.active ?? d.active_version ?? d.version ?? d.profile_version);
  const raw = Array.isArray(d.versions) ? d.versions : Array.isArray(d.profiles) ? d.profiles : [];
  const versions = (raw as unknown[]).map(pick).filter((v): v is string => !!v);
  if (active && !versions.includes(active)) versions.push(active);
  return { active, versions };
}

export interface StartRunAnswer {
  job_id: string;
  run_id?: string | null;
  status?: string;
}

/** POST /api/runs -> 202 {job_id, run_id|null, status}. 409 = a check is already running; 422 = fields. */
export function startRun(body: { dataset: string; run_by: string; profile_version?: string; import_id?: string }): Promise<StartRunAnswer> {
  return api.post<StartRunAnswer>("/api/runs", body);
}

/** GET /api/jobs/{job_id}. */
export interface JobState {
  job_id?: string;
  /** queued | running | done | failed (older drafts called it `state`). */
  status?: string;
  state?: string;
  run_id?: string | null;
  stages?: Stage[];
  result?: (RunSummary & { message?: string }) | null;
  message?: string | null;
  detail?: string | null;
  [key: string]: unknown;
}

export function getJob(jobId: string, signal?: AbortSignal): Promise<JobState> {
  return api.get<JobState>(`/api/jobs/${encodeURIComponent(jobId)}`, signal);
}

/** All jobs since the server started, newest first (GET /api/jobs). */
export async function listJobs(signal?: AbortSignal): Promise<JobState[]> {
  const data = await api.get<JobState[]>("/api/jobs", signal);
  return Array.isArray(data) ? data : [];
}

/** Normalised job status: "queued" | "running" | "done" | "failed".
 *  The API sends RUNNING, COMPLETED, FAILED_LOAD … FAILED_EVIDENCE or FAILED_START. */
export function jobStatus(job: JobState | null | undefined): "queued" | "running" | "done" | "failed" {
  const s = String(job?.status ?? job?.state ?? "queued").toLowerCase();
  if (["done", "completed", "finished", "success", "succeeded"].includes(s)) return "done";
  if (s.startsWith("failed") || ["error", "crashed"].includes(s)) return "failed";
  if (["running", "started", "in_progress"].includes(s)) return "running";
  return "queued";
}

/* -------------------------------------------------------- B3: things to check */
/** One alert row (GET /api/runs/{id}/alerts -> alerts[]). Official names, as stored. */
export interface AlertRow {
  alert_id: string;
  group_id?: string | null;
  rank?: number | null;
  severity: Severity | string;
  country: string;
  series: string;
  period: string;
  reason_code: string;
  anomaly_code?: string | null;
  control_id?: string | null;
  /** Methods that flagged the same number (the alert's group). */
  methods?: string[] | null;
  method: string;
  score?: number | null;
  threshold?: number | null;
  value?: number | null;
  expected_low?: number | null;
  expected_high?: number | null;
  /** Backend explanation, shown verbatim (the official English text saved in the proof folder). */
  summary: string;
  /** French explanation for display only (null or absent = show the English summary). */
  summary_fr?: string | null;
  review_status?: string | null;
  [key: string]: unknown;
}

export interface AlertFilters {
  q?: string;
  country?: string;
  period_from?: string;
  period_to?: string;
  severity?: string;
  method?: string;
  status?: string;
  reason?: string;
  series?: string;
}

export interface AlertsAnswer {
  total: number;
  filtered: number;
  counts?: {
    by_severity?: Partial<Record<string, number>>;
    by_status?: Partial<Record<string, number>>;
    decided?: number;
    open?: number;
    [key: string]: unknown;
  };
  facets?: Record<string, unknown>;
  alerts: AlertRow[];
}

export function filtersToQuery(f: AlertFilters): string {
  const p = new URLSearchParams();
  for (const [k, v] of Object.entries(f)) if (v != null && String(v).trim() !== "") p.set(k, String(v).trim());
  const s = p.toString();
  return s ? `?${s}` : "";
}

export function listAlerts(runId: string, f: AlertFilters, signal?: AbortSignal): Promise<AlertsAnswer> {
  return api.get<AlertsAnswer>(`/api/runs/${encodeURIComponent(runId)}/alerts${filtersToQuery(f)}`, signal);
}

export function alertsCsvUrl(runId: string, f: AlertFilters = {}): string {
  return `/api/runs/${encodeURIComponent(runId)}/alerts.csv${filtersToQuery(f)}`;
}

export interface ChartPoint {
  period: string;
  value: number | null;
  [key: string]: unknown;
}
export interface SeriesLine {
  country?: string;
  series?: string;
  points: ChartPoint[];
  [key: string]: unknown;
}

/** GET /api/runs/{id}/alerts/{alert_id} (shape kept loose: parsed in AlertChart). */
export interface AlertDetailAnswer {
  alert: AlertRow & Record<string, unknown>;
  group?: (Record<string, unknown> & { alert_ids?: string[]; methods?: string[]; rank?: number; other_alerts?: AlertRow[] }) | null;
  review?: {
    current_status?: string | null;
    latest?: Record<string, unknown> | null;
    history?: Array<Record<string, unknown>>;
  } | null;
  /** The alert as a list row (value, expected_low/high, methods …). */
  item?: AlertRow | null;
  chart?: {
    points?: ChartPoint[];
    usual_range?: unknown;
    peers?: unknown;
    other_series?: unknown;
    unit?: string | null;
    [key: string]: unknown;
  } | null;
  [key: string]: unknown;
}

export function getAlert(runId: string, alertId: string, signal?: AbortSignal): Promise<AlertDetailAnswer> {
  return api.get<AlertDetailAnswer>(
    `/api/runs/${encodeURIComponent(runId)}/alerts/${encodeURIComponent(alertId)}`,
    signal,
  );
}

/* -------------------------------------------------------------- B4: you decide */
export interface ReviewRules {
  profile_version?: string;
  statuses: string[];
  automatic_status?: string;
  choosable_statuses: string[];
  common_required: string[];
  required_by_status: Record<string, string[]>;
  extra_by_status: Record<string, string[]>;
  field_labels: Record<string, string>;
  feedback_labels: string[];
  date_fields: string[];
  deciding_role?: string;
  [key: string]: unknown;
}

export function getReviewRules(runId: string, signal?: AbortSignal): Promise<ReviewRules> {
  return api.get<ReviewRules>(`/api/review-rules?run_id=${encodeURIComponent(runId)}`, signal);
}

/** One stored decision version (reviews.jsonl). */
export interface Decision {
  alert_id: string;
  version: number;
  status: string;
  reviewer_id: string;
  decided_at: string;
  reason: string;
  proposed_action?: string | null;
  why_valid?: string | null;
  feedback_label?: string | null;
  information_needed?: string | null;
  follow_up_owner?: string | null;
  target_review_date?: string | null;
  [key: string]: unknown;
}

export interface ReviewProgress {
  total: number;
  decided: number;
  open: number;
  all_decided: boolean;
}

export function saveDecision(
  runId: string,
  body: Record<string, string | undefined>,
): Promise<{ decision: Decision; progress: ReviewProgress }> {
  return api.post(`/api/runs/${encodeURIComponent(runId)}/reviews`, body);
}

export interface CloseReviewAnswer {
  run_id?: string;
  previous_version?: number | null;
  evidence_version?: number | null;
  status?: string | null;
  status_reason?: string | null;
  completion_pct?: number | null;
  missing_count?: number | null;
  blockers?: unknown[] | null;
  closed_by?: string;
  progress?: ReviewProgress;
}

export function closeReview(runId: string, closedBy: string, role: string): Promise<CloseReviewAnswer> {
  return api.post(`/api/runs/${encodeURIComponent(runId)}/close-review`, { closed_by: closedBy, role });
}

/* ----------------------------------------------------------- B5: proof folder */
export interface EvidenceItem {
  id: string;
  label?: string;
  present: boolean;
  applicable: boolean;
  numerator?: number;
  denominator?: number;
  excluded?: number;
  missing?: number;
  pct?: number | null;
}
export interface ManifestFile {
  path: string;
  sha256?: string;
  bytes?: number;
  component?: string;
  format?: string;
  status?: string;
  created_at?: string;
}
export interface EvidenceAnswer {
  run_id: string;
  version: number;
  versions: number[];
  latest_version?: number;
  status: string;
  status_reason?: string | null;
  completion_pct?: number | null;
  threshold?: number | null;
  numerator?: number | null;
  denominator?: number | null;
  excluded_count?: number | null;
  missing_count?: number | null;
  missing?: Array<{ item?: string; reason?: string; item_id?: string; section?: string; required?: boolean }>;
  blockers?: Array<Record<string, unknown> | string>;
  controls?: Record<string, { result?: string; plain?: string; detail?: string }>;
  items?: EvidenceItem[];
  created_at?: string | null;
  trigger?: string | null;
  manifest?: { file_count?: number; hash_algorithm?: string; files?: ManifestFile[]; note?: string } | null;
  folder_files?: string[];
  report_path?: string | null;
  download_path?: string | null;
  [key: string]: unknown;
}

export function getEvidence(runId: string, version?: number | null, signal?: AbortSignal): Promise<EvidenceAnswer> {
  const q = version ? `?version=${version}` : "";
  return api.get<EvidenceAnswer>(`/api/runs/${encodeURIComponent(runId)}/evidence${q}`, signal);
}

export interface VerifyAnswer {
  version?: number;
  intact: boolean;
  checked: number;
  ok: number;
  changed: string[];
  missing: string[];
  appended?: string[];
  extra?: string[];
  verified_at?: string;
  message?: string;
}

export function verifyEvidence(runId: string, version?: number | null): Promise<VerifyAnswer> {
  return api.post(`/api/runs/${encodeURIComponent(runId)}/verify`, version ? { version } : {});
}

export interface ReplayResult {
  original_run_id?: string;
  replay_run_id?: string;
  identical?: boolean;
  ids_identical?: boolean;
  alerts_compared?: number;
  alerts_original?: number;
  alerts_replay?: number;
  max_score_diff?: number | null;
  tolerance?: number | null;
  only_in_original?: string[];
  only_in_replay?: string[];
  scores_over_tolerance?: unknown[];
  replayed_at?: string;
  message?: string;
  [key: string]: unknown;
}

export function startReplay(runId: string, runBy: string): Promise<StartRunAnswer & { replay_of?: string }> {
  return api.post(`/api/runs/${encodeURIComponent(runId)}/replay`, { run_by: runBy });
}

/** Address of a file of the run folder (each path segment encoded). */
export function runFileUrl(runId: string, path: string): string {
  return `/api/runs/${encodeURIComponent(runId)}/files/${path.split("/").map(encodeURIComponent).join("/")}`;
}

export function evidenceZipUrl(runId: string, version: number, full = false): string {
  return `/api/runs/${encodeURIComponent(runId)}/evidence/${version}/download${full ? "?include=manifest" : ""}`;
}

/* ------------------------------------------------------------- B6: all past checks */
export interface RunsQuery {
  q?: string;
  dataset?: string;
  status?: string;
  replays?: "" | "exclude" | "only";
  date_from?: string;
  date_to?: string;
  /** COMPLETE | INCOMPLETE (D-13). */
  evidence_status?: string;
  /** 0–100: at least this share of the proof folder complete (D-13). */
  min_completion?: string;
}

/** GET /api/runs with the B6 filters (newest first). */
export async function searchRuns(f: RunsQuery, signal?: AbortSignal): Promise<RunSummary[]> {
  const p = new URLSearchParams();
  for (const [k, v] of Object.entries(f)) if (v != null && String(v).trim() !== "") p.set(k, String(v).trim());
  const s = p.toString();
  const data = await api.get<RunSummary[]>(`/api/runs${s ? `?${s}` : ""}`, signal);
  return Array.isArray(data) ? data : [];
}

/* ------------------------------------------------------------- B6: practice results */
export interface EvalState {
  frozen: boolean;
  evaluated: boolean;
  can_freeze: boolean;
  can_evaluate: boolean;
  alerts_unchanged_since_freeze?: boolean | null;
  practice_dataset?: string | null;
  is_practice_dataset: boolean;
}
export interface EvalError {
  id: string;
  error_type: string;
  error_type_label?: string;
  series_id?: string;
  country?: string;
  series?: string;
  periods?: string[];
  found: boolean;
  methods?: string[];
  matching_alert_ids?: string[];
  [key: string]: unknown;
}
export interface UnmatchedAlert {
  alert_id: string;
  anomaly_code?: string;
  method?: string;
  note?: string;
  period: string;
  rank?: number;
  reason_code: string;
  series_id: string;
  severity: string;
}
export interface Evaluation {
  run_id: string;
  evaluated_at?: string;
  frozen?: { alert_count?: number; frozen_at?: string; sha256?: string };
  matching_rule?: { id?: string; version?: string; file?: string; sha256?: string; text?: string };
  register?: { file?: string; sha256?: string; hash_check?: string; error_count_declared?: number; errors_read?: number };
  counts: {
    errors_total: number;
    errors_found: number;
    errors_missed: number;
    alerts_total: number;
    alerts_matching: number;
    alerts_unmatched: number;
    groups_total?: number;
    groups_matching?: number;
  };
  recall?: number | null;
  precision?: number | null;
  group_precision?: number | null;
  by_error_type?: Record<string, { errors: number; found: number; missed: number; methods?: Record<string, number> }>;
  errors?: EvalError[];
  unmatched_alerts?: UnmatchedAlert[];
  [key: string]: unknown;
}
export interface FrozenRecord {
  run_id?: string;
  dataset?: string;
  frozen_at?: string;
  frozen_by?: string;
  file?: string;
  sha256?: string;
  alert_count?: number;
  alert_ids_sha256?: string;
  note?: string;
}
export interface EvaluationAnswer {
  run_id: string;
  dataset?: string;
  state: EvalState;
  matching_rule?: { id?: string; version?: string; applies_to_dataset?: string; text?: string; file?: string } | null;
  frozen?: FrozenRecord | null;
  evaluation?: Evaluation | null;
}

export function getEvaluation(runId: string, signal?: AbortSignal): Promise<EvaluationAnswer> {
  return api.get<EvaluationAnswer>(`/api/runs/${encodeURIComponent(runId)}/evaluation`, signal);
}
export function freezeRun(runId: string, by: string, role?: string): Promise<FrozenRecord & { message?: string; already_frozen?: boolean }> {
  return api.post(`/api/runs/${encodeURIComponent(runId)}/freeze`, { by, role });
}
export function evaluateRun(runId: string, by: string): Promise<Evaluation & { message?: string }> {
  return api.post(`/api/runs/${encodeURIComponent(runId)}/evaluate`, { by });
}

/* ------------------------------------------------------------- B6: reviewer timing test */
export interface RtSettings {
  version?: string;
  min_alerts: number;
  max_alerts: number;
  default_alerts: number;
  one_alert_per_group?: boolean;
  formats?: Record<string, string>;
  orders: string[];
  labels: string[];
  max_seconds_per_decision?: number;
}
export interface RtSessionRow {
  session_id: string;
  run_id: string;
  reviewer_id: string;
  format_order: string;
  label: string;
  n_alerts: number;
  created_at?: string;
  decided_A?: number;
  decided_B?: number;
  complete?: boolean;
}
export interface RtSession {
  session_id: string;
  run_id: string;
  dataset?: string;
  reviewer_id: string;
  format_order: string;
  label: string;
  alert_ids: string[];
  n_alerts: number;
  created_at?: string;
  selection?: { method?: string; seed?: number };
  settings_version?: string;
  formats?: Record<string, string>;
}
export interface RtDecision {
  alert_id: string;
  format: string;
  status: string;
  seconds: number;
  version?: number;
  position?: string;
  [key: string]: unknown;
}
export interface RtSessionAnswer {
  session: RtSession;
  decisions: RtDecision[];
  latest: RtDecision[];
  progress: { A?: number; B?: number };
  n_alerts: number;
}
export interface RtBareAlert {
  alert_id: string;
  series_id: string;
  period: string;
  score?: number | null;
}
export interface RtResults {
  label: string;
  label_note?: string;
  sessions?: number;
  reviewers?: number;
  decisions?: number;
  per_format?: Record<string, { n?: number; median_seconds?: number | null; mean_seconds?: number | null }>;
  median_seconds_A?: number | null;
  median_seconds_B?: number | null;
  time_difference_pct?: number | null;
  time_saving_note?: string;
  agreement_pct?: number | null;
  pairs_compared?: number;
  disagreements?: Array<{ session_id?: string; alert_id: string; status_A?: string; status_B?: string }>;
  unresolved?: number;
  unresolved_no_decision?: number;
  unresolved_deferred?: number;
  order_effect?: { note?: string; [key: string]: unknown };
  per_session?: Array<{ session_id: string; reviewer_id: string; label: string; format_order: string; n_alerts: number; decisions: number; median_A?: number | null; median_B?: number | null; agreement_pct?: number | null }>;
  [key: string]: unknown;
}

export const rt = {
  settings: (signal?: AbortSignal) => api.get<RtSettings>("/api/reviewer-time/settings", signal),
  sessions: (signal?: AbortSignal) => api.get<RtSessionRow[]>("/api/reviewer-time/sessions", signal),
  create: (body: { run_id: string; reviewer_id: string; format_order: string; n_alerts?: number; alert_ids?: string[]; label: string }) =>
    api.post<RtSession>("/api/reviewer-time/sessions", body),
  session: (id: string, signal?: AbortSignal) =>
    api.get<RtSessionAnswer>(`/api/reviewer-time/sessions/${encodeURIComponent(id)}`, signal),
  alerts: <T = unknown>(id: string, format: "A" | "B", signal?: AbortSignal) =>
    api.get<T[]>(`/api/reviewer-time/sessions/${encodeURIComponent(id)}/alerts?format=${format}`, signal),
  decide: (id: string, body: { format: string; alert_id: string; status: string; seconds: number; started_at?: string; ended_at?: string }) =>
    api.post<RtDecision>(`/api/reviewer-time/sessions/${encodeURIComponent(id)}/decisions`, body),
  results: (id: string, signal?: AbortSignal) =>
    api.get<RtResults>(`/api/reviewer-time/sessions/${encodeURIComponent(id)}/results`, signal),
  summary: (label: string, signal?: AbortSignal) =>
    api.get<RtResults>(`/api/reviewer-time/summary?label=${encodeURIComponent(label)}`, signal),
  resultsMdUrl: (id: string) => `/api/reviewer-time/sessions/${encodeURIComponent(id)}/results.md`,
  summaryMdUrl: (label: string) => `/api/reviewer-time/summary.md?label=${encodeURIComponent(label)}`,
};

/* ------------------------------------------------------------- B6: trends over time */
export interface ThresholdRow {
  method: string;
  control_id?: string | null;
  param: string;
  setting: string;
  value: unknown;
}
export interface MonitoringRun {
  run_id: string;
  started_at?: string | null;
  dataset?: string | null;
  status?: string | null;
  replay_of?: string | null;
  profile_version?: string | null;
  alerts_total?: number | null;
  alerts_by_severity?: Partial<Record<string, number>> | null;
  alerts_by_method?: Record<string, number> | null;
  groups_total?: number | null;
  rows_excluded?: number | null;
  evidence_version?: number | null;
  evidence_status?: string | null;
  completion_pct?: number | null;
  review_status?: Record<string, number> | null;
  alerts_decided?: number | null;
  alerts_open?: number | null;
}
export interface MonitoringAnswer {
  source?: string;
  runs: MonitoringRun[];
  evaluations: Array<{ run_id: string; started_at?: string; errors_total?: number; errors_found?: number; errors_missed?: number; recall?: number | null; precision?: number | null; evaluated_at?: string }>;
  thresholds: ThresholdRow[];
}
export function getMonitoring(f: { dataset?: string; replays?: string }, signal?: AbortSignal): Promise<MonitoringAnswer> {
  const p = new URLSearchParams();
  if (f.dataset) p.set("dataset", f.dataset);
  if (f.replays) p.set("replays", f.replays);
  const s = p.toString();
  return api.get<MonitoringAnswer>(`/api/monitoring${s ? `?${s}` : ""}`, signal);
}

/* ------------------------------------------------------------- B6: settings & changes */
export interface ActiveProfile {
  path?: string;
  version?: string;
  set_at?: string | null;
  set_by?: string | null;
  change_id?: string | null;
  source?: string;
  reason?: string | null;
}
export interface SettingsAnswer {
  active: ActiveProfile;
  profile_id?: string;
  version?: string;
  content?: Record<string, unknown>;
  thresholds: ThresholdRow[];
}
export interface ProfileVersion {
  path: string;
  file?: string;
  id?: string;
  version: string;
  effective_date?: string;
  previous_version?: string | null;
  valid?: boolean;
  active?: boolean;
  sha256?: string;
}
export interface ProfilesAnswer {
  active: ActiveProfile;
  versions: ProfileVersion[];
}
export interface Control {
  id: string;
  name?: string;
  /** French name for display only (null or absent = show the English name). */
  name_fr?: string | null;
  objective?: string;
  type?: string;
  stage?: string;
  rule?: string;
  parameters?: string;
  threshold?: string;
  severity_on_fail?: string;
  frequency?: string;
  owner?: string;
  on_failure?: string;
  version?: string;
  [key: string]: unknown;
}
export interface CatalogueAnswer {
  file?: string;
  version?: string;
  effective_date?: string;
  owner_role?: string;
  controls: Control[];
}
export interface ChangeRecord {
  change_id: string;
  at?: string;
  requested_by?: string;
  approved_by?: string | null;
  reason?: string;
  param: string;
  old_value?: unknown;
  new_value?: unknown;
  old_version?: string;
  new_version?: string;
  new_file?: string;
  new_file_sha256?: string;
  non_regression?: { result?: string; message?: string; alerts_added?: unknown; alerts_removed?: unknown; [key: string]: unknown } | null;
  activated?: boolean;
  /** V2 four-eyes: waiting | approved | rejected | before_four_eyes */
  approval?: { status?: string; by?: string | null; at?: string | null; reason?: string | null } | null;
  [key: string]: unknown;
}
export const gov = {
  settings: (signal?: AbortSignal) => api.get<SettingsAnswer>("/api/settings", signal),
  profiles: (signal?: AbortSignal) => api.get<ProfilesAnswer>("/api/profiles", signal),
  catalogue: (signal?: AbortSignal) => api.get<CatalogueAnswer>("/api/catalogue", signal),
  changes: async (signal?: AbortSignal) => {
    const d = await api.get<ChangeRecord[]>("/api/changes", signal);
    return Array.isArray(d) ? d : [];
  },
  requestChange: (body: { param: string; value: string; requested_by: string; reason: string; activate: boolean; role: string; approved_by?: string }) =>
    api.post<{ job_id: string; kind?: string; status?: string }>("/api/changes", body),
  activate: (body: { version: string; by: string; reason: string; role: string }) =>
    api.post<ActiveProfile & { message?: string }>("/api/profiles/activate", body),
};

/* ------------------------------------------------------------- B7: reminders */
export interface Reminder {
  alert_id: string;
  target_review_date?: string | null;
  days_overdue?: number | null;
  follow_up_owner?: string | null;
  escalate?: boolean;
}
export interface ReviewsAnswer {
  run_id: string;
  decisions: Decision[];
  latest?: Record<string, Decision>;
  current_status?: Record<string, string>;
  counts?: { decided?: number; open?: number; total?: number; decisions_recorded?: number };
  reminders?: Reminder[];
  evidence_versions?: number[];
}
export function getReviews(runId: string, signal?: AbortSignal): Promise<ReviewsAnswer> {
  return api.get<ReviewsAnswer>(`/api/runs/${encodeURIComponent(runId)}/reviews`, signal);
}

/* ------------------------------------------------------------- D-060: import new data */
/** One imported file (POST /api/imports answer and GET /api/imports items). Shape kept loose. */
export interface ImportInfo {
  import_id: string;
  file_name?: string | null;
  original_name?: string | null;
  rows?: number | null;
  columns?: string[] | null;
  countries?: string[] | number | null;
  series?: string[] | number | null;
  first_period?: string | null;
  last_period?: string | null;
  sha256?: string | null;
  uploaded_by?: string | null;
  uploaded_at?: string | null;
  /** V2: "BIS download" (converted) or "AEGIS file" (saved as uploaded); absent on older servers. */
  source?: string | null;
  /** V2: every uploaded file name, in upload order. */
  original_names?: string[] | null;
  /** V2: one entry per CSV read (the uploaded file, or the CSV inside its ZIP). */
  converted_from?: ImportSource[] | null;
  /** V2: plain sentences from the server, shown as they are (French when known). */
  notes?: string[] | null;
  [key: string]: unknown;
}
export interface ImportSource {
  name?: string | null;
  member?: string | null;
  format?: string | null;
  dataset?: string | null;
  rows_read?: number | null;
  rows_kept?: number | null;
  sha256?: string | null;
}

export async function listImports(signal?: AbortSignal): Promise<ImportInfo[]> {
  const d = await api.get<ImportInfo[] | { imports: ImportInfo[] }>("/api/imports", signal);
  return Array.isArray(d) ? d : Array.isArray(d?.imports) ? d.imports : [];
}

/** POST /api/imports (multipart: one "file" field per file + uploaded_by; several files = BIS downloads,
 *  the server checks the limit). 422 = refused with fields, message verbatim. */
export async function uploadImport(files: File | File[], uploadedBy: string): Promise<ImportInfo> {
  const form = new FormData();
  for (const f of Array.isArray(files) ? files : [files]) form.append("file", f);
  form.append("uploaded_by", uploadedBy);
  let res: Response;
  try {
    res = await fetch("/api/imports", { method: "POST", body: form, headers: { Accept: "application/json" } });
  } catch (err) {
    throw new ApiError(fixedText("serverDown"), 0, err);
  }
  const text = await res.text();
  let body: unknown = undefined;
  try {
    body = text ? JSON.parse(text) : undefined;
  } catch {
    body = text;
  }
  if (!res.ok) {
    const { message, fields } = friendlyFromBody(body, res.status);
    const shown = apiText(message);
    signalLocked("/api/imports", res.status, message, body, shown);
    throw new ApiError(shown, res.status, body, fields);
  }
  return body as ImportInfo;
}

export const importTemplateUrl = "/api/imports/template.csv";

/* ------------------------------------------------- D-074: experimental model opinion (information only) */
/** GET /api/model-service/status (no network call); with ?check=true the server calls the service now. */
/** D-084: the language-model part of GET /api/model-service/status (no network call). */
export interface LlmStatus {
  available: boolean;
  reason_if_not?: string | null;
  model?: string | null;
  label?: string | null;
  note?: string | null;
  allowed_datasets?: string[] | null;
  busy?: boolean | null;
}
/** D-084: the language-model part of ?check=true (server reachable, model present; no chat). */
export interface LlmCheck {
  reachable: boolean;
  model?: string | null;
  model_present?: boolean | null;
  digest?: string | null;
  error?: string | null;
}
export interface ModelServiceCheck {
  llm?: LlmCheck | null;
  reachable: boolean;
  health?: unknown;
  model_versions?: Record<string, unknown> | null;
  latency_ms?: number | null;
  error?: string | null;
}
export interface ModelServiceStatus {
  available: boolean;
  reason_if_not?: string | null;
  label?: string | null;
  note?: string | null;
  engine?: string | null;
  top_k?: number | null;
  service_host?: string | null;
  settings_version?: string | null;
  check?: ModelServiceCheck | null;
  llm?: LlmStatus | null;
}
export interface NotComputed {
  feature: string;
  why?: string | null;
}
/** One part of an opinion (plausibility or volume stability). */
export interface OpinionPart {
  ok: boolean;
  skipped?: boolean;
  label?: string | null;
  probabilities?: Record<string, number> | null;
  confidence?: number | null;
  /** the service's own confidence in % (else confidence x 100) */
  confidence_pct?: number | null;
  service_latency_ms?: number | null;
  model_version?: string | null;
  inputs?: Record<string, number | null> | null;
  sources?: Record<string, string> | null;
  not_computed?: NotComputed[] | null;
  error?: string | null;
  latency_ms?: number | null;
}
export interface ControlMatch {
  control_id: string;
  name?: string | null;
  name_en?: string | null;
  name_fr?: string | null;
  control_en?: string | null;
  control_fr?: string | null;
  metadata?: { control_en?: string | null; control_fr?: string | null; [key: string]: unknown } | null;
  score?: number | null;
  confidence_pct?: number | null;
  in_aegis_catalogue?: boolean;
}
export interface ControlsEngine {
  engine: string;
  top_control?: string | null;
  top_confidence_pct?: number | null;
  /** true when top_confidence_pct is below the settings level; `hint` is the text to show */
  unsure?: boolean;
  hint?: string | null;
  top: ControlMatch[];
}
export interface ControlsPart {
  ok: boolean;
  skipped?: boolean;
  engine?: string | null;
  top_k?: number | null;
  text_sent?: string | null;
  unsure_below_pct?: number | null;
  engines?: ControlsEngine[] | null;
  error?: string | null;
  latency_ms?: number | null;
}
interface OpinionBase {
  opinion_id: string;
  run_id: string;
  at?: string | null;
  label?: string | null;
  note?: string | null;
  experimental?: boolean;
  changes_nothing?: boolean;
  model_versions?: Record<string, unknown> | null;
  messages?: string[] | null;
}
/** D-084: the language model's answer on one alert (experimental, information only). */
export interface LlmOpinion {
  model?: string | null;
  control_id?: string | null;
  control_name?: string | null;
  /** Control name and stage in each language (absent on older servers: use control_name / stage). */
  control_name_en?: string | null;
  control_name_fr?: string | null;
  stage?: string | null;
  stage_en?: string | null;
  stage_fr?: string | null;
  /** Language the model answered in ("en" / "fr"); absent on older servers (their answers are French). */
  lang?: string | null;
  nature?: string | null;
  explanation?: string | null;
  recommended_action?: string | null;
  explanation_words?: number | null;
  flags?: string[] | null;
  agrees_with_aegis?: boolean | null;
  aegis_control_id?: string | null;
  aegis_control_name?: string | null;
  aegis_control_name_en?: string | null;
  aegis_control_name_fr?: string | null;
  latency_ms?: number | null;
  asked_by?: string | null;
  asked_at?: string | null;
  digest?: string | null;
  in_catalogue?: boolean | null;
  opinion_id?: string | null;
  job_id?: string | null;
  label?: string | null;
  note?: string | null;
}
/** D-084: GET …/alerts/{id}/model-opinion/llm (no model call); the full alert opinion has the same keys. */
export interface LlmLatest {
  llm_latest?: LlmOpinion | null;
  llm_available?: boolean | null;
  llm_unavailable_reason?: string | null;
  llm_running_job_id?: string | null;
}
/** D-084: GET /api/model-opinion/llm/jobs/{job_id}. */
export interface LlmJob {
  job_id: string;
  kind?: string;
  status: "RUNNING" | "DONE" | "FAILED" | string;
  run_id?: string;
  alert_id?: string;
  asked_by?: string | null;
  created_at?: string | null;
  ended_at?: string | null;
  llm?: LlmOpinion | null;
  detail?: string | null;
}
export interface AlertOpinion extends OpinionBase, LlmLatest {
  alert_id: string;
  plausibility?: OpinionPart | null;
  controls?: ControlsPart | null;
}
export interface QualityOpinion extends OpinionBase {
  volume_stability?: OpinionPart | null;
}
export const modelService = {
  status: (check = false, signal?: AbortSignal) =>
    api.get<ModelServiceStatus>(`/api/model-service/status${check ? "?check=true" : ""}`, signal),
  alertOpinion: (runId: string, alertId: string, signal?: AbortSignal) =>
    api.get<AlertOpinion>(`/api/runs/${encodeURIComponent(runId)}/alerts/${encodeURIComponent(alertId)}/model-opinion`, signal),
  /** D-084: start the language-model opinion (background job, about 40 s) -> 202 {job_id}. */
  /** lang = the screen language: the model answers in it (older servers ignore it and answer in French). */
  askLlm: (runId: string, alertId: string, lang: "en" | "fr") =>
    api.post<{ job_id: string }>(`/api/runs/${encodeURIComponent(runId)}/alerts/${encodeURIComponent(alertId)}/model-opinion/llm`, { lang }),
  llmLatest: (runId: string, alertId: string, signal?: AbortSignal) =>
    api.get<LlmLatest>(`/api/runs/${encodeURIComponent(runId)}/alerts/${encodeURIComponent(alertId)}/model-opinion/llm`, signal),
  llmJob: (jobId: string, signal?: AbortSignal) =>
    api.get<LlmJob>(`/api/model-opinion/llm/jobs/${encodeURIComponent(jobId)}`, signal),
  qualityOpinion: (runId: string, signal?: AbortSignal) =>
    api.get<QualityOpinion>(`/api/runs/${encodeURIComponent(runId)}/quality/model-opinion`, signal),
};

/* ------------------------------------------------- D-076/D-078: accounts, sign-in by email (no password) */
/** GET /api/auth/me and POST /api/auth/login answer (401 / 403 when not signed in). */
export interface Me {
  signed_in?: boolean;
  email: string;
  roles: string[];
  permissions: string[];
  is_superadmin?: boolean;
  can_manage_users?: boolean;
}
export interface AccountUser {
  email: string;
  roles: string[];
  permissions?: string[];
  active: boolean;
  is_superadmin?: boolean;
  created_at?: string | null;
  created_by?: string | null;
  updated_at?: string | null;
  updated_by?: string | null;
  last_sign_in_at?: string | null;
}
export interface RoleInfo {
  name: string;
  label?: string | null;
  description?: string | null;
  permissions?: string[];
}
export interface UsersAnswer {
  users: AccountUser[];
  roles: RoleInfo[];
  /** permission -> what it allows (plain English) */
  permissions?: Record<string, string>;
  admin_role?: string;
  default_roles?: string[];
  allowed_domains?: string[];
  superadmin_email?: string;
  /** true only for the superadmin */
  can_grant_admin?: boolean;
  you?: string | null;
  session_days?: number;
}
export interface UserAnswer {
  user: AccountUser;
  message?: string | null;
}
const userPath = (email: string) => `/api/admin/users/${encodeURIComponent(email)}`;
export const auth = {
  me: (signal?: AbortSignal) => api.get<Me>("/api/auth/me", signal),
  login: (email: string) => api.post<Me>("/api/auth/login", { email }),
  logout: () => api.post<{ signed_in: boolean }>("/api/auth/logout", {}),
  users: (signal?: AbortSignal) => api.get<UsersAnswer>("/api/admin/users", signal),
  addUser: (email: string, roles: string[]) => api.post<UserAnswer>("/api/admin/users", { email, roles }),
  updateUser: (email: string, body: { roles?: string[]; active?: boolean }) => api.patch<UserAnswer>(userPath(email), body),
  /** D-081: real delete (the history of the person's actions is kept). 200 {deleted, message}. */
  deleteUser: (email: string) => api.del<{ deleted?: boolean | string; message?: string | null }>(userPath(email)),
};

/* ------------------------------------------------- V2 four-eyes settings approvals (D-076) */
export interface ApprovalAnswer {
  change_id: string;
  decision: "approved" | "rejected" | string;
  by?: string;
  at?: string;
  reason?: string | null;
  new_version?: string;
  activated?: boolean;
  message?: string | null;
}
export const approvals = {
  approve: (changeId: string, reason: string) =>
    api.post<ApprovalAnswer>(`/api/changes/${encodeURIComponent(changeId)}/approve`, reason ? { reason } : {}),
  reject: (changeId: string, reason: string) =>
    api.post<ApprovalAnswer>(`/api/changes/${encodeURIComponent(changeId)}/reject`, { reason }),
};
