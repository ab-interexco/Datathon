import type { ReactNode } from "react";
import { useT } from "../lib/i18n";

interface Props {
  /** Step number for the 4 main moves only. */
  step?: number;
  title: string;
  /** One plain sentence saying what the page is for. */
  purpose: ReactNode;
  /** Optional short grey line under the purpose sentence. */
  note?: ReactNode;
  /** Optional right-hand content (buttons, progress). */
  aside?: ReactNode;
}

export function PageHeader({ step, title, purpose, note, aside }: Props) {
  const { t } = useT();
  return (
    <div className="flex flex-wrap items-end justify-between gap-4">
      <div className="flex max-w-[760px] flex-col gap-2">
        {step !== undefined && (
          <span className="text-[13px] font-bold tracking-[0.08em] text-accent">{t("STEP {n} OF 4", { n: step })}</span>
        )}
        <h1 className="m-0 font-title text-title font-extrabold text-ink">{title}</h1>
        <p className="m-0 text-[17px] leading-normal text-ink-muted">{purpose}</p>
        {note && <p className="m-0 text-sm text-ink-muted">{note}</p>}
      </div>
      {aside}
    </div>
  );
}
