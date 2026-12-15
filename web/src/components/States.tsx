import type { ReactNode } from "react";
import { useT } from "../lib/i18n";

/** Friendly "coming soon" card used by pages that arrive in a later batch. */
export function ComingSoon({ title: titleIn, children }: { title?: string; children?: ReactNode }) {
  const { t } = useT();
  const title = titleIn ?? t("Coming in the next batch");
  return (
    <section className="panel flex flex-col items-start gap-3" aria-label={title}>
      <span className="flex h-10 w-10 items-center justify-center rounded-xl bg-chip" aria-hidden="true">
        <svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="#111111" strokeWidth="2">
          <circle cx="12" cy="12" r="9" />
          <path d="M12 7v5l3 2" />
        </svg>
      </span>
      <h2 className="m-0 text-2xl font-extrabold">{title}</h2>
      {children && <div className="text-[15px] leading-relaxed text-ink-muted">{children}</div>}
    </section>
  );
}

export function Loading({ text: textIn }: { text?: string }) {
  const { t } = useT();
  const text = textIn ?? t("Loading…");
  return (
    <div role="status" aria-live="polite" className="flex items-center gap-3 text-[15px] text-ink-muted">
      <svg className="animate-spin" width="20" height="20" viewBox="0 0 24 24" fill="none" aria-hidden="true">
        <circle cx="12" cy="12" r="9" stroke="#EBEBEB" strokeWidth="3" />
        <path d="M21 12a9 9 0 0 0-9-9" stroke="#111111" strokeWidth="3" strokeLinecap="round" />
      </svg>
      {text}
    </div>
  );
}

export function ErrorBox({ message, onRetry }: { message: string; onRetry?: () => void }) {
  const { t } = useT();
  return (
    <div role="alert" className="flex flex-wrap items-center gap-4 rounded-card border border-[#F5C2C7] bg-accent-soft px-5 py-4">
      <span className="text-[15px] text-ink">{message}</span>
      {onRetry && (
        <button type="button" onClick={onRetry} className="btn-secondary ml-auto min-h-[44px] py-2">
          {t("Try again")}
        </button>
      )}
    </div>
  );
}
