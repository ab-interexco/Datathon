import { UploadIcon } from "../components/ImportPanel";
import { Link } from "react-router-dom";
import { useCallback, useState } from "react";
import { PageHeader } from "../components/PageHeader";
import { ErrorBox, Loading } from "../components/States";
import { StartCheck } from "../components/StartCheck";
import { LastCheck } from "../components/LastCheck";
import { useRuns } from "../lib/state";
import { useT } from "../lib/i18n";

const MOVE_CARDS = [
  {
    title: "1 · AEGIS finds" as const,
    text: "Opens the file, checks nothing is missing, and spots numbers that look unusual." as const,
    bg: "bg-chip",
    icon: (
      <svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="#111111" strokeWidth="2" aria-hidden="true">
        <circle cx="11" cy="11" r="7" />
        <path d="M20 20l-4-4" />
      </svg>
    ),
  },
  {
    title: "2 · You decide" as const,
    text: "Read why each one was flagged, then choose: real problem, normal, false alarm or later." as const,
    bg: "bg-soon-bg",
    icon: (
      <svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="#B54708" strokeWidth="2" aria-hidden="true">
        <path d="M12 3v3M5 12H2M22 12h-3M7 7 5 5M17 7l2-2" />
        <circle cx="12" cy="14" r="5" />
      </svg>
    ),
  },
  {
    title: "3 · AEGIS proves" as const,
    text: "Saves every step in a proof folder with fingerprints, so the check can be run again." as const,
    bg: "bg-done-bg",
    icon: (
      <svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="#067647" strokeWidth="2" aria-hidden="true">
        <path d="M4 7h6l2 2h8v10H4z" />
        <path d="M9 14l2 2 4-4" />
      </svg>
    ),
  },
];

export default function Home() {
  const { selected, loading, error, reload, selectRun } = useRuns();
  const [freshRun, setFreshRun] = useState<string | null>(null);
  const [running, setRunning] = useState(false);
  const { t } = useT();

  const onRunId = useCallback(
    (runId: string) => {
      selectRun(runId); // the new check becomes the selected check app-wide
    },
    [selectRun],
  );
  const onFinished = useCallback(
    (runId: string | null) => {
      if (runId) {
        selectRun(runId);
        setFreshRun(runId);
      }
      reload();
    },
    [selectRun, reload],
  );

  // While the new check runs, its live progress replaces the "last check" card.
  // Just after a new check: wait for the refreshed list instead of flashing the previous check.
  const waitingForFresh = !!freshRun && loading && selected?.run_id !== freshRun;
  const showLast = !running && !waitingForFresh && !!selected;

  return (
    <>
      <PageHeader
        step={1}
        title={t("Check a dataset in 3 simple moves")}
        purpose={t("AEGIS finds unusual numbers in bank data, explains each one in plain words, lets you decide what it means, and keeps a proof folder anyone can check later.")}
        aside={
          <Link to="/?import=1" className="btn-secondary">
            <UploadIcon size={18} />
            {t("Import new data")}
          </Link>
        }
      />

      <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
        {MOVE_CARDS.map((c) => (
          <div key={c.title} className="card flex flex-col gap-2.5 p-5">
            <span className={`flex h-10 w-10 items-center justify-center rounded-xl ${c.bg}`}>{c.icon}</span>
            <span className="font-title text-[19px] font-extrabold">{t(c.title)}</span>
            <span className="text-sm leading-normal text-ink-muted">{t(c.text)}</span>
          </div>
        ))}
      </div>

      <StartCheck onRunId={onRunId} onFinished={onFinished} onRunningChange={setRunning} />

      {!running && loading && (!selected || waitingForFresh) && (
        <div className="panel">
          <Loading text={t("Looking for your last check…")} />
        </div>
      )}
      {!running && !loading && error && <ErrorBox message={error} onRetry={reload} />}
      {!running && !loading && !error && !selected && (
        <section className="panel flex flex-col gap-2">
          <h2 className="m-0 text-2xl font-extrabold">{t("No check yet")}</h2>
          <p className="m-0 text-[15px] text-ink-muted">{t("Start one above: it takes less than a minute.")}</p>
        </section>
      )}
      {showLast && selected && <LastCheck key={selected.run_id} run={selected} fresh={selected.run_id === freshRun} />}
    </>
  );
}
