import type { ReactNode } from "react";
import { useT } from "../lib/i18n";

/**
 * Small grey tag "Texte d'origine (anglais)" shown in French only, next to texts that come from the
 * AEGIS engine: alert summaries, reason texts, AEGIS messages kept in the proof folder. They are the
 * official, fingerprinted record, so they are never translated. In English nothing is shown.
 */
export function OriginalTextTag({ className = "" }: { className?: string }) {
  const { lang, t } = useT();
  if (lang !== "fr") return null;
  return (
    <span
      lang="fr"
      className={`inline-block whitespace-nowrap rounded-full bg-chip px-2 py-0.5 align-middle text-[11px] font-semibold text-ink-muted ${className}`}
      title={t(
        "This text comes from the AEGIS engine and is part of the official, fingerprinted record, so it is not translated.",
      )}
    >
      {t("Original text (English)")}
    </span>
  );
}

/**
 * Wraps an engine text: marks it as English (lang="en", so screen readers read it correctly) and
 * adds the tag in French mode.
 */
export function OriginalText({ children, className = "", block = false }: { children: ReactNode; className?: string; block?: boolean }) {
  const { lang } = useT();
  const Tag = block ? "p" : "span";
  return (
    <Tag lang="en" className={className}>
      {children}
      {lang === "fr" && (
        <>
          {" "}
          <OriginalTextTag />
        </>
      )}
    </Tag>
  );
}

/**
 * An alert explanation. English mode: the official text (unchanged). French mode: the French text
 * sent by the API (`summary_fr`, display only) with a small disclosure that shows the official English
 * text exactly as saved in the proof folder. When the API sends no French text, the English text is
 * shown with the "original text" tag, as before.
 */
export function AlertSummary({ summary, summaryFr, className = "" }: { summary: string; summaryFr?: string | null; className?: string }) {
  const { lang, t } = useT();
  const fr = lang === "fr" && typeof summaryFr === "string" && summaryFr.trim() ? summaryFr : null;
  if (!fr) {
    return (
      <OriginalText block className={className}>
        {summary}
      </OriginalText>
    );
  }
  return (
    <div className="flex min-w-0 flex-col gap-1">
      <p lang="fr" className={className}>
        {fr}
      </p>
      <details className="text-[13px] text-ink-muted">
        <summary className="min-h-[44px] cursor-pointer py-2.5 font-semibold">{t("See the official text (English), as saved in the proof folder")}</summary>
        <p className="m-0 pb-1">{t("The French text is a translation for reading only. The official text saved in the proof folder stays in English.")}</p>
        <p lang="en" className="m-0 rounded-lg bg-page p-2.5 text-[14px] leading-[1.55] text-ink">
          {summary}
        </p>
      </details>
    </div>
  );
}

/** Name of a control: the French name in French mode when the API sends one, else the English name. */
export function controlNameFor(c: { name?: string | null; name_fr?: string | null }, lang: "en" | "fr"): { text: string; lang: "en" | "fr" } {
  const fr = typeof c.name_fr === "string" && c.name_fr.trim() ? c.name_fr : null;
  if (lang === "fr" && fr) return { text: fr, lang: "fr" };
  return { text: c.name ?? "", lang: "en" };
}
