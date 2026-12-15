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
