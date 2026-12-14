import { useRuns } from "../lib/state";
import { label } from "../lib/words";
import { formatWhen } from "../lib/format";

/** "Which check?" selector: changes the selected check for the whole app. */
export function RunSwitcher() {
  const { runs, selected, selectRun } = useRuns();
  if (!runs.length) return null;
  return (
    <div className="flex flex-col gap-1">
      <label htmlFor="run-switcher" className="text-xs font-semibold text-info">
        Check you are looking at
      </label>
      <select
        id="run-switcher"
        value={selected?.run_id ?? ""}
        onChange={(e) => selectRun(e.target.value)}
        className="min-h-[44px] max-w-full rounded-[10px] border border-field bg-card px-3 py-2 text-sm text-ink"
      >
        {runs.map((r) => (
          <option key={r.run_id} value={r.run_id}>
            {label("dataset", r.dataset ?? "")} · {formatWhen(r.started_at)}
            {r.run_by ? ` · by ${r.run_by}` : ""}
            {r.replay_of ? " · run again" : ""}
            {r.status && r.status !== "COMPLETED" ? ` · ${label("runStatus", r.status)}` : ""}
          </option>
        ))}
      </select>
    </div>
  );
}
