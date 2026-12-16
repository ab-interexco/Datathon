import { useIdentity } from "../lib/identity";
import { LockMark, NeedsRole, useEditGate, useSession } from "../lib/session";
import { useEffect, useRef, useState, type DragEvent } from "react";
import { ApiError, importTemplateUrl, listImports, uploadImport, type DatasetInfo, type ImportInfo, type ImportSource } from "../lib/api";
import { useT, type I18n } from "../lib/i18n";

/** Name shown for an imported file (the name the user uploaded, else the saved name). */
export function importName(i: ImportInfo | null | undefined): string {
  if (!i) return "";
  const names = Array.isArray(i.original_names) ? i.original_names.filter(Boolean) : [];
  if (names.length > 1) return names.join(" + ");
  return String(i.original_name || i.file_name || i.import_id);
}

/** "BIS download" / "AEGIS file" in plain words (older servers send no source: nothing shown). */
function sourceText(source: unknown, t: I18n["t"]): string | null {
  if (source === "BIS download") return t("BIS download, converted by AEGIS");
  if (source === "AEGIS file") return t("AEGIS file, saved as uploaded");
  return typeof source === "string" && source ? source : null;
}

/** One line per file read: "WS_TC_csv_flat.zip → WS_TC · 792 rows kept of 189,532". */
function sourceLine(c: ImportSource, t: I18n["t"], tn: I18n["tn"], fmt: I18n["fmt"]): string {
  const what = c.dataset || (c.format === "aegis" ? t("AEGIS format") : null);
  const rows =
    typeof c.rows_kept === "number" && typeof c.rows_read === "number" && c.format !== "aegis"
      ? t("{kept} rows kept of {read}", { kept: fmt.number(c.rows_kept), read: fmt.number(c.rows_read) })
      : typeof c.rows_kept === "number"
        ? tn(c.rows_kept, "{n} row", "{n} rows")
        : null;
  return [`${c.name ?? "—"}${what ? ` → ${what}` : ""}`, rows].filter(Boolean).join(" · ");
}

/** Where the data came from (V2 keys; nothing when the server does not send them). */
function ImportOrigin({ info, small = false }: { info: ImportInfo; small?: boolean }) {
  const { t, tn, fmt, apiMsg } = useT();
  const src = sourceText(info.source, t);
  const lines = Array.isArray(info.converted_from) ? info.converted_from : [];
  const notes = Array.isArray(info.notes) ? info.notes.filter((n) => typeof n === "string" && n) : [];
  if (!src && lines.length === 0 && notes.length === 0) return null;
  const size = small ? "text-xs" : "text-sm";
  return (
    <span className={`flex flex-col gap-0.5 ${size} text-ink-body`}>
      {src && <span className="font-semibold">{src}</span>}
      {lines.length > 0 && (
        <span className="flex flex-col">
          {lines.map((c, i) => (
            <span key={`${c.name}-${c.member}-${i}`} className="break-words">
              {sourceLine(c, t, tn, fmt)}
            </span>
          ))}
        </span>
      )}
      {!small &&
        notes.map((n) => (
          <span key={n} className="break-words text-ink-muted">
            {apiMsg(n)}
          </span>
        ))}
    </span>
  );
}

function countOf(v: unknown): number | null {
  return Array.isArray(v) ? v.length : typeof v === "number" ? v : null;
}

function UploadIcon({ size = 22 }: { size?: number }) {
  return (
    <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <path d="M12 16V4" />
      <path d="M7 9l5-5 5 5" />
      <path d="M4 16v3a1 1 0 0 0 1 1h14a1 1 0 0 0 1-1v-3" />
    </svg>
  );
}
export { UploadIcon };

/** Summary of one imported file (shown after the upload or when an earlier file is picked again). */
export function ImportSummary({ info }: { info: ImportInfo }) {
  const nCountries = countOf(info.countries);
  const nSeries = countOf(info.series);
  const { t, tn, fmt } = useT();
  return (
    <div className="flex flex-col gap-1.5 rounded-xl border-2 border-ink bg-card p-4" aria-label={t("The file to check")}>
      <span className="text-base font-bold">{importName(info)}</span>
      <span className="text-sm text-ink-body">
        {[
          typeof info.rows === "number" ? tn(info.rows, "{n} row", "{n} rows") : null,
          nCountries != null ? tn(nCountries, "{n} country", "{n} countries") : null,
          nSeries != null ? t("{n} series", { n: nSeries }) : null,
          info.first_period && info.last_period ? t("quarters {from} to {to}", { from: info.first_period, to: info.last_period }) : null,
        ]
          .filter(Boolean)
          .join(" · ")}
      </span>
      <ImportOrigin info={info} />
      <span className="auditor break-all">
        {info.uploaded_at ? `${t("Uploaded {when}", { when: fmt.when(info.uploaded_at) })}${info.uploaded_by ? t(" by {name}", { name: info.uploaded_by }) : ""} · ` : ""}
        {t("saved as")} <span className="mono">{String(info.file_name ?? info.import_id)}</span>
        {info.sha256 ? (
          <>
            {t(" · fingerprint (SHA-256)")} <span className="mono">{String(info.sha256)}</span>
          </>
        ) : null}
      </span>
    </div>
  );
}

interface Props {
  /** Name typed in "Your name or ID" (sent as uploaded_by). */
  name: string;
  /** Called when the name is missing: the form shows its message on the name field. */
  onNeedName: () => void;
  selected: ImportInfo | null;
  onSelect: (i: ImportInfo | null) => void;
  disabled?: boolean;
  /** Facts of the original data (GET /api/datasets), for the format explanation. */
  reference?: DatasetInfo;
  error?: string | null;
}

/** "Your own file" (D-060): format explanation, drop zone + "Choose file(s)" (AEGIS file or BIS downloads), earlier imports. */
export function ImportPanel({ name, onNeedName, selected, onSelect, disabled, reference, error }: Props) {
  const { t, tn, tr, text, fmt, label } = useT();
  const [files, setFiles] = useState<File[]>([]);
  const [over, setOver] = useState(false);
  const [busy, setBusy] = useState(false);
  const [upError, setUpError] = useState<{ message: string; details: string[] } | null>(null);
  const [earlier, setEarlier] = useState<ImportInfo[] | null>(null);
  const [tick, setTick] = useState(0);
  const inputRef = useRef<HTMLInputElement>(null);
  const { guard, locked, why } = useEditGate("imports.upload");
  const { session } = useSession();
  const { email } = useIdentity();

  useEffect(() => {
    const ctrl = new AbortController();
    listImports(ctrl.signal)
      .then(setEarlier)
      .catch(() => setEarlier([]));
    return () => ctrl.abort();
  }, [tick]);

  async function upload(f: File[]) {
    setUpError(null);
    if (f.length === 0) return;
    if (!name.trim()) {
      onNeedName();
      return;
    }
    setBusy(true);
    try {
      const info = await uploadImport(f, name.trim());
      onSelect(info);
      setFiles([]);
      if (inputRef.current) inputRef.current.value = "";
      setTick((t) => t + 1);
    } catch (e) {
      if (e instanceof ApiError) {
        const details = Object.values(e.fields).filter((m) => m && m !== e.message);
        if (e.fields.uploaded_by) onNeedName();
        setUpError({ message: e.message, details });
      } else setUpError({ message: text("genericError"), details: [] });
    } finally {
      setBusy(false);
    }
  }

  function onDrop(e: DragEvent<HTMLDivElement>) {
    e.preventDefault();
    setOver(false);
    if (disabled || busy) return;
    if (guard()) return;
    const f = Array.from(e.dataTransfer.files ?? []);
    setFiles(f);
    void upload(f);
  }

  const countries = Array.isArray(reference?.countries) ? (reference!.countries as string[]).map((c) => label("country", c)) : [];
  const series = Array.isArray(reference?.series)
    ? (reference!.series as Array<{ key?: string } | string>).map((s) => label("series", typeof s === "string" ? s : String(s.key ?? "")))
    : [];
  const exampleUrl = (reference?.download_url ?? reference?.download_path) as string | undefined;

  return (
    <section className="flex flex-col gap-4 rounded-choice border border-line bg-page p-5" aria-labelledby="import-title">
      <div className="flex flex-col gap-2">
        <h3 id="import-title" className="m-0 text-[19px] font-extrabold">
          {t("Import new data")}
        </h3>
        <p className="m-0 max-w-[760px] text-[15px] leading-relaxed text-ink-body">
          {tr("Upload a {csv} in the same format as the original data: the 7 columns {columns}, and one row per country, series and quarter (for example 2024-Q1).", {
            csv: <b>{t("CSV file")}</b>,
            columns: (
              <>
                {["series_id", "country", "series", "source_dataset", "unit", "period", "value"].map((c, i) => (
                  <span key={c}>
                    {i > 0 && ", "}
                    <span className="mono">{c}</span>
                  </span>
                ))}
              </>
            ),
          })}
          {countries.length > 0 && t(" Use the same countries ({list})", { list: countries.join(", ") })}
          {series.length > 0 && t(" and the same series ({list})", { list: series.join(", ") })}
          {countries.length > 0 || series.length > 0 ? "." : ""}{" "}
          {t("You can also import the files downloaded from the BIS data portal as they are: AEGIS converts them with the active settings.")}{" "}
          {session.public_mode
            ? t("On this online demo the file is kept only until the server restarts.")
            : t("The file stays on this computer.")}
        </p>
        <div className="flex flex-wrap gap-3">
          <a href={importTemplateUrl} download className="btn-secondary min-h-[44px] px-4 py-2 text-sm">
            {t("Download a template")}
          </a>
          {exampleUrl && (
            <a href={exampleUrl} download className="btn-secondary min-h-[44px] px-4 py-2 text-sm">
              {t("Download the original data as an example")}
            </a>
          )}
        </div>
      </div>

      {selected ? (
        <div className="flex flex-col gap-2">
          <span className="text-sm font-semibold">{t("The file to check")}</span>
          <ImportSummary info={selected} />
          <button type="button" className="btn-secondary self-start min-h-[44px] px-4 py-2 text-sm" onClick={() => onSelect(null)} disabled={disabled}>
            {t("Use another file")}
          </button>
        </div>
      ) : (
        <div
          onDragOver={(e) => {
            e.preventDefault();
            if (!disabled) setOver(true);
          }}
          onDragLeave={() => setOver(false)}
          onDrop={onDrop}
          className={`flex flex-col items-center gap-3 rounded-choice border-2 border-dashed px-5 py-7 text-center ${
            over ? "border-ink bg-chip" : "border-field bg-card"
          }`}
        >
          <span className="text-ink-muted">
            <UploadIcon size={30} />
          </span>
          <span className="text-[15px]">{busy ? t("Uploading {name}…", { name: files.length ? files.map((f) => f.name).join(", ") : t("the file") }) : t("Drag your file(s) here, or")}</span>
          <input
            ref={inputRef}
            id="import-file"
            type="file"
            accept=".csv,.zip,text/csv,application/zip"
            multiple
            className="peer sr-only"
            disabled={disabled || busy || locked}
            onClick={(e) => {
              if (guard()) e.preventDefault();
            }}
            onChange={(e) => {
              const f = Array.from(e.target.files ?? []);
              setFiles(f);
              void upload(f);
            }}
            aria-describedby="import-help"
          />
          <label
            htmlFor="import-file"
            onClick={(e) => {
              if (guard()) e.preventDefault();
            }}
            title={why || undefined}
            aria-disabled={locked || undefined}
            className={`btn-primary peer-focus-visible:outline peer-focus-visible:outline-[3px] peer-focus-visible:outline-offset-2 peer-focus-visible:outline-accent ${
              disabled || busy || locked ? "cursor-not-allowed opacity-60" : ""
            }`}
          >
            <LockMark perm="imports.upload" />
            {t("Choose file(s)")}
          </label>
          <NeedsRole perm="imports.upload" />
          <span id="import-help" className="text-xs text-ink-muted">
            {t("Your AEGIS file (see the template), or the files downloaded from the BIS data portal: WS_TC and WS_CREDIT_GAP (.zip or .csv, you can choose both at once).")}{" "}
            {email ? t("Saved with the import as uploaded by {email}.", { email }) : t("Your name or ID (below) is saved with the import.")}
          </span>
        </div>
      )}

      {(upError || error) && (
        <div role="alert" className="flex flex-col gap-1 rounded-card border border-[#F5C2C7] bg-accent-soft px-5 py-4">
          <span className="text-[15px] font-semibold">{t("The file was not imported.")}</span>
          {upError && <span className="text-[15px]">{upError.message}</span>}
          {upError?.details.map((d) => (
            <span key={d} className="text-[15px]">
              {d}
            </span>
          ))}
          {error && !upError && <span className="text-[15px]">{error}</span>}
        </div>
      )}

      {earlier && earlier.length > 0 && (
        <details className="rounded-xl border border-line bg-card px-4 py-2">
          <summary className="min-h-[44px] cursor-pointer py-2.5 text-[15px] font-semibold">
            {t("Files already imported ({n})", { n: earlier.length })}
          </summary>
          <ul className="m-0 flex list-none flex-col gap-1 p-0 pb-2">
            {earlier.map((i) => (
              <li key={i.import_id} className="flex flex-wrap items-center gap-x-3 gap-y-1 border-t border-chip py-2 text-sm">
                <span className="min-w-0 flex-1">
                  <span className="font-semibold">{importName(i)}</span>
                  <span className="block text-xs text-ink-muted">
                    {[
                      i.uploaded_at ? fmt.when(i.uploaded_at) : null,
                      i.uploaded_by ? t("by {name}", { name: i.uploaded_by }) : null,
                      typeof i.rows === "number" ? tn(i.rows, "{n} row", "{n} rows") : null,
                    ]
                      .filter(Boolean)
                      .join(" · ")}
                  </span>
                  <ImportOrigin info={i} small />
                </span>
                <button
                  type="button"
                  className="btn-secondary min-h-[44px] px-3 py-2 text-sm"
                  onClick={() => onSelect(i)}
                  disabled={disabled}
                  aria-label={t("Check {name} again", { name: importName(i) })}
                >
                  {t("Use this file")}
                </button>
              </li>
            ))}
          </ul>
        </details>
      )}
    </section>
  );
}
