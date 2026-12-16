/**
 * AEGIS – simple words (docs/05_UI_REDESIGN.md section 5).
 *
 * ONE file with every mapping "official term kept in data -> simple label shown first".
 * The official term is still stored and exported exactly as the backend produces it;
 * the UI shows the simple label first and the official term in small grey text.
 *
 * Use:  label("status", "Confirmed anomaly")   -> "Real problem"
 *       official("status", "Confirmed anomaly") -> "Confirmed anomaly"
 *       help("status", "Confirmed anomaly")     -> "The number is wrong and must be fixed."
 */

export interface Word {
  /** Simple label shown first. */
  label: string;
  /** Official term (as stored in data / SRS), shown in small grey text. */
  official: string;
  /** Optional one-line help sentence. */
  help?: string;
}

type Dict = Record<string, Word>;

/* ------------------------------------------------------------------ screens */
export const SCREENS = {
  home: { label: "Start a check", official: "Run", path: "/", step: 1 },
  alerts: { label: "Things to check", official: "Alerts", path: "/alerts", step: 2 },
  decide: { label: "You decide", official: "Review", path: "/decide", step: 3 },
  proof: { label: "Proof folder", official: "Evidence pack", path: "/proof", step: 4 },
  practice: { label: "Detection validation", official: "Evaluation", path: "/validation" },
  checks: { label: "All past checks", official: "Runs", path: "/checks" },
  timing: { label: "Reviewer timing test", official: "Reviewer-time test", path: "/timing-test" },
  trends: { label: "Trends over time", official: "Monitoring", path: "/trends" },
  settings: { label: "Settings & changes", official: "Governance", path: "/settings" },
} as const;
export type ScreenKey = keyof typeof SCREENS;

/* ----------------------------------------------------------- dictionaries */
export const DICTS = {
  /** Review statuses (FR-REV-01). */
  status: {
    New: { label: "Not decided yet", official: "New", help: "Nobody has decided on this alert yet." },
    "Confirmed anomaly": {
      label: "Real problem",
      official: "Confirmed anomaly",
      help: "The number is wrong and must be fixed.",
    },
    "Expected movement": {
      label: "Normal movement",
      official: "Expected movement",
      help: "Unusual, but there is a good reason.",
    },
    "False positive": {
      label: "False alarm",
      official: "False positive",
      help: "Nothing unusual here after all.",
    },
    Deferred: { label: "Decide later", official: "Deferred", help: "I need more information first." },
  } satisfies Dict,

  /** Importance (severity). */
  importance: {
    High: { label: "Check first", official: "High" },
    Medium: { label: "Check soon", official: "Medium" },
    Low: { label: "For info", official: "Low" },
  } satisfies Dict,

  /** Reason codes (technical design section 5). */
  reason: {
    CROSS_SERIES_INCONSISTENCY: { label: "Credit and ratio don't match", official: "CROSS_SERIES_INCONSISTENCY" },
    POINT_SPIKE: { label: "Sudden jump", official: "POINT_SPIKE" },
    POINT_DROP: { label: "Sudden drop", official: "POINT_DROP" },
    PERSISTENT_SHIFT: { label: "Jumped and stayed", official: "PERSISTENT_SHIFT" },
    PEER_DIVERGENCE: { label: "Unlike other countries", official: "PEER_DIVERGENCE" },
    UNUSUAL_COMBINATION: { label: "Unusual mix of movements", official: "UNUSUAL_COMBINATION" },
    STALE_SERIES: { label: "Same value repeated", official: "STALE_SERIES" },
    MISSING_PERIOD: { label: "A quarter is missing", official: "MISSING_PERIOD" },
    MISSING_VALUE: { label: "A value is empty", official: "MISSING_VALUE" },
    DUPLICATE: { label: "Same row twice", official: "DUPLICATE" },
    OUT_OF_LIMITS: { label: "Impossible value", official: "OUT_OF_LIMITS" },
    EVIDENCE_GAP: { label: "Something missing in the proof", official: "EVIDENCE_GAP" },
  } satisfies Dict,

  /** Series codes (profile BIS-CREDIT). */
  series: {
    CREDIT: { label: "Credit", official: "CREDIT" },
    RATIO: { label: "Credit ÷ GDP", official: "RATIO" },
    GAP: { label: "Credit gap", official: "GAP" },
    EVIDENCE: { label: "Proof folder", official: "EVIDENCE" },
  } satisfies Dict,

  /** Countries by full name (profile list). */
  country: {
    FR: { label: "France", official: "FR" },
    DE: { label: "Germany", official: "DE" },
    IT: { label: "Italy", official: "IT" },
    ES: { label: "Spain", official: "ES" },
    GB: { label: "United Kingdom", official: "GB" },
    US: { label: "United States", official: "US" },
    RUN: { label: "Whole check", official: "RUN" },
  } satisfies Dict,

  /** Units of the series (profile). */
  unit: {
    XDC_BN: { label: "billions, domestic currency", official: "XDC_BN" },
    PCT_GDP: { label: "% of GDP", official: "PCT_GDP" },
    PP_GDP: { label: "percentage points of GDP", official: "PP_GDP" },
  } satisfies Dict,

  /** Review form fields (RV-01). label = simple question; official = field name stored; help = placeholder. */
  field: {
    reason: { label: "Why?", official: "reason", help: "In one or two sentences" },
    proposed_action: {
      label: "What should be done?",
      official: "proposed_action",
      help: "e.g. Ask the data team to fix the 2016-Q1 value",
    },
    why_valid: {
      label: "Why is this movement normal?",
      official: "why_valid",
      help: "e.g. COVID-19 made GDP fall in 2020",
    },
    feedback_label: { label: "Why was it a false alarm?", official: "feedback_label", help: "Pick a reason" },
    information_needed: {
      label: "What information do you need?",
      official: "information_needed",
      help: "e.g. Confirmation from the BIS",
    },
    follow_up_owner: { label: "Who will follow up?", official: "follow_up_owner", help: "Name or ID" },
    target_review_date: { label: "Decide by (date)", official: "target_review_date", help: "" },
    reviewer_id: { label: "Your name or ID", official: "reviewer_id", help: "e.g. ahlem.b" },
    status: { label: "What do you think it is?", official: "status", help: "" },
    closed_by: { label: "Your name or ID", official: "closed_by", help: "" },
  } satisfies Dict,

  /** The 10 components of the proof folder (brief Appendix B), "What's inside". */
  evidenceItem: {
    run_identity: { label: "Who ran it and when", official: "Run identity" },
    input: { label: "The exact file used, with its fingerprint", official: "Input" },
    configuration: { label: "The settings used", official: "Configuration" },
    model: { label: "How each method works", official: "Model" },
    execution: { label: "Step-by-step log", official: "Execution" },
    alerts: { label: "Every alert with its explanation", official: "Alerts" },
    review: { label: "Your decisions", official: "Review" },
    output: { label: "Report and summary numbers", official: "Output" },
    reproducibility: { label: "How to run it again", official: "Reproducibility" },
    file_index: { label: "List of every file, with fingerprints", official: "File index" },
  } satisfies Dict,

  /** Evidence controls (catalogue EV-01..EV-04). */
  control: {
    "EV-01": { label: "Enough of the folder is complete", official: "EV-01 Evidence completeness" },
    "EV-02": { label: "Nothing essential is missing", official: "EV-02 Blocking items" },
    "EV-03": { label: "Nothing was changed", official: "EV-03 Verify integrity" },
    "EV-04": { label: "Running it again gives the same result", official: "EV-04 Replay" },
  } satisfies Dict,

  /** Feedback labels for a False alarm (profile review.feedback_labels). */
  feedback: {
    threshold_too_low: { label: "Limit too strict", official: "threshold_too_low" },
    genuine_economic_event: { label: "Real economic event", official: "genuine_economic_event" },
    data_revision: { label: "Data was revised", official: "data_revision" },
    method_limitation: { label: "Method limit", official: "method_limitation" },
    other: { label: "Other", official: "other" },
  } satisfies Dict,

  /** Datasets. */
  dataset: {
    reference: {
      label: "Original data",
      official: "Reference dataset",
      help: "The real BIS numbers, untouched.",
    },
    test: {
      label: "Validation data (known issues)",
      official: "Test dataset",
      help: "A copy of the original data with a sealed list of known issues, to measure how well AEGIS finds them.",
    },
    imported: {
      label: "Your file",
      official: "Imported dataset",
      help: "A file you uploaded, in the same format as the original data.",
    },
  } satisfies Dict,

  /** Detection methods ("Found by"). */
  method: {
    M0: { label: "Quality rules", official: "M0 Data-quality rules" },
    M1: { label: "Rule checks", official: "M1 Rule checks" },
    M2: { label: "Sudden jump or drop", official: "M2 Robust z-score" },
    M3: { label: "Jumped and stayed", official: "M3 Change-point (PELT)" },
    M4: { label: "Unlike other countries", official: "M4 Peer divergence" },
    M5: { label: "Machine learning: unusual mix", official: "M5 Isolation forest" },
    EV: { label: "Proof checks", official: "EV Evidence checks" },
  } satisfies Dict,

  /** Run statuses. */
  runStatus: {
    RUNNING: { label: "Running", official: "RUNNING" },
    COMPLETED: { label: "Finished", official: "COMPLETED" },
    FAILED_LOAD: { label: "Stopped: the file could not be opened", official: "FAILED_LOAD" },
    FAILED_QUALITY: { label: "Stopped: the quality check failed", official: "FAILED_QUALITY" },
    FAILED_DETECT: { label: "Stopped while looking for unusual values", official: "FAILED_DETECT" },
    FAILED_EXPLAIN: { label: "Stopped while writing explanations", official: "FAILED_EXPLAIN" },
    FAILED_EVIDENCE: { label: "Stopped while saving the proof", official: "FAILED_EVIDENCE" },
    UNKNOWN: { label: "Unknown – the check folder could not be read", official: "UNKNOWN" },
  } satisfies Dict,

  /** Status of one of the 6 steps (GET /api/runs/{run_id} -> stages[].status). */
  stageStatus: {
    done: { label: "Done", official: "done" },
    failed: { label: "Stopped here", official: "failed" },
    running: { label: "In progress", official: "running" },
    waiting: { label: "Waiting for you", official: "waiting" },
    not_needed: { label: "Nothing to decide", official: "not_needed" },
    not_run: { label: "Not started", official: "not_run" },
  } satisfies Dict,

  /** Evidence pack status. */
  evidenceStatus: {
    COMPLETE: { label: "Complete", official: "COMPLETE", help: "Nothing missing." },
    INCOMPLETE: { label: "Incomplete", official: "INCOMPLETE", help: "Something required is missing." },
  } satisfies Dict,

  /** The 6 steps of a check, shown live on Start a check. */
  stage: {
    load: { label: "Open the file", official: "load" },
    quality: { label: "Check quality", official: "quality" },
    detect: { label: "Find unusual values", official: "detect" },
    explain: { label: "Explain", official: "explain" },
    review: { label: "You decide", official: "review" },
    evidence: { label: "Save the proof", official: "evidence" },
  } satisfies Dict,

  /** Kinds of known issues in the validation data (evaluation by_error_type keys). */
  errorType: {
    single_value_spike_or_drop: { label: "Sudden jump or drop", official: "Single-value spike or drop" },
    sustained_level_shift: { label: "Jumped and stayed", official: "Sustained level shift" },
    repeated_value: { label: "Same value repeated", official: "Repeated value (stale)" },
    missing_row: { label: "A quarter is missing", official: "Missing row" },
    missing_value: { label: "A value is empty", official: "Missing value" },
    cross_series_inconsistency: { label: "Credit and ratio don't match", official: "Cross-series inconsistency" },
    duplicate_row: { label: "Same row twice", official: "Duplicate row" },
  } satisfies Dict,

  /** Key limits of the settings (profile parameter paths), in plain words. help = what the number means. */
  setting: {
    "detection.rules.stale.min_identical": {
      label: "Same value repeated: quarters in a row before an alert",
      official: "Stale series: identical values in a row",
    },
    "detection.rules.cross_series.max_implied_gdp_change_pct": {
      label: "Credit and ratio don't match: largest GDP change allowed (%)",
      official: "Cross-series: largest implied GDP change (%)",
    },
    "detection.robust_z.threshold": {
      label: "Sudden jump or drop: how unusual a change must be to raise an alert",
      official: "Robust z-score alert limit",
    },
    "detection.robust_z.high_if_score_at_least": {
      label: "Sudden jump or drop: score from which it becomes \"Check first\"",
      official: "Robust z-score: High severity from",
    },
    "detection.robust_z.window": {
      label: "Sudden jump or drop: quarters of history compared",
      official: "History window (quarters)",
    },
    "detection.changepoint.min_relative_shift": {
      label: "Jumped and stayed: smallest lasting change (0.1 = 10%)",
      official: "Change-point: minimum relative shift",
    },
    "detection.changepoint.min_duration_quarters": {
      label: "Jumped and stayed: quarters the new level must last",
      official: "Change-point: minimum duration (quarters)",
    },
    "detection.changepoint.penalty": {
      label: "Jumped and stayed: how strict the search for a new level is",
      official: "Change-point penalty",
    },
    "detection.peers.threshold": {
      label: "Unlike other countries: how different it must be to raise an alert",
      official: "Peer divergence alert limit",
    },
    "detection.peers.window": {
      label: "Unlike other countries: quarters of history compared",
      official: "History window (quarters)",
    },
    "detection.iforest.enabled": { label: "Machine learning switched on", official: "Isolation forest switched on" },
    "load.expected_rows": { label: "Rows expected in the data file", official: "load.expected_rows" },
    "load.row_tolerance_pct": { label: "Allowed difference in the number of rows (%)", official: "load.row_tolerance_pct" },
    "load.max_data_age_days": { label: "Oldest acceptable data (days since download)", official: "load.max_data_age_days" },
    "quality.stop_if_excluded_pct_above": {
      label: "Stop the check if more than this share of rows is set aside (%)",
      official: "quality.stop_if_excluded_pct_above",
    },
    "detection.robust_z.min_history": {
      label: "Sudden jump or drop: fewest quarters of history needed",
      official: "detection.robust_z.min_history",
    },
    "detection.changepoint.min_size": { label: "Jumped and stayed: fewest quarters per level", official: "detection.changepoint.min_size" },
    "detection.changepoint.compare_quarters": {
      label: "Jumped and stayed: quarters compared before and after",
      official: "detection.changepoint.compare_quarters",
    },
    "detection.peers.min_history": {
      label: "Unlike other countries: fewest quarters of history needed",
      official: "detection.peers.min_history",
    },
    "detection.iforest.n_estimators": { label: "Machine learning: number of trees", official: "detection.iforest.n_estimators" },
    "detection.iforest.max_samples": { label: "Machine learning: quarters drawn for each tree", official: "detection.iforest.max_samples" },
    "detection.iforest.min_history": {
      label: "Machine learning: fewest quarters of history needed",
      official: "detection.iforest.min_history",
    },
    "detection.iforest.score_threshold": { label: "Machine learning: score limit", official: "detection.iforest.score_threshold" },
    "detection.iforest.usual_range_spreads": {
      label: "Machine learning: width of the usual range (in typical spreads)",
      official: "detection.iforest.usual_range_spreads",
    },
    "detection.iforest.contamination": {
      label: "Machine learning: expected share of unusual quarters (used only without a score limit)",
      official: "detection.iforest.contamination",
    },
    "detection.iforest.random_seed": {
      label: "Machine learning: random seed (fixed starting number, same result every time)",
      official: "detection.iforest.random_seed",
    },
    "ranking.severity_weight.High": { label: "Ranking: weight of \"Check first\"", official: "ranking.severity_weight.High" },
    "ranking.severity_weight.Medium": { label: "Ranking: weight of \"Check soon\"", official: "ranking.severity_weight.Medium" },
    "ranking.severity_weight.Low": { label: "Ranking: weight of \"For info\"", official: "ranking.severity_weight.Low" },
    "review.deferred_escalation_days": {
      label: "Decide later: days late before telling the control owner",
      official: "review.deferred_escalation_days",
    },
    "evidence.retention_years": { label: "Proof folder: years it must be kept", official: "evidence.retention_years" },
    "evidence.completion_threshold_pct": {
      label: "Proof folder: smallest share that must be complete (%)",
      official: "Evidence completion minimum (%)",
    },
    "evidence.replay_score_tolerance": {
      label: "Run it again: largest score difference still counted as the same",
      official: "Replay score tolerance",
    },
  } satisfies Dict,

  /** Reviewer timing test: the two formats, the two orders and the two labels. */
  timingFormat: {
    A: { label: "Format A – bare list", official: "Format A", help: "Only the place, the quarter and the score. No explanation." },
    B: { label: "Format B – explained cards", official: "Format B", help: "The AEGIS explanation, the reasons and the numbers around it." },
  } satisfies Dict,
  timingOrder: {
    AB: { label: "A first, then B", official: "AB" },
    BA: { label: "B first, then A", official: "BA" },
  } satisfies Dict,
  timingLabel: {
    real: { label: "Real test", official: "real", help: "Real people decide; the times count as a measurement." },
    rehearsal: {
      label: "Rehearsal",
      official: "rehearsal",
      help: "A try-out of the tool. The times are not a measurement and no time saving can be claimed.",
    },
  } satisfies Dict,

  /** Other technical terms (small grey text, tooltips). */
  term: {
    run: { label: "Check", official: "Run" },
    alert: { label: "Thing to check", official: "Alert" },
    evidence: { label: "Proof folder", official: "Evidence pack" },
    hash: { label: "Fingerprint", official: "SHA-256 hash" },
    verify: { label: "Check nothing was changed", official: "Verify integrity (EV-03)" },
    replay: { label: "Run it again and compare", official: "Replay (EV-04)" },
    freeze: { label: "Lock the results", official: "Freeze" },
    recall: { label: "Known issues found", official: "Recall" },
    precision: { label: "Alerts that matched a known issue", official: "Precision" },
    evaluation: { label: "Detection validation", official: "Evaluation" },
    governance: { label: "Settings & changes", official: "Governance" },
    monitoring: { label: "Trends over time", official: "Monitoring" },
    runs: { label: "All past checks", official: "Runs" },
  } satisfies Dict,
} satisfies Record<string, Dict>;

export type WordKind = keyof typeof DICTS;

/** Unit of each series in the profile (for chart axes). */
export const SERIES_UNIT: Record<string, string> = { CREDIT: "XDC_BN", RATIO: "PCT_GDP", GAP: "PP_GDP" };

/** Simple label for a code; falls back to the code itself (never blank). */
export function label(kind: WordKind, code: string | null | undefined): string {
  if (code == null || code === "") return "—";
  return (DICTS[kind] as Dict)[code]?.label ?? code;
}

/** Official term for a code (small grey text); falls back to the code itself. */
export function official(kind: WordKind, code: string | null | undefined): string {
  if (code == null || code === "") return "";
  return (DICTS[kind] as Dict)[code]?.official ?? code;
}

/** Optional help sentence. */
export function help(kind: WordKind, code: string | null | undefined): string {
  if (code == null) return "";
  return (DICTS[kind] as Dict)[code]?.help ?? "";
}

/** All entries of one kind, in the order defined above (for dropdowns and legends). */
export function entries(kind: WordKind): Array<{ code: string } & Word> {
  return Object.entries(DICTS[kind] as Dict).map(([code, w]) => ({ code, ...w }));
}

/** Name of the data a check used: "Original data", "Validation data (known issues)" or "Your file: <name>" (D-060).
 *  The file name comes from the run summary sent by the API (first field present). */
export function runDataLabel(r: object | null | undefined): string {
  const x = r as { dataset?: string | null; [key: string]: unknown } | null | undefined;
  if (!x) return "—";
  if (x.dataset === "imported") {
    const n = [x.import_file_name, x.original_name, x.import_name, x.file_name, x.input_file].find((x) => typeof x === "string" && x);
    return n ? `Your file: ${String(n)}` : label("dataset", "imported");
  }
  return label("dataset", x.dataset ?? "");
}

/** Countries of the profile, in profile order (FR, DE, IT, ES, GB, US). */
export const PROFILE_COUNTRIES = ["FR", "DE", "IT", "ES", "GB", "US"] as const;

/** The 4 decisions a reviewer can choose (New is the starting state, not a choice). */
export const DECISIONS = ["Confirmed anomaly", "Expected movement", "False positive", "Deferred"] as const;

/** User roles (FR-UI-11). Only the Reviewer can save decisions. */
export const ROLES = [
  { code: "reviewer", label: "Reviewer", official: "Reviewer" },
  { code: "production_analyst", label: "Production analyst", official: "Production analyst" },
  { code: "control_owner", label: "Control owner", official: "Control owner" },
  { code: "auditor", label: "Auditor", official: "Auditor" },
  { code: "data_specialist", label: "Data specialist", official: "Data specialist" },
] as const;
export type RoleCode = (typeof ROLES)[number]["code"];

/**
 * V2 account roles (config/roles_v1.0.yaml, D-076). Several roles per person; the permissions add up.
 * Labels and hints only: the server decides what each role may do (it is the real guard).
 */
export const ACCOUNT_ROLES = [
  { code: "viewer", label: "Viewer", help: "Can look at everything. Cannot change anything." },
  { code: "reviewer", label: "Reviewer", help: "Decides on alerts, closes reviews, takes the timing test." },
  { code: "analyst", label: "Analyst", help: "Starts checks, imports files, runs checks again, locks and compares validation checks, asks for settings changes." },
  { code: "approver", label: "Approver", help: "Approves settings changes – never one they asked for themselves." },
  { code: "admin", label: "Administrator", help: "Manages people and their roles; can do everything." },
] as const;
export type AccountRole = (typeof ACCOUNT_ROLES)[number]["code"];

/** Permissions the screens check (names as in config/roles_v1.0.yaml). */
export type Permission =
  | "runs.start"
  | "runs.replay"
  | "imports.upload"
  | "practice.freeze"
  | "practice.evaluate"
  | "reviews.decide"
  | "reviews.close"
  | "model_opinion.ask"
  | "timing.run"
  | "settings.request"
  | "settings.approve"
  | "users.manage";

/** Which roles give a permission, for the "needs the ... role" hints (administrators have every one). */
export const PERMISSION_ROLES: Record<Permission, AccountRole[]> = {
  "runs.start": ["analyst"],
  "runs.replay": ["analyst"],
  "imports.upload": ["analyst"],
  "practice.freeze": ["analyst"],
  "practice.evaluate": ["analyst"],
  "reviews.decide": ["reviewer"],
  "reviews.close": ["reviewer"],
  "model_opinion.ask": ["reviewer", "analyst"],
  "timing.run": ["reviewer"],
  "settings.request": ["analyst"],
  "settings.approve": ["approver"],
  "users.manage": ["admin"],
};

/** Fixed sentences used on several screens. */
export const TEXT = {
  tagline: "Find it · Explain it · Prove it",
  /** FR-UI-12 (D-057): shown under the purpose sentence of Things to check and You decide. */
  alertNote: "Each alert is a possible issue, not a proven mistake – you decide.",
  auditorPrefix: "Technical detail for auditors:",
  genericError: "Something went wrong. Please try again in a moment.",
  serverDown: "AEGIS is not answering. Make sure the app was started with run_app.bat, then refresh this page.",
} as const;
