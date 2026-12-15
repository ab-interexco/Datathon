import { useRuns } from "../lib/state";
import { useT } from "../lib/i18n";

/** "Which check?" selector: changes the selected check for the whole app. */
export function RunSwitcher() {
  const { runs, selected, selectRun } = useRuns();
  const { t, label, runDataLabel, fmt } = useT();
  if (!runs.length) return null;
  return (
    <div className="flex flex-col gap-1">
      <label htmlFor="run-switcher" className="text-xs font-semibold text-info">
        {t("Check you are looking at")}
      </label>
      <select
        id="run-switcher"
        value={selected?.run_id ?? ""}
        onChange={(e) => selectRun(e.target.value)}
        className="min-h-[44px] max-w-full rounded-[10px] border border-field bg-card px-3 py-2 text-sm text-ink"
      >
        {runs.map((r) => (
          <option key={r.run_id} value={r.run_id}>
            {runDataLabel(r)} · {fmt.when(r.started_at)}
            {r.run_by ? t(" · by {name}", { name: r.run_by }) : ""}
            {r.replay_of ? t(" · run again") : ""}
            {r.status && r.status !== "COMPLETED" ? ` · ${label("runStatus", r.status)}` : ""}
          </option>
        ))}
      </select>
    </div>
  );
}
