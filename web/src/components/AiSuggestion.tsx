import { useEffect, useRef, useState } from "react";
import { ApiError, assist, type AiSuggestion, type AssistStatus } from "../lib/api";
import { useT, type UiKey } from "../lib/i18n";
import { useSession } from "../lib/session";
import { OriginalText, OriginalTextTag } from "./OriginalText";

/**
 * "Ask AI for a suggestion" on You decide (D-070). The AI only SUGGESTS: "Use this suggestion" copies
 * the status and the draft reason into the form, and the person still saves the decision themselves.
 * Nothing is saved automatically. The AI text is shown as written (English) with the original-text tag.
 */

let statusCache: Promise<AssistStatus> | null = null;
function loadStatus(): Promise<AssistStatus> {
  if (!statusCache) {
    statusCache = assist.status().catch((e: unknown) => {
      statusCache = null; // try again next time
      throw e;
    });
  }
  return statusCache;
}

const CONFIDENCE: Record<string, UiKey> = {
  low: "Confidence: low",
  medium: "Confidence: medium",
  high: "Confidence: high",
};

interface Props {
  runId: string;
  alertId: string;
  /** decision statuses the form offers (a suggestion outside them is shown but cannot be used) */
  choosable: string[];
  /** called with the suggestion to keep (sent with the decision as ai_suggestion_id) or null */
  onSuggestion: (s: AiSuggestion | null) => void;
  /** "Use this suggestion": pre-fill the form */
  onUse: (s: AiSuggestion) => void;
}

export function AiSuggestionBox({ runId, alertId, choosable, onSuggestion, onUse }: Props) {
  const { t, label, official, apiMsg } = useT();
  const { session } = useSession();
  const [status, setStatus] = useState<AssistStatus | null>(null);
  const [statusError, setStatusError] = useState(false);
  const [busy, setBusy] = useState(false);
  const [seconds, setSeconds] = useState(0);
  const [error, setError] = useState<string | null>(null);
  const [suggestion, setSuggestion] = useState<AiSuggestion | null>(null);
  const [used, setUsed] = useState(false);
  const ctrl = useRef<AbortController | null>(null);

  useEffect(() => {
    let live = true;
    loadStatus()
      .then((s) => live && setStatus(s))
      .catch(() => live && setStatusError(true));
    return () => {
      live = false;
      ctrl.current?.abort();
    };
  }, []);

  useEffect(() => {
    if (!busy) return;
    setSeconds(0);
    const started = Date.now();
    const h = window.setInterval(() => setSeconds(Math.round((Date.now() - started) / 1000)), 1000);
    return () => window.clearInterval(h);
  }, [busy]);

  const off = session.public_mode
    ? t("AI suggestions are switched off on the online demo.")
    : statusError
      ? t("AI suggestions are not available on this server.")
      : status && !status.available
        ? status.reason_if_not
          ? apiMsg(status.reason_if_not)
          : t("AI suggestions are not available on this server.")
        : null;

  if (!status && !statusError && !session.public_mode) return null; // still asking the server (fast)
  if (off) {
    return (
      <p className="m-0 text-[13px] text-ink-muted" data-ai="off">
        {off}
      </p>
    );
  }

  async function ask() {
    ctrl.current?.abort();
    const c = new AbortController();
    ctrl.current = c;
    setBusy(true);
    setError(null);
    setSuggestion(null);
    setUsed(false);
    onSuggestion(null);
    try {
      const s = await assist.suggest(runId, alertId, c.signal);
      setSuggestion(s);
      onSuggestion(s);
    } catch (e) {
      if ((e as Error)?.name === "AbortError") return;
      setError(e instanceof ApiError ? e.message : t("The AI could not answer. You can still decide on your own."));
    } finally {
      if (ctrl.current === c) setBusy(false);
    }
  }

  async function ignore() {
    if (!suggestion) return;
    const s = suggestion;
    setSuggestion(null);
    setUsed(false);
    onSuggestion(null);
    try {
      await assist.reject(runId, alertId, s.suggestion_id);
    } catch {
      /* the decision itself is unaffected; the log entry stays "not used" */
    }
  }

  const usable = !!suggestion && choosable.includes(suggestion.suggested_status);
  const checks = (suggestion?.what_to_check ?? []).filter((x) => typeof x === "string" && x.trim()).slice(0, 3);

  return (
    <div className="flex flex-col gap-3" data-ai="on">
      {!suggestion && (
        <div className="flex flex-wrap items-center gap-3">
          <button type="button" onClick={ask} disabled={busy} className="btn-secondary disabled:cursor-wait disabled:opacity-70" aria-describedby="ai-note">
            <SparkIcon />
            {t("Ask AI for a suggestion")}
          </button>
          <span id="ai-note" className="text-[13px] text-ink-muted">
            {t("Optional. The AI only suggests; you decide and save.")}
          </span>
        </div>
      )}
      {busy && (
        <p role="status" className="m-0 flex items-center gap-2.5 text-[15px] text-ink-body">
          <Spinner />
          <span>
            {t("The AI is reading this alert…")}{" "}
            <span className="text-[13px] text-ink-muted">{t("This can take 10 to 30 seconds ({s} s).", { s: seconds })}</span>
          </span>
        </p>
      )}
      {error && (
        <p role="alert" className="m-0 rounded-xl bg-accent-soft px-4 py-3 text-[15px]">
          {error}
        </p>
      )}
      {suggestion && (
        <section
          aria-labelledby="ai-card-title"
          className="flex flex-col gap-3 rounded-xl border-2 border-dashed border-[#5C6370] bg-card px-4 py-4"
          data-testid="ai-suggestion"
        >
          <div className="flex flex-wrap items-center justify-between gap-2">
            <span id="ai-card-title" className="inline-flex items-center gap-1.5 rounded-full bg-ink px-3 py-1 text-xs font-semibold text-white">
              <SparkIcon size={14} />
              {t("AI suggestion – you decide")}
            </span>
            {suggestion.confidence && (
              <span className="rounded-full bg-chip px-2.5 py-1 text-xs font-semibold">
                {CONFIDENCE[String(suggestion.confidence).toLowerCase()]
                  ? t(CONFIDENCE[String(suggestion.confidence).toLowerCase()]!)
                  : String(suggestion.confidence)}
              </span>
            )}
          </div>
          <div className="flex flex-col gap-0.5">
            <span className="text-[13px] text-ink-muted">{t("Suggested decision")}</span>
            <span className="text-base font-bold">{label("status", suggestion.suggested_status)}</span>
            <span className="text-[11px] text-[#5C6370]">{t("Official status: {status}", { status: official("status", suggestion.suggested_status) })}</span>
            {suggestion.feedback_label && (
              <span className="text-[13px]">
                {label("field", "feedback_label")}: <b>{label("feedback", suggestion.feedback_label)}</b>
              </span>
            )}
          </div>
          {suggestion.reason_draft && (
            <div className="flex flex-col gap-1">
              <span className="text-[13px] text-ink-muted">{t("Draft reason")}</span>
              <OriginalText block className="m-0 rounded-lg bg-page px-3 py-2.5 text-[15px] leading-relaxed">
                {suggestion.reason_draft}
              </OriginalText>
            </div>
          )}
          {checks.length > 0 && (
            <div className="flex flex-col gap-1">
              <span className="text-[13px] text-ink-muted">
                {t("What to check")} <OriginalTextTag />
              </span>
              <ul lang="en" className="m-0 flex list-disc flex-col gap-1 pl-5 text-[15px]">
                {checks.map((c, i) => (
                  <li key={i}>{c}</li>
                ))}
              </ul>
            </div>
          )}
          {used ? (
            <p role="status" className="m-0 rounded-lg bg-done-bg px-3 py-2.5 text-[15px] font-semibold text-done">
              {t("Copied into the form below. Check it, change what you need, then click “Save my decision”.")}
            </p>
          ) : (
            <div className="flex flex-wrap gap-3">
              <button
                type="button"
                className="btn-secondary disabled:opacity-60"
                disabled={!usable}
                onClick={() => {
                  if (!suggestion) return;
                  onUse(suggestion);
                  setUsed(true);
                }}
              >
                {t("Use this suggestion")}
              </button>
              <button type="button" className="btn-secondary" onClick={ignore}>
                {t("Ignore")}
              </button>
            </div>
          )}
          {!usable && <span className="text-[13px] text-ink-muted">{t("This answer cannot be chosen for this alert, so it cannot be copied.")}</span>}
          <span className="text-xs text-ink-muted">
            {t("Made by {model}. Nothing is saved until you click “Save my decision”.", { model: suggestion.model || status?.model || "AI" })}
          </span>
        </section>
      )}
    </div>
  );
}

function Spinner() {
  return (
    <svg className="h-5 w-5 shrink-0 motion-safe:animate-spin" viewBox="0 0 24 24" fill="none" aria-hidden="true">
      <circle cx="12" cy="12" r="9" stroke="#EBEBEB" strokeWidth="3" />
      <path d="M21 12a9 9 0 0 0-9-9" stroke="#111111" strokeWidth="3" strokeLinecap="round" />
    </svg>
  );
}

function SparkIcon({ size = 18 }: { size?: number }) {
  return (
    <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <path d="M12 3l1.8 4.7L18.5 9.5l-4.7 1.8L12 16l-1.8-4.7L5.5 9.5l4.7-1.8L12 3z" />
      <path d="M19 15l.8 2.2L22 18l-2.2.8L19 21l-.8-2.2L16 18l2.2-.8L19 15z" />
    </svg>
  );
}
