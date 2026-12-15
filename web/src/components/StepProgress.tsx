import type { Stage } from "../lib/api";
import { useT } from "../lib/i18n";

export const STAGE_KEYS = ["load", "quality", "detect", "explain", "review", "evidence"] as const;

const STYLE: Record<string, { bar: string; text: string }> = {
  done: { bar: "bg-done", text: "text-ink-muted" },
  not_needed: { bar: "bg-done", text: "text-ink-muted" },
  waiting: { bar: "bg-progress-amber", text: "text-soon font-semibold" },
  failed: { bar: "bg-accent", text: "text-accent font-semibold" },
  running: { bar: "bg-ink", text: "text-ink font-semibold" },
  not_run: { bar: "bg-line", text: "text-ink-muted" },
};

function Icon({ status }: { status: string }) {
  if (status === "done" || status === "not_needed")
    return (
      <span className="flex h-5 w-5 items-center justify-center rounded-full bg-done text-[11px] font-bold text-white" aria-hidden="true">
        ✓
      </span>
    );
  if (status === "failed")
    return (
      <span className="flex h-5 w-5 items-center justify-center rounded-full bg-accent text-[11px] font-bold text-white" aria-hidden="true">
        ✗
      </span>
    );
  if (status === "running")
    return (
      <svg className="motion-safe:animate-spin" width="20" height="20" viewBox="0 0 24 24" fill="none" aria-hidden="true">
        <circle cx="12" cy="12" r="9" stroke="#EBEBEB" strokeWidth="3" />
        <path d="M21 12a9 9 0 0 0-9-9" stroke="#111111" strokeWidth="3" strokeLinecap="round" />
      </svg>
    );
  if (status === "waiting")
    return <span className="h-5 w-5 rounded-full border-2 border-progress-amber bg-soon-bg" aria-hidden="true" />;
  return <span className="h-5 w-5 rounded-full border-2 border-line" aria-hidden="true" />;
}

interface Props {
  stages: Stage[] | undefined;
  /** Alerts still waiting for a decision (shown under "You decide"). */
  open?: number | null;
  /** Show the ✓ / ✗ / spinner icons (live progress). */
  icons?: boolean;
  /** Nothing known yet: grey bars and "…". */
  pending?: boolean;
}

/** The 6 steps of a check, as returned by the API (no business computation here). */
export function StepProgress({ stages, open, icons = false, pending = false }: Props) {
  const { t, label, fmt } = useT();
  const rows = STAGE_KEYS.map((key) => stages?.find((s) => s.key === key) ?? { key, status: "not_run" as const });
  const current = rows.findIndex((r) => r.status === "running");
  return (
    <>
      <ol className="m-0 grid list-none grid-cols-2 gap-2 p-0 sm:grid-cols-3 lg:grid-cols-6" aria-label={t("The 6 steps of the check")}>
        {rows.map((st, i) => {
          const style = STYLE[st.status] ?? STYLE.not_run!;
          let word = label("stageStatus", st.status);
          if (st.status === "waiting" && typeof open === "number") word = t("{n} waiting", { n: fmt.number(open) });
          return (
            <li key={st.key} className="flex flex-col gap-2 text-[13px]" aria-current={i === current ? "step" : undefined}>
              <span className={`h-1.5 rounded-sm ${pending ? "bg-line" : style.bar}`} aria-hidden="true" />
              <span className="flex items-center gap-2">
                {icons && !pending && <Icon status={st.status} />}
                <b>{label("stage", st.key)}</b>
              </span>
              <span className={pending ? "text-ink-muted" : style.text}>{pending ? "…" : word}</span>
            </li>
          );
        })}
      </ol>
      {icons && current >= 0 && (
        <p className="sr-only" aria-live="polite">
          {t("Step {i} of 6: {stage} in progress.", { i: current + 1, stage: label("stage", rows[current]!.key) })}
        </p>
      )}
    </>
  );
}
