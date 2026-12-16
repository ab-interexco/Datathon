/**
 * Settings → "Storage" (V2, D-083), admin only: is the app's data saved to the database (Neon) or kept
 * on this computer only? Reads GET /api/persistence/status (permission storage.status). Hidden when the
 * server answers 403 / 404 (no permission, or an older server).
 */
import { useEffect, useState } from "react";
import { api, ApiError } from "../lib/api";
import { useT } from "../lib/i18n";
import { useIdentity } from "../lib/identity";

interface PersistenceStatus {
  enabled: boolean;
  restored?: boolean | null;
  last_sync_at?: string | null;
  files?: number | null;
  bytes?: number | null;
  restored_at_start?: number | boolean | null;
  uploaded_since_start?: number | null;
  last_error?: string | null;
}

export function StorageCard() {
  const { t, fmt, apiMsg, text } = useT();
  const [data, setData] = useState<PersistenceStatus | null>(null);
  const [state, setState] = useState<"loading" | "hidden" | "ok" | "error">("loading");
  const [error, setError] = useState<string | null>(null);
  // Asked only when the account may see it: no 403 (and no console error) for the other roles.
  const { permissions, supported } = useIdentity();
  const allowed = supported && (permissions.includes("*") || permissions.includes("storage.status"));

  useEffect(() => {
    if (!allowed) {
      setState("hidden");
      return;
    }
    const ctrl = new AbortController();
    api
      .get<PersistenceStatus>("/api/persistence/status", ctrl.signal)
      .then((d) => {
        setData(d);
        setState("ok");
      })
      .catch((e: unknown) => {
        if ((e as Error)?.name === "AbortError") return;
        if (e instanceof ApiError && (e.status === 403 || e.status === 404)) setState("hidden");
        else {
          setError(e instanceof ApiError ? e.message : text("genericError"));
          setState("error");
        }
      });
    return () => ctrl.abort();
  }, [text, allowed]);

  if (state === "hidden" || state === "loading") return null;

  const size = (b: number | null | undefined) => {
    if (typeof b !== "number") return "—";
    if (b < 1024) return t("{n} bytes", { n: fmt.number(b) });
    if (b < 1024 * 1024) return t("{n} KB", { n: fmt.number(b / 1024, 1) });
    return t("{n} MB", { n: fmt.number(b / (1024 * 1024), 1) });
  };

  return (
    <section className="panel flex flex-col gap-4 p-6" aria-labelledby="storage-title">
      <div className="flex flex-wrap items-baseline justify-between gap-3">
        <h2 id="storage-title" className="m-0 text-[22px] font-extrabold">
          {t("Storage")}
        </h2>
        {data && (
          <span className={`rounded-full px-3 py-1.5 text-[13px] font-semibold ${data.enabled ? "bg-done-bg text-done" : "bg-chip text-ink"}`}>
            {data.enabled ? t("Saved to the database (Neon)") : t("Kept on this computer only")}
          </span>
        )}
      </div>
      <p className="m-0 max-w-[760px] text-[15px] leading-relaxed text-ink-body">
        {t("Where AEGIS keeps its checks, decisions and accounts, so they survive a restart of the server.")}
      </p>
      {state === "error" && error && <p role="alert" className="m-0 text-[15px] text-accent">{error}</p>}
      {data && (
        <>
          <dl className="m-0 grid grid-cols-1 gap-x-6 gap-y-1 text-sm sm:grid-cols-[max-content_1fr]">
            <dt className="text-ink-muted">{t("Last saved")}</dt>
            <dd className="m-0">{data.last_sync_at ? fmt.when(data.last_sync_at) : t("Not yet")}</dd>
            <dt className="text-ink-muted">{t("Files saved")}</dt>
            <dd className="m-0">
              {typeof data.files === "number" ? fmt.number(data.files) : "—"} · {size(data.bytes)}
            </dd>
            {typeof data.uploaded_since_start === "number" && (
              <>
                <dt className="text-ink-muted">{t("Saved since the server started")}</dt>
                <dd className="m-0">{fmt.number(data.uploaded_since_start)}</dd>
              </>
            )}
            {data.restored_at_start !== undefined && data.restored_at_start !== null && (
              <>
                <dt className="text-ink-muted">{t("Brought back at start")}</dt>
                <dd className="m-0">
                  {typeof data.restored_at_start === "number" ? fmt.number(data.restored_at_start) : data.restored_at_start ? t("Yes") : t("No")}
                </dd>
              </>
            )}
          </dl>
          {data.last_error && (
            <p role="alert" className="m-0 rounded-xl border border-[#F5C2C7] bg-accent-soft px-4 py-3 text-[15px] text-accent">
              {t("Last problem:")} {apiMsg(data.last_error)}
            </p>
          )}
        </>
      )}
      <span className="auditor">{t("Official: folder persistence (D-083)")}</span>
    </section>
  );
}
