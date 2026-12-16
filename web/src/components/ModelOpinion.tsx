/**
 * "Experimental model opinion – for information only" (D-074).
 *
 * The AEGIS server (never the browser) asks the team's own model service. The opinion NEVER changes
 * alert scores, severity, the review or the evidence rules: it is shown for information only.
 * The service is called only when the person clicks "Ask the models" (never on page load).
 * Hidden when the server says the service is not available (status.available false: not set up, or
 * switched off on the online demo by its settings); administrators then see one small line.
 * D-079: it may be shown online too; asking needs the permission model_opinion.ask.
 */
import { useEffect, useRef, useState, type ReactNode } from "react";
import {
  ApiError,
  modelService,
  type LlmLatest,
  type LlmOpinion,
  type AlertOpinion,
  type ControlMatch,
  type ModelServiceStatus,
  type NotComputed,
  type OpinionPart,
  type QualityOpinion,
} from "../lib/api";
import { useT, type I18n, type UiKey } from "../lib/i18n";
import { useAccess } from "../lib/identity";
import { LockMark } from "../lib/session";
import { OriginalText } from "./OriginalText";

/* ------------------------------------------------------------------ status (read once) */
let statusPromise: Promise<ModelServiceStatus | null> | null = null;
/** GET /api/model-service/status once per page load (it makes no network call to the service). */
function loadStatus(): Promise<ModelServiceStatus | null> {
  if (!statusPromise)
    statusPromise = modelService.status().catch(() => {
      statusPromise = null; // try again next time
      return null;
    });
  return statusPromise;
}

export function useModelStatus(): ModelServiceStatus | null | undefined {
  const [st, setSt] = useState<ModelServiceStatus | null | undefined>(undefined);
  useEffect(() => {
    let alive = true;
    void loadStatus().then((s) => alive && setSt(s));
    return () => {
      alive = false;
    };
  }, []);
  return st;
}

/* ------------------------------------------------------------------ words */
type Kind = "good" | "mid" | "bad" | "none";
const LABEL_KIND: Record<string, Kind> = {
  Plausible: "good",
  Doubtful: "mid",
  Implausible: "bad",
  Stable: "good",
  Drifting: "mid",
  Broken: "bad",
};
const KIND_CLS: Record<Kind, { chip: string; bar: string }> = {
  good: { chip: "bg-done-bg text-done", bar: "bg-done" },
  mid: { chip: "bg-soon-bg text-soon", bar: "bg-progress-amber" },
  bad: { chip: "bg-accent-soft text-accent", bar: "bg-accent" },
  none: { chip: "bg-chip text-ink", bar: "bg-ink-faint" },
};
const LABEL_WORD: Record<string, UiKey> = {
  Plausible: "Plausible",
  Doubtful: "Doubtful",
  Implausible: "Implausible",
  Stable: "Stable",
  Drifting: "Drifting",
  Broken: "Broken",
};
/** Plain name of each value sent (docs/API.md §14 field mapping). */
const INPUT_WORD: Record<string, UiKey> = {
  credit_chg_pct: "Credit change this quarter (%)",
  ratio_chg_pct: "Credit-to-GDP ratio change this quarter (%)",
  implied_gdp_chg_pct: "Implied GDP change this quarter (%)",
  credit_z: "How unusual the credit change is (robust z)",
  ratio_z: "How unusual the ratio change is (robust z)",
  peer_dev_credit: "Credit change compared with the other countries",
  peer_dev_ratio: "Ratio change compared with the other countries",
  row_ratio_vs_baseline: "Rows received ÷ rows expected (1 = as expected)",
  missing_rate_pct: "Missing values (%)",
  duplicate_rate_pct: "Duplicate rows set aside (%)",
  drift_4q_pct: "Change in the number of rows over 4 quarters (%)",
};

function labelText(t: I18n["t"], code: string | null | undefined): string {
  if (!code) return "—";
  const k = LABEL_WORD[code];
  return k ? t(k) : code;
}
function inputName(t: I18n["t"], code: string): string {
  const k = INPUT_WORD[code];
  return k ? t(k) : code;
}

/** "credit_z" -> plain name; why -> the server's reason (in English, marked as such). */
function NotComputedList({ items }: { items: NotComputed[] }) {
  const { t } = useT();
  if (!items.length) return null;
  return (
    <div className="flex flex-col gap-1 rounded-xl bg-chip px-3.5 py-2.5">
      <span className="text-[13px] font-semibold">{t("Not computed (sent as empty, never guessed):")}</span>
      <ul className="m-0 flex list-disc flex-col gap-0.5 pl-5 text-[13px] text-ink-body">
        {items.map((n) => (
          <li key={n.feature}>
            <b className="font-semibold">{inputName(t, n.feature)}</b>
            {n.why ? (
              <>
                {" – "}
                <OriginalText>{n.why}</OriginalText>
              </>
            ) : null}
          </li>
        ))}
      </ul>
    </div>
  );
}

/** Label chip + confidence + one small bar per class. */
function LabelBlock({ part, classes, title }: { part: OpinionPart; classes: string[]; title: string }) {
  const { t, fmt } = useT();
  const kind = LABEL_KIND[part.label ?? ""] ?? "none";
  const probs = part.probabilities ?? null;
  const pct = (p: number | null | undefined) => (typeof p === "number" ? fmt.pct(Math.round(p * 1000) / 10) : "—");
  const confPct =
    typeof part.confidence_pct === "number" ? part.confidence_pct : typeof part.confidence === "number" ? part.confidence * 100 : null;
  return (
    <div className="flex flex-col gap-2.5">
      <span className="text-[13px] font-semibold">{title}</span>
      <div className="flex flex-wrap items-center gap-2.5">
        <span className={`chip ${KIND_CLS[kind].chip}`}>{labelText(t, part.label)}</span>
        {confPct !== null && (
          <span className="text-[13px] text-ink-muted">{t("Confidence {pct}", { pct: fmt.pct(Math.round(confPct * 10) / 10) })}</span>
        )}
      </div>
      {probs && (
        <ul className="m-0 flex list-none flex-col gap-1.5 p-0" aria-label={t("Probability of each answer")}>
          {[...classes, ...Object.keys(probs).filter((k) => !classes.includes(k))].map((c) => {
            const p = typeof probs[c] === "number" ? probs[c]! : null;
            const k = LABEL_KIND[c] ?? "none";
            return (
              <li key={c} className="grid grid-cols-[96px_minmax(0,1fr)_52px] items-center gap-2 text-[13px]">
                <span>{labelText(t, c)}</span>
                <span className="relative block h-2 rounded bg-chip" aria-hidden="true">
                  <span className={`absolute left-0 top-0 h-2 rounded ${KIND_CLS[k].bar}`} style={{ width: `${Math.max(0, Math.min(1, p ?? 0)) * 100}%` }} />
                </span>
                <span className="text-right tabular-nums">{pct(p)}</span>
              </li>
            );
          })}
        </ul>
      )}
    </div>
  );
}

function controlName(m: ControlMatch, lang: "en" | "fr"): string | null {
  // name_fr / name come from the prediction metadata (control_fr / control_en), docs/API.md §14
  const fr = m.name_fr ?? m.control_fr ?? m.metadata?.control_fr ?? null;
  const en = m.name_en ?? m.control_en ?? m.metadata?.control_en ?? m.name ?? null;
  return (lang === "fr" ? fr || en : en || fr) || null;
}

/** Top 3 controls that best match the alert summary. */
function ControlsBlock({ opinion }: { opinion: AlertOpinion }) {
  const { t, fmt, lang } = useT();
  const c = opinion.controls;
  if (!c) return null;
  if (!c.ok)
    return (
      <div className="flex flex-col gap-1">
        <span className="text-[13px] font-semibold">{t("Controls that best match this alert")}</span>
        <p className="m-0 text-[13px] text-ink-muted">{c.error ? <ApiText text={c.error} /> : t("The controls sorter gave no answer.")}</p>
      </div>
    );
  const engines = (c.engines ?? []).filter((e) => Array.isArray(e.top) && e.top.length);
  return (
    <div className="flex flex-col gap-2">
      <span className="text-[13px] font-semibold">{t("Controls that best match this alert")}</span>
      {engines.length === 0 && <p className="m-0 text-[13px] text-ink-muted">{t("The controls sorter gave no answer.")}</p>}
      {engines.map((e) => {
        const top = e.top.slice(0, c.top_k ?? 3);
        const itemPct = (m: ControlMatch) =>
          typeof m.confidence_pct === "number" ? m.confidence_pct : typeof m.score === "number" ? m.score * 100 : null;
        return (
          <div key={e.engine} className="flex flex-col gap-1.5">
            {engines.length > 1 && <span className="text-xs text-ink-muted">{t("Model: {name}", { name: e.engine })}</span>}
            <ol className="m-0 flex list-none flex-col gap-1.5 p-0">
              {top.map((m, i) => {
                const name = controlName(m, lang);
                return (
                  <li key={`${m.control_id}-${i}`} className="flex items-start gap-2.5 rounded-lg border border-line px-3 py-2 text-[13px]">
                    <span className="mono shrink-0 pt-px font-semibold">{m.control_id}</span>
                    <span className="flex min-w-0 flex-1 flex-col gap-1">
                      <span className="break-words">{name ?? "—"}</span>
                      {m.in_aegis_catalogue === false && (
                        <span className="self-start rounded-full bg-chip px-2 py-0.5 text-xs font-semibold text-ink-muted">{t("not an AEGIS control")}</span>
                      )}
                    </span>
                    {itemPct(m) !== null && <span className="shrink-0 tabular-nums text-ink-muted">{fmt.pct(Math.round(itemPct(m)! * 10) / 10)}</span>}
                  </li>
                );
              })}
            </ol>
            {e.unsure && (
              <p className="m-0 text-[13px] font-semibold text-soon">
                {typeof e.top_confidence_pct === "number" ? `${fmt.pct(Math.round(e.top_confidence_pct * 10) / 10)} – ` : ""}
                {e.hint ? <ApiText text={e.hint} /> : t("The model is unsure: no control stands out for this alert.")}
              </p>
            )}
          </div>
        );
      })}
    </div>
  );
}

/** API texts: French when known, else as sent. */
function ApiText({ text }: { text: string }) {
  const { apiMsg } = useT();
  return <>{apiMsg(text)}</>;
}

/** Values sent to the service, in a collapsible box. */
function WhatWasSent({ inputs, textSent, messages }: { inputs?: Record<string, number | null> | null; textSent?: string | null; messages?: string[] | null }) {
  const { t, fmt } = useT();
  const rows = Object.entries(inputs ?? {});
  if (!rows.length && !textSent) return null;
  return (
    <details className="rounded-xl border border-line px-3.5">
      <summary className="min-h-[44px] cursor-pointer py-3 text-[13px] font-semibold">{t("What was sent")}</summary>
      <div className="flex flex-col gap-2 pb-3">
        <p className="m-0 text-xs text-ink-muted">{t("Only public BIS numbers and the AEGIS alert text are sent. Nothing else leaves AEGIS.")}</p>
        {rows.length > 0 && (
          <table className="w-full border-collapse text-[13px]">
            <caption className="sr-only">{t("Values sent to the model service")}</caption>
            <tbody>
              {rows.map(([k, v]) => (
                <tr key={k} className="align-top">
                  <th scope="row" className="border-b border-chip py-1.5 pr-3 text-left font-normal">
                    {inputName(t, k)}
                    <span className="mono block text-[11px] text-ink-muted">{k}</span>
                  </th>
                  <td className="border-b border-chip py-1.5 text-right tabular-nums">{typeof v === "number" ? fmt.number(v, 2) : t("empty")}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
        {textSent && (
          <div className="flex flex-col gap-1">
            <span className="text-xs font-semibold">{t("Text sent to the controls sorter")}</span>
            <OriginalText block className="m-0 rounded-lg bg-page p-2.5 text-[13px]">{textSent}</OriginalText>
          </div>
        )}
        {messages && messages.length > 0 && (
          <ul className="m-0 list-disc pl-5 text-xs text-ink-muted">
            {messages.map((m, i) => (
              <li key={i}>
                <OriginalText>{m}</OriginalText>
              </li>
            ))}
          </ul>
        )}
      </div>
    </details>
  );
}

/** "path: value" lines of the model versions, in small print. */
export function flattenVersions(v: unknown, prefix = "", out: string[] = []): string[] {
  if (v == null) return out;
  if (typeof v !== "object") {
    out.push(prefix ? `${prefix}: ${String(v)}` : String(v));
    return out;
  }
  for (const [k, x] of Object.entries(v as Record<string, unknown>)) flattenVersions(x, prefix ? `${prefix}.${k}` : k, out);
  return out;
}

type ModelKind = "plausibility" | "controls" | "volume";

/** "xgboost" -> "XGBoost", "xlm-roberta-base" -> "XLM-RoBERTa", ... (display only). */
function algorithmName(algo: unknown, key: string): string {
  const a = `${typeof algo === "string" ? algo : ""} ${key}`.toLowerCase();
  if (a.includes("xgb")) return "XGBoost";
  if (a.includes("xlm") || a.includes("roberta")) return "XLM-RoBERTa";
  if (a.includes("tfidf") || a.includes("tf-idf")) return "TF-IDF";
  return typeof algo === "string" && algo ? algo : key;
}

/** The model entry of model_versions.models for one kind (the real /models shape, docs/API.md §14). */
function findModel(models: Record<string, unknown>, kind: ModelKind): [string, Record<string, unknown>] | null {
  const keys = Object.keys(models);
  const pick =
    kind === "controls"
      ? keys.find((k) => k.includes("controls") && k.includes("xlmr")) ?? keys.find((k) => k.includes("controls") && !k.includes("tfidf")) ?? keys.find((k) => k.includes("controls"))
      : keys.find((k) => k.includes(kind === "volume" ? "volume" : "plausibility"));
  const v = pick ? models[pick] : null;
  return pick && v && typeof v === "object" ? [pick, v as Record<string, unknown>] : null;
}

/** "2026-12-15T10:02:00" -> "15 Dec 2026" / "15 déc. 2026" (display only; unreadable text kept as is). */
function trainedDate(iso: string, lang: "en" | "fr"): string {
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso;
  return d.toLocaleDateString(lang === "fr" ? "fr-FR" : "en-GB", { day: "numeric", month: "short", year: "numeric" });
}

function SmallPrint({ opinion, kinds, extra }: { opinion: AlertOpinion | QualityOpinion; kinds: ModelKind[]; extra?: Array<string | null | undefined> }) {
  const { t, fmt, lang } = useT();
  const mv = (opinion.model_versions ?? null) as Record<string, unknown> | null;
  const models = mv && mv.models && typeof mv.models === "object" ? (mv.models as Record<string, unknown>) : {};
  const kindWord: Record<ModelKind, string> = { plausibility: t("plausibility"), controls: t("controls"), volume: t("volume") };
  const num = (x: unknown) => (typeof x === "number" ? x : typeof x === "string" && x.trim() && !Number.isNaN(Number(x)) ? Number(x) : null);
  const parts: string[] = [];
  for (const kind of kinds) {
    const found = findModel(models, kind);
    if (!found) continue;
    const [key, m] = found;
    const f1 = num(m.validation_macro_f1 ?? m.macro_f1 ?? m.f1);
    const acc = num(m.accuracy);
    const metric =
      acc !== null && kind === "controls"
        ? t("accuracy {pct}", { pct: fmt.pct(Math.round((acc <= 1 ? acc * 100 : acc) * 10) / 10) })
        : f1 !== null
          ? t("F1 {v}", { v: f1.toLocaleString(lang === "fr" ? "fr-FR" : "en-GB", { minimumFractionDigits: 2, maximumFractionDigits: 2 }) })
          : acc !== null
            ? t("accuracy {pct}", { pct: fmt.pct(Math.round((acc <= 1 ? acc * 100 : acc) * 10) / 10) })
            : "";
    parts.push(`${kindWord[kind]} ${algorithmName(m.algorithm, key)}${metric ? ` (${metric})` : ""}`);
  }
  const trained = mv && typeof mv.registry_created_at === "string" ? trainedDate(mv.registry_created_at, lang) : null;
  const versions = flattenVersions(mv);
  const more = [...(extra ?? []).filter(Boolean)] as string[];
  return (
    <div className="flex flex-col gap-1">
      <p className="auditor m-0 break-words">
        {parts.length ? `${t("Models:")} ${parts.join(" · ")}` : t("Models: details below")}
        {trained ? ` · ${t("trained {date}", { date: trained })}` : ""}
        {" · "}
        {t("opinion {id}, {when}", { id: opinion.opinion_id, when: opinion.at ? fmt.when(opinion.at) : "—" })}
      </p>
      {(versions.length > 0 || more.length > 0) && (
        <details className="text-xs text-ink-muted">
          <summary className="min-h-[44px] cursor-pointer py-3 font-semibold">{t("Model details")}</summary>
          <ul className="m-0 list-none p-0 pb-2 font-mono text-[11px] leading-relaxed">
            {[...versions, ...more].map((v, i) => (
              <li key={i} className="break-all">
                {v}
              </li>
            ))}
          </ul>
        </details>
      )}
    </div>
  );
}

/* ------------------------------------------------------------------ the shared frame */
function Frame({
  status,
  ask,
  busy,
  error,
  children,
  idBase,
  intro,
}: {
  status: ModelServiceStatus;
  ask: () => void;
  busy: boolean;
  error: string | null;
  children: ReactNode;
  idBase: string;
  intro: string;
}) {
  const { t, apiMsg } = useT();
  const { can, why } = useAccess();
  const allowed = can("model_opinion.ask");
  const [secs, setSecs] = useState(0);
  useEffect(() => {
    if (!busy) return;
    setSecs(0);
    const id = window.setInterval(() => setSecs((s) => s + 1), 1000);
    return () => window.clearInterval(id);
  }, [busy]);
  return (
    <section className="flex flex-col gap-3 rounded-card border border-dashed border-field bg-card p-4" aria-labelledby={`${idBase}-title`}>
      <div className="flex flex-col gap-1">
        <h3 id={`${idBase}-title`} className="m-0 flex flex-wrap items-center gap-2 text-[15px] font-extrabold">
          {t("Experimental model opinion – for information only")}
          <span className="rounded-full bg-chip px-2 py-0.5 text-[11px] font-semibold uppercase tracking-[0.06em] text-ink-muted">{t("Experimental")}</span>
        </h3>
        <p className="m-0 text-[13px] leading-normal text-ink-muted">{intro}</p>
        <p className="m-0 text-[13px] font-semibold leading-normal text-ink-body">
          {t("It changes nothing: not the scores, not the importance, not the review. You decide.")}
        </p>
      </div>
      <div className="flex flex-wrap items-center gap-3">
        <button
          type="button"
          className="btn-secondary min-h-[44px] px-4 py-2 text-[15px] disabled:cursor-not-allowed disabled:opacity-60"
          onClick={ask}
          disabled={busy || !allowed}
          title={allowed ? undefined : why("model_opinion.ask")}
        >
          <LockMark perm="model_opinion.ask" />
          {busy ? t("Asking the models…") : t("Ask the models")}
        </button>
        {busy && (
          <span role="status" className="text-[13px] text-ink-muted">
            {t("Usually a few seconds ({s} s).", { s: secs })}
          </span>
        )}
        {!allowed && <span className="text-[13px] text-ink-muted">{why("model_opinion.ask")}</span>}
      </div>
      {error && (
        <p role="alert" className="m-0 rounded-xl border border-[#F5C2C7] bg-accent-soft px-4 py-3 text-[15px]">
          {apiMsg(error)}
        </p>
      )}
      {children}
      {status.service_host && (
        <span className="auditor">{t("Model service: {host} · settings v{v}", { host: status.service_host, v: status.settings_version ?? "—" })}</span>
      )}
    </section>
  );
}

/** Hidden when the service is off; admins see one small line instead. */
function useGate(): { show: boolean; status: ModelServiceStatus | null | undefined; adminLine: ReactNode } {
  const status = useModelStatus();
  const { isAdmin } = useAccess();
  const { t, apiMsg } = useT();
  if (!status) return { show: false, status, adminLine: null };
  if (!status.available)
    return {
      show: false,
      status,
      adminLine: isAdmin ? (
        <p className="m-0 text-xs text-ink-muted">
          {t("Experimental model opinion: not set up on this server.")} {status.reason_if_not ? apiMsg(status.reason_if_not) : ""}
        </p>
      ) : null,
    };
  return { show: true, status, adminLine: null };
}

function useAsk<T>(call: (signal: AbortSignal) => Promise<T>, resetKey: string) {
  const { text } = useT();
  const [state, setState] = useState<{ busy: boolean; data: T | null; error: string | null }>({ busy: false, data: null, error: null });
  const ctrl = useRef<AbortController | null>(null);
  useEffect(() => {
    // another alert or check: forget the answer
    ctrl.current?.abort();
    setState({ busy: false, data: null, error: null });
    return () => ctrl.current?.abort();
  }, [resetKey]);
  const ask = () => {
    ctrl.current?.abort();
    const c = new AbortController();
    ctrl.current = c;
    setState((s) => ({ ...s, busy: true, error: null }));
    call(c.signal)
      .then((data) => !c.signal.aborted && setState({ busy: false, data, error: null }))
      .catch((e: unknown) => {
        if ((e as Error)?.name === "AbortError" || c.signal.aborted) return;
        setState((s) => ({ ...s, busy: false, error: e instanceof ApiError ? e.message : text("genericError") }));
      });
  };
  return { ...state, ask };
}

/* ------------------------------------------------------------------ language model (D-084) */
const LLM_POLL_MS = 2000;
const LLM_GIVE_UP_S = 240;
/** Known flag codes -> plain words; other flags are shown as sent (underscores as spaces). */
const FLAG_WORD: Record<string, UiKey> = {
  over_80_words: "longer than 80 words",
  too_long: "longer than 80 words",
  explanation_too_long: "longer than 80 words",
  unknown_control: "unknown control",
  control_not_checked: "the list of controls could not be read, so the control was not checked",
  not_in_aegis_catalogue: "not an AEGIS control",
  invalid_json: "answer not in the expected form",
  missing_fields: "some parts of the answer are missing",
  language_not_followed: "The model did not answer in the requested language.",
};

/** Pick the text for the screen language: the language's own field, else the plain field, else the other language. */
function inLang(lang: "en" | "fr", en?: string | null, fr?: string | null, plain?: string | null): string | null {
  const pick = (v?: string | null) => (typeof v === "string" && v.trim() ? v : null);
  return (lang === "fr" ? pick(fr) ?? pick(plain) ?? pick(en) : pick(en) ?? pick(plain) ?? pick(fr)) ?? null;
}

type LlmState =
  | { kind: "idle" }
  | { kind: "running"; startedAt: number }
  | { kind: "done"; llm: LlmOpinion }
  | { kind: "error"; message: string };

/** Display only: the model ends its explanation with an invented example ("Exemple : …"), not about the alert.
 *  Split at the first marker so it can be shown apart; the log keeps the full raw text. */
const EXAMPLE_MARK = /(^|[\s.;,()])(exemple|example)[\s\u00a0\u202f]*:/i;
function splitExample(text: string): { main: string; example: string | null } {
  const m = EXAMPLE_MARK.exec(text);
  if (!m) return { main: text, example: null };
  const main = text.slice(0, m.index + m[1].length).replace(/[\s–—-]+$/, "").trim();
  const example = text.slice(m.index + m[0].length).trim();
  if (!main || !example) return { main: text, example: null };
  return { main, example };
}

/** The answer of the language model: control, AEGIS comparison, its text in a disclosure, small print. */
function LlmAnswer({ llm }: { llm: LlmOpinion }) {
  const { t, fmt, apiMsg, lang } = useT();
  const flags = (llm.flags ?? []).filter(Boolean);
  // Language asked for (older servers send no lang: their answers are always French). When the server
  // flags language_not_followed, the text is in the other language: the chip says so, no extra note.
  const asked: "en" | "fr" = llm.lang === "en" ? "en" : "fr";
  const notFollowed = flags.includes("language_not_followed");
  const answerLang: "en" | "fr" = notFollowed ? (asked === "en" ? "fr" : "en") : asked;
  const hasNewFields = llm.control_name_en != null || llm.control_name_fr != null;
  const controlName = inLang(lang, llm.control_name_en, llm.control_name_fr, llm.control_name);
  // the plain control_name / stage of an older server are in the answer's language
  const controlLang = hasNewFields ? lang : answerLang;
  const stage = inLang(lang, llm.stage_en, llm.stage_fr, llm.stage);
  // AEGIS control name: only in the screen language (never the other language as a fallback)
  const aegisName = (lang === "fr" ? llm.aegis_control_name_fr : llm.aegis_control_name_en) ?? llm.aegis_control_name ?? null;
  const answerNote =
    notFollowed || answerLang === lang
      ? null
      : llm.lang
        ? answerLang === "fr"
          ? t("Answer given in French (asked while the screen was in French)")
          : t("Answer given in English (asked while the screen was in English)")
        : t("Answer given in French.");
  const said = llm.explanation ? splitExample(llm.explanation) : null;
  const flagText = (f: string) => (FLAG_WORD[f] ? t(FLAG_WORD[f]!) : apiMsg(f.replace(/_/g, " ")));
  return (
    <div className="flex flex-col gap-2" aria-live="polite">
      <div className="flex flex-wrap items-baseline gap-x-2 gap-y-1 rounded-lg border border-line px-3 py-2 text-[13px]">
        <span className="mono font-semibold">{llm.control_id ?? "—"}</span>
        <span className="min-w-0 flex-1 break-words" lang={controlLang}>
          {controlName ?? "—"}
          {stage ? <span className="text-ink-muted"> · {stage}</span> : null}
        </span>
      </div>
      {llm.agrees_with_aegis === true && (
        <span className="self-start rounded-full bg-done-bg px-2.5 py-1 text-xs font-semibold text-done">{t("Same control as AEGIS")}</span>
      )}
      {llm.agrees_with_aegis === false && (
        <span className="self-start rounded-full bg-soon-bg px-2.5 py-1 text-xs font-semibold text-soon">
          {llm.aegis_control_id
            ? t("Different control from AEGIS (AEGIS: {id})", { id: aegisName ? `${llm.aegis_control_id} ${aegisName}` : llm.aegis_control_id })
            : t("Different control from AEGIS")}
        </span>
      )}
      {answerNote && (llm.explanation || llm.recommended_action) && <span className="text-xs text-ink-muted">{answerNote}</span>}
      {(llm.explanation || llm.recommended_action) && (
        <details className="rounded-xl border border-line px-3.5">
          <summary className="min-h-[44px] cursor-pointer py-3 text-[13px] font-semibold">{t("What the model says and suggests")}</summary>
          <div className="flex flex-col gap-2.5 pb-3">
            {llm.explanation && (
              <div className="flex flex-col gap-1">
                <span className="text-xs font-semibold">{t("What the model says")}</span>
                <span className="text-xs text-ink-muted">{t("The model's own description of the control – not a proof.")}</span>
                <p lang={answerLang} className="m-0 whitespace-pre-line rounded-lg bg-page p-2.5 text-[13px] leading-relaxed">
                  {said?.main}
                </p>
                {said?.example && (
                  <p className="m-0 text-xs leading-relaxed text-ink-muted">
                    <span className="font-semibold">{t("Example given by the model (invented, not about this alert)")}</span>
                    {" – "}
                    <span lang={answerLang}>{said.example}</span>
                  </p>
                )}
              </div>
            )}
            {llm.recommended_action && (
              <div className="flex flex-col gap-1">
                <span className="text-xs font-semibold">{t("Suggested next step")}</span>
                <p lang={answerLang} className="m-0 whitespace-pre-line rounded-lg bg-page p-2.5 text-[13px] leading-relaxed">
                  {llm.recommended_action}
                </p>
              </div>
            )}
            {llm.nature && <span className="text-xs text-ink-muted">{t("Nature: {v}", { v: llm.nature })}</span>}
            {llm.note && <span className="text-xs text-ink-muted">{apiMsg(llm.note)}</span>}
          </div>
        </details>
      )}
      {flags.length > 0 && (
        <span className="flex flex-wrap gap-1.5">
          {flags.map((f) => (
            <span key={f} className="rounded-full bg-chip px-2 py-0.5 text-xs text-ink-muted">
              {flagText(f)}
            </span>
          ))}
        </span>
      )}
      <p className="auditor m-0 break-words">
        {[
          typeof llm.latency_ms === "number" ? t("answered in {s} s", { s: fmt.number(Math.round(llm.latency_ms / 100) / 10, 1) }) : null,
          llm.model ? t("model {m}", { m: llm.model }) : null,
          llm.asked_by ? t("asked by {name}", { name: llm.asked_by }) : null,
          llm.asked_at ? fmt.when(llm.asked_at) : null,
          typeof llm.explanation_words === "number" ? t("{n} words", { n: llm.explanation_words }) : null,
          llm.opinion_id ? t("opinion {id}", { id: llm.opinion_id }) : null,
        ]
          .filter(Boolean)
          .join(" · ")}
      </p>
    </div>
  );
}

/** Third experimental opinion (D-084): the team's language model, run as a background job on click.
 *  On load it reads the cheap GET …/model-opinion/llm (no model call) and resumes a running question. */
function LlmRow({ runId, alertId, fromOpinion }: { runId: string; alertId: string; fromOpinion?: LlmLatest | null }) {
  const { t, text, apiMsg, lang } = useT();
  const { can, why } = useAccess();
  const allowed = can("model_opinion.ask");
  const [st, setSt] = useState<LlmState>({ kind: "idle" });
  const [info, setInfo] = useState<LlmLatest | null>(null);
  const [blocked, setBlocked] = useState<string | null>(null);
  const [now, setNow] = useState(Date.now());
  const timer = useRef<number | null>(null);
  const alive = useRef(true);
  const polling = useRef<string | null>(null);

  const poll = (jobId: string, startedAt: number) => {
    polling.current = jobId;
    modelService
      .llmJob(jobId)
      .then((j) => {
        if (!alive.current || polling.current !== jobId) return;
        if (j.status === "DONE") {
          polling.current = null;
          setSt(j.llm ? { kind: "done", llm: j.llm } : { kind: "error", message: text("genericError") });
          return;
        }
        if (j.status === "FAILED") {
          polling.current = null;
          setSt({ kind: "error", message: j.detail ? apiMsg(j.detail) : text("genericError") });
          return;
        }
        if ((Date.now() - startedAt) / 1000 > LLM_GIVE_UP_S) {
          polling.current = null;
          setSt({ kind: "error", message: t("The language model took too long to answer. Please try again later.") });
          return;
        }
        timer.current = window.setTimeout(() => poll(jobId, startedAt), LLM_POLL_MS);
      })
      .catch((e: unknown) => {
        if (!alive.current || polling.current !== jobId) return;
        polling.current = null;
        setSt({ kind: "error", message: e instanceof ApiError ? apiMsg(e.message) : text("genericError") });
      });
  };

  /** Resume a question that is still running (page reload, or a 409 for this same alert). */
  const resume = (jobId: string) => {
    if (polling.current === jobId) return;
    const startedAt = Date.now();
    setNow(startedAt);
    setSt({ kind: "running", startedAt });
    modelService
      .llmJob(jobId)
      .then((j) => {
        const c = j.created_at ? Date.parse(j.created_at) : NaN;
        const from = Number.isFinite(c) && c <= Date.now() ? c : startedAt;
        if (alive.current) setSt((s) => (s.kind === "running" ? { kind: "running", startedAt: from } : s));
        poll(jobId, from);
      })
      .catch(() => poll(jobId, startedAt));
  };

  useEffect(() => {
    alive.current = true;
    polling.current = null;
    setSt({ kind: "idle" });
    setBlocked(null);
    setInfo(null);
    const ctrl = new AbortController();
    modelService
      .llmLatest(runId, alertId, ctrl.signal)
      .then((d) => {
        if (!alive.current) return;
        setInfo(d);
        if (d.llm_running_job_id) resume(d.llm_running_job_id);
      })
      .catch(() => undefined); // not there (older server): the button still works, the POST answers
    return () => {
      alive.current = false;
      polling.current = null;
      ctrl.abort();
      if (timer.current) window.clearTimeout(timer.current);
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [runId, alertId]);

  /* the full opinion (after "Ask the models") carries the same four keys: keep the newest view */
  useEffect(() => {
    if (fromOpinion && ("llm_available" in fromOpinion || "llm_latest" in fromOpinion)) setInfo((i) => ({ ...i, ...fromOpinion }));
  }, [fromOpinion]);

  useEffect(() => {
    if (st.kind !== "running") return;
    const id = window.setInterval(() => setNow(Date.now()), 1000);
    return () => window.clearInterval(id);
  }, [st.kind]);

  const ask = async () => {
    if (!allowed || st.kind === "running") return;
    const startedAt = Date.now();
    setNow(startedAt);
    setSt({ kind: "running", startedAt });
    try {
      const { job_id } = await modelService.askLlm(runId, alertId, lang);
      poll(job_id, startedAt);
    } catch (e) {
      if (!alive.current) return;
      const msg = e instanceof ApiError ? apiMsg(e.message) : text("genericError");
      if (e instanceof ApiError && e.status === 403) {
        setBlocked(msg);
        setSt({ kind: "idle" });
        return;
      }
      if (e instanceof ApiError && e.status === 409) {
        /* busy: if it is busy with THIS alert, show that question instead of an error */
        try {
          const d = await modelService.llmLatest(runId, alertId);
          if (alive.current && d.llm_running_job_id) {
            resume(d.llm_running_job_id);
            return;
          }
        } catch {
          /* fall through to the message */
        }
      }
      if (alive.current) setSt({ kind: "error", message: msg });
    }
  };

  const available = info?.llm_available;
  const off = available === false || !!blocked;
  const offReason = blocked ?? (info?.llm_unavailable_reason ? apiMsg(info.llm_unavailable_reason) : t("The language model is not used for this check."));
  const shown = st.kind === "done" ? st.llm : info?.llm_latest ?? null;
  const secs = st.kind === "running" ? Math.max(0, Math.round((now - st.startedAt) / 1000)) : 0;

  return (
    <div className="flex flex-col gap-2.5 border-t border-line pt-3" aria-labelledby={`llm-${alertId}-title`} role="group">
      <span id={`llm-${alertId}-title`} className="text-[13px] font-semibold">
        {t("Language model (Ministral 8B) – experimental")}
      </span>
      <span className="text-[13px] text-ink-muted">
        {t("The team's language model reads the alert and names the control it thinks fits, with a short explanation.")}
      </span>
      <div className="flex flex-wrap items-center gap-3">
        <button
          type="button"
          className="btn-secondary min-h-[44px] px-4 py-2 text-[15px] disabled:cursor-not-allowed disabled:opacity-60"
          onClick={() => void ask()}
          disabled={!allowed || off || st.kind === "running"}
          title={!allowed ? why("model_opinion.ask") : off ? offReason : undefined}
        >
          <LockMark perm="model_opinion.ask" />
          {st.kind === "running" ? t("Asking the language model…") : shown ? t("Ask the language model again (about 40 s)") : t("Ask the language model (about 40 s)")}
        </button>
        {!allowed && <span className="text-[13px] text-ink-muted">{why("model_opinion.ask")}</span>}
      </div>
      {off && allowed && <p className="m-0 rounded-xl bg-chip px-3.5 py-2.5 text-[13px]">{offReason}</p>}
      {st.kind === "running" && (
        <p role="status" className="m-0 flex items-center gap-2.5 text-[13px] text-ink-muted">
          <svg className="motion-safe:animate-spin shrink-0" width="16" height="16" viewBox="0 0 24 24" fill="none" aria-hidden="true">
            <circle cx="12" cy="12" r="9" stroke="#EBEBEB" strokeWidth="3" />
            <path d="M21 12a9 9 0 0 0-9-9" stroke="#111111" strokeWidth="3" strokeLinecap="round" />
          </svg>
          <span>
            {t("{s} s", { s: secs })} · {t("You can keep working; the answer will appear here.")}
          </span>
        </p>
      )}
      {st.kind === "error" && (
        <p role="alert" className="m-0 rounded-xl border border-[#F5C2C7] bg-accent-soft px-4 py-3 text-[15px]">
          {st.message}
        </p>
      )}
      {shown && <LlmAnswer llm={shown} />}
      <p className="m-0 text-xs font-semibold text-ink-body">{t("An opinion for information only. It changes nothing; you decide.")}</p>
    </div>
  );
}

/* ------------------------------------------------------------------ alert opinion */
export function AlertModelOpinion({ runId, alertId }: { runId: string; alertId: string }) {
  const { show, status, adminLine } = useGate();
  const { t } = useT();
  const { busy, data, error, ask } = useAsk((signal) => modelService.alertOpinion(runId, alertId, signal), `${runId}|${alertId}`);
  if (!show || !status) return <>{adminLine}</>;
  const p = data?.plausibility ?? null;
  return (
    <Frame
      status={status}
      ask={ask}
      busy={busy}
      error={error}
      idBase="alert-opinion"
      intro={t("Two models of the team's own model service look at this quarter: is the movement plausible, and which controls match the alert text?")}
    >
      {data && (
        <div className="flex flex-col gap-3.5" aria-live="polite">
          {p &&
            (p.ok ? (
              <LabelBlock part={p} classes={["Plausible", "Doubtful", "Implausible"]} title={t("Is this movement plausible?")} />
            ) : (
              <div className="flex flex-col gap-1">
                <span className="text-[13px] font-semibold">{t("Is this movement plausible?")}</span>
                <p className="m-0 text-[13px] text-ink-muted">{p.error ? <ApiText text={p.error} /> : t("The plausibility model gave no answer.")}</p>
              </div>
            ))}
          {p?.not_computed && <NotComputedList items={p.not_computed} />}
          <ControlsBlock opinion={data} />
          <WhatWasSent inputs={p?.inputs} textSent={data.controls?.text_sent} messages={data.messages} />
          <SmallPrint opinion={data} kinds={["plausibility", "controls"]} extra={[p?.model_version ? t("plausibility model {v}", { v: p.model_version }) : null]} />
        </div>
      )}
      <LlmRow runId={runId} alertId={alertId} fromOpinion={data} />
    </Frame>
  );
}

/* ------------------------------------------------------------------ data-quality opinion */
export function QualityModelOpinion({ runId }: { runId: string }) {
  const { show, status, adminLine } = useGate();
  const { t } = useT();
  const { busy, data, error, ask } = useAsk((signal) => modelService.qualityOpinion(runId, signal), runId);
  if (!show || !status) return <>{adminLine}</>;
  const v = data?.volume_stability ?? null;
  return (
    <Frame
      status={status}
      ask={ask}
      busy={busy}
      error={error}
      idBase="quality-opinion"
      intro={t("A model of the team's own model service looks at the amount of data received: is it stable, drifting or broken?")}
    >
      {data && v && (
        <div className="flex flex-col gap-3.5" aria-live="polite">
          {v.ok ? (
            <LabelBlock part={v} classes={["Stable", "Drifting", "Broken"]} title={t("Is the amount of data stable?")} />
          ) : (
            <p className="m-0 text-[13px] text-ink-muted">{v.error ? <ApiText text={v.error} /> : t("The volume model gave no answer.")}</p>
          )}
          {v.not_computed && <NotComputedList items={v.not_computed} />}
          <WhatWasSent inputs={v.inputs} messages={data.messages} />
          <SmallPrint opinion={data} kinds={["volume"]} extra={[v.model_version ? t("volume model {v}", { v: v.model_version }) : null]} />
        </div>
      )}
    </Frame>
  );
}

/* ------------------------------------------------------------------ settings card */
export function ModelServiceCard() {
  const status = useModelStatus();
  const { t, apiMsg, fmt, text } = useT();
  const { can, why } = useAccess();
  const allowed = can("model_opinion.ask");
  const [check, setCheck] = useState<{ busy: boolean; data: ModelServiceStatus | null; error: string | null }>({ busy: false, data: null, error: null });
  const run = () => {
    setCheck({ busy: true, data: null, error: null });
    modelService
      .status(true)
      .then((d) => setCheck({ busy: false, data: d, error: null }))
      .catch((e: unknown) => setCheck({ busy: false, data: null, error: e instanceof ApiError ? e.message : text("genericError") }));
  };
  const c = check.data?.check ?? null;
  const versions = flattenVersions(c?.model_versions ?? null);
  return (
    <section className="panel flex flex-col gap-4 p-6" aria-labelledby="model-service-title">
      <div className="flex flex-wrap items-baseline justify-between gap-3">
        <h2 id="model-service-title" className="m-0 text-[22px] font-extrabold">
          {t("Model service")}
        </h2>
        {status === undefined ? null : status?.available ? (
          <span className="rounded-full bg-done-bg px-3 py-1.5 text-[13px] font-semibold text-done">{t("Set up")}</span>
        ) : (
          <span className="rounded-full bg-chip px-3 py-1.5 text-[13px] font-semibold text-ink">{t("Not set up")}</span>
        )}
      </div>
      <p className="m-0 max-w-[760px] text-[15px] leading-relaxed text-ink-body">
        {t("The team's own model service gives an experimental opinion on alerts and on the amount of data, for information only. It never changes scores, importance, the review or the proof folder rules.")}
      </p>
      {status === undefined && <p className="m-0 text-[13px] text-ink-muted">{t("Loading…")}</p>}
      {status === null && <p className="m-0 text-[15px] text-ink-muted">{t("The model service status could not be read.")}</p>}
      {status && !status.available && status.reason_if_not && <p className="m-0 rounded-xl bg-chip px-4 py-3 text-[15px]">{apiMsg(status.reason_if_not)}</p>}
      {status && (
        <dl className="m-0 grid grid-cols-1 gap-x-6 gap-y-1 text-sm sm:grid-cols-[max-content_1fr]">
          <dt className="text-ink-muted">{t("Address")}</dt>
          <dd className="m-0 break-all">{status.service_host ?? "—"}</dd>
          <dt className="text-ink-muted">{t("Controls model")}</dt>
          <dd className="m-0">{status.engine ?? "—"}{status.top_k ? t(" · top {n}", { n: status.top_k }) : ""}</dd>
          <dt className="text-ink-muted">{t("Settings version")}</dt>
          <dd className="m-0">{status.settings_version ?? "—"}</dd>
          {status.llm && (
            <>
              <dt className="text-ink-muted">{t("Language model")}</dt>
              <dd className="m-0 break-words">
                <span className="mono">{status.llm.model ?? "—"}</span>
                {" · "}
                {status.llm.available ? (
                  <span className="font-semibold text-done">{t("available")}</span>
                ) : (
                  <span className="font-semibold">{t("not available")}</span>
                )}
                {status.llm.busy ? ` · ${t("answering a question now")}` : ""}
                {!status.llm.available && status.llm.reason_if_not ? (
                  <span className="block text-ink-muted">{apiMsg(status.llm.reason_if_not)}</span>
                ) : null}
              </dd>
            </>
          )}
        </dl>
      )}
      <div className="flex flex-wrap items-center gap-3">
        <button
          type="button"
          className="btn-secondary min-h-[44px] px-4 py-2 text-[15px] disabled:cursor-not-allowed disabled:opacity-60"
          onClick={run}
          disabled={check.busy || !allowed}
          title={allowed ? undefined : why("model_opinion.ask")}
        >
          <LockMark perm="model_opinion.ask" />
          {check.busy ? t("Checking the connection…") : t("Check connection")}
        </button>
        <span className="text-[13px] text-ink-muted">{allowed ? t("Calls the service now; nothing is saved in a check.") : why("model_opinion.ask")}</span>
      </div>
      {check.error && (
        <p role="alert" className="m-0 rounded-xl border border-[#F5C2C7] bg-accent-soft px-4 py-3 text-[15px]">
          {check.error}
        </p>
      )}
      {check.data && !c && (
        <p role="status" className="m-0 rounded-xl bg-chip px-4 py-3 text-[15px]">
          {check.data.reason_if_not ? apiMsg(check.data.reason_if_not) : t("The model service is not set up, so nothing was called.")}
        </p>
      )}
      {c && (
        <div role="status" className={`flex flex-col gap-1.5 rounded-xl px-4 py-3 ${c.reachable ? "bg-done-bg" : "bg-accent-soft"}`}>
          <span className={`text-[15px] font-semibold ${c.reachable ? "text-done" : "text-accent"}`}>
            {c.reachable ? t("Reachable") : t("Not reachable")}
            {typeof c.latency_ms === "number" ? t(" · answered in {ms} ms", { ms: fmt.number(Math.round(c.latency_ms)) }) : ""}
          </span>
          {c.error && <span className="text-sm text-ink">{apiMsg(c.error)}</span>}
          {c.llm && (
            <span className="text-sm text-ink">
              <span className="font-semibold">{t("Language model")}</span>{" "}
              <span className="mono">{c.llm.model ?? "—"}</span>
              {" · "}
              {c.llm.reachable ? t("server reachable") : t("server not reachable")}
              {" · "}
              {c.llm.model_present === true
                ? t("model present: yes")
                : c.llm.model_present === false
                  ? t("model present: no")
                  : t("model present: not checked")}
              {c.llm.error ? <span className="block text-ink-muted">{apiMsg(c.llm.error)}</span> : null}
            </span>
          )}
          {versions.length > 0 && (
            <details className="text-sm">
              <summary className="min-h-[44px] cursor-pointer py-2.5 font-semibold">{t("Model versions ({n})", { n: versions.length })}</summary>
              <ul className="m-0 list-none p-0 pb-2 font-mono text-xs text-ink-body">
                {versions.map((v) => (
                  <li key={v} className="break-all">
                    {v}
                  </li>
                ))}
              </ul>
            </details>
          )}
        </div>
      )}
    </section>
  );
}
