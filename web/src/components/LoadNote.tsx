import { useEffect, useState } from "react";
import { api, getRun, gov, runFileUrl, type Stage } from "../lib/api";
import { useT } from "../lib/i18n";
import { controlNameFor, OriginalText } from "./OriginalText";

/** The part of stage1_load.json (run folder, read through the API) this note needs. */
interface LoadFile {
  row_count?: number | null;
  expected_rows?: number | null;
  checks?: Array<{ control_id?: string; name?: string; name_fr?: string | null; result?: string; detail?: string }>;
}

interface Info {
  rows: number | null;
  expected: number | null;
  breakdown: { c: number; s: number; q: number } | null;
  warns: Array<{ id: string; name: string; name_fr: string | null; detail: string }>;
}

function count(v: unknown): number | null {
  if (Array.isArray(v)) return v.length;
  if (v && typeof v === "object") return Object.keys(v as object).length;
  return null;
}

/**
 * Amber note for a finished check of an imported file whose "Open the file" step gave warnings
 * (for example LD-04 row count). Every number and the AEGIS message come from the API: the run's
 * stage1_load.json (rows received / expected, warnings) and the settings (countries, series, quarters).
 */
export function LoadNote({ runId, dataset, stages }: { runId: string; dataset?: string | null; stages?: Stage[] | null }) {
  const [info, setInfo] = useState<Info | null>(null);
  const { t, tn, fmt, lang } = useT();
  const formatNumber = fmt.number;

  useEffect(() => {
    setInfo(null);
    if (dataset !== "imported") return;
    const ctrl = new AbortController();
    (async () => {
      const st = stages ?? (await getRun(runId, ctrl.signal)).stages ?? [];
      const load = st.find((s) => s.key === "load");
      if (!load || load.status !== "done" || !load.warnings) return;
      const lf = await api.get<LoadFile>(runFileUrl(runId, "stage1_load.json"), ctrl.signal);
      const warns = (lf.checks ?? [])
        .filter((c) => c.result === "WARN" || c.result === "FAIL")
        .map((c) => ({ id: String(c.control_id ?? ""), name: String(c.name ?? ""), name_fr: typeof c.name_fr === "string" ? c.name_fr : null, detail: String(c.detail ?? "") }));
      const rows = typeof lf.row_count === "number" ? lf.row_count : null;
      const expected = typeof lf.expected_rows === "number" ? lf.expected_rows : null;
      let breakdown: Info["breakdown"] = null;
      try {
        const s = await gov.settings(ctrl.signal);
        const c = (s.content ?? {}) as Record<string, unknown>;
        const nC = count(c.countries);
        const nS = count(c.series);
        const q = (c.periods as Record<string, unknown> | undefined)?.expected_quarters_per_series;
        // the breakdown is shown only when the settings explain exactly the number AEGIS expected
        if (nC && nS && typeof q === "number" && expected != null && nC * nS * q === expected)
          breakdown = { c: nC, s: nS, q };
      } catch {
        breakdown = null;
      }
      setInfo({ rows, expected, breakdown, warns });
    })().catch(() => setInfo(null)); // a note must never break the page
    return () => ctrl.abort();
  }, [runId, dataset, stages]);

  if (!info || (!info.warns.length && info.rows == null)) return null;
  const rowWarn = info.warns.some((w) => w.id === "LD-04");
  const fewer = info.rows != null && info.expected != null && info.rows < info.expected;
  return (
    <section
      className="flex flex-col gap-2 rounded-card border border-[#F5C9A3] border-l-4 border-l-soon bg-soon-bg px-5 py-4"
      aria-labelledby={`loadnote-${runId}`}
    >
      <h3 id={`loadnote-${runId}`} className="m-0 text-[17px] font-extrabold text-ink">
        {rowWarn && info.rows != null && info.expected != null
          ? tn(info.rows, "Your file has {n} row; AEGIS expected {expected}{breakdown}.", "Your file has {n} rows; AEGIS expected {expected}{breakdown}.", {
              expected: formatNumber(info.expected),
              breakdown: info.breakdown
                ? ` (${t("{a} × {s} series × {q} quarters", {
                    a: tn(info.breakdown.c, "{n} country", "{n} countries"),
                    s: info.breakdown.s,
                    q: info.breakdown.q,
                  })})`
                : "",
            })
          : t("AEGIS noticed something about your file when opening it.")}
      </h3>
      <p className="m-0 text-[15px] text-ink">
        {rowWarn && fewer
          ? t("Missing quarters are listed as possible issues, so this check can show many alerts. Check that the file is complete.")
          : t("The check went on as usual; the alerts are possible issues to look at.")}
      </p>
      {info.warns.map((w) => (
        <span key={w.id + w.detail} className="text-[13px] text-ink-muted">
          {t("AEGIS message ({id}{name}):", { id: w.id, name: controlNameFor(w, lang).text ? ` ${controlNameFor(w, lang).text}` : "" })} <OriginalText>{w.detail}</OriginalText>
        </span>
      ))}
    </section>
  );
}
