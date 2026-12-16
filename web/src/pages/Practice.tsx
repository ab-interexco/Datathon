import { RecordedAs, useIdentity } from "../lib/identity";
import { LockMark, NeedsRole, useEditGate, useSession } from "../lib/session";
import { useCallback, useEffect, useMemo, useState, type FormEvent, type ReactNode } from "react";
import { Link } from "react-router-dom";
import { PageHeader } from "../components/PageHeader";
import { ErrorBox, Loading } from "../components/States";
import { RunSwitcher } from "../components/RunSwitcher";
import { ImportanceChip } from "../components/Chips";
import { TextField, rememberName, rememberedName } from "../components/Form";
import {
  ApiError,
  evaluateRun,
  freezeRun,
  getEvaluation,
  runFileUrl,
  type Evaluation,
  type EvaluationAnswer,
} from "../lib/api";
import { useRole, useRuns } from "../lib/state";
import { useT, type I18n } from "../lib/i18n";
import { OriginalText } from "../components/OriginalText";
import type { Permission } from "../lib/words";

/** D-059: whole percent for people (matches evaluation.md, e.g. 28%); exact stored value for auditors. */
const pctWholeIn = (fmt: I18n["fmt"]) => (v: number | null | undefined) => (typeof v === "number" ? fmt.pct(Math.round(v * 100)) : "—");
const exact = (v: number | null | undefined) => (typeof v === "number" ? String(v) : "—");

function LockIcon() {
  return (
    <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="#111111" strokeWidth="2.2" aria-hidden="true" className="mr-1.5 inline align-[-2px]">
      <rect x="5" y="11" width="14" height="10" rx="2" />
      <path d="M8 11V7a4 4 0 0 1 8 0v4" />
    </svg>
  );
}

function where(seriesId: string | undefined, label: I18n["label"]): string {
  const [c, s] = String(seriesId ?? "").split(".");
  return `${label("country", c)} · ${label("series", s)}`;
}

/* ------------------------------------------------------- step cards (lock / compare) */
function StepCard({
  id,
  perm,
  step,
  title,
  text,
  official: off,
  button,
  disabledReason,
  onSubmit,
  busy,
  message,
  error,
  nameError,
}: {
  id: string;
  /** Permission the button needs (V2 roles). */
  perm: Permission;
  step: string;
  title: string;
  text: ReactNode;
  official: string;
  button: string;
  disabledReason?: string | null;
  onSubmit: (name: string) => void;
  busy: boolean;
  message?: string | null;
  error?: string | null;
  nameError?: string | null;
}) {
  const [name, setName] = useState(rememberedName);
  const { guard, locked, why } = useEditGate(perm);
  const { t } = useT();
  const { email } = useIdentity();
  const submit = (e: FormEvent) => {
    e.preventDefault();
    if (guard()) return;
    onSubmit((email ?? name).trim());
  };
  return (
    <section className="panel flex flex-col gap-4" aria-labelledby={`${id}-title`}>
      <span className="text-[13px] font-semibold text-ink-muted">{step}</span>
      <h2 id={`${id}-title`} className="m-0 text-[22px] font-extrabold">
        {title}
      </h2>
      <p className="m-0 max-w-[720px] text-[15px] leading-relaxed text-ink-body">{text}</p>
      {disabledReason ? (
        <p className="m-0 rounded-xl bg-chip px-4 py-3 text-[15px]">{disabledReason}</p>
      ) : (
        <form onSubmit={submit} noValidate className="flex flex-wrap items-start gap-3">
          {email ? (
            <div className="flex flex-[1_1_220px] flex-col gap-1 pt-[25px]">
              <RecordedAs email={email} />
              {nameError && (
                <span role="alert" className="text-[13px] font-semibold text-accent">
                  {nameError}
                </span>
              )}
            </div>
          ) : (
            <TextField
              id={`${id}-by`}
              label={t("Your name or ID")}
              value={name}
              onChange={(e) => setName(e.target.value)}
              disabled={busy}
              error={nameError}
              className="flex-[1_1_220px]"
              autoComplete="off"
            />
          )}
          <div className="pt-[25px]">
            <button type="submit" disabled={busy || locked} title={why || undefined} className="btn-primary disabled:cursor-not-allowed disabled:opacity-60">
              {busy ? t("Working…") : (
                <>
                  <LockMark perm={perm} />
                  {button}
                </>
              )}
            </button>
          </div>
        </form>
      )}
      {!disabledReason && <NeedsRole perm={perm} />}
      {error && <ErrorBox message={error} />}
      {message && <p className="m-0 text-[15px] font-semibold text-done">{message}</p>}
      <span className="auditor">{t("Official: {term}", { term: off })}</span>
    </section>
  );
}

/* ------------------------------------------------------- results */
function Results({ ev, runId, startedAt }: { ev: Evaluation; runId: string; startedAt?: string | null }) {
  const c = ev.counts;
  const { t, tn, tr, label, official, entries, fmt } = useT();
  const formatNumber = fmt.number;
  const pctWhole = pctWholeIn(fmt);
  const order = entries("errorType").map((e) => e.code);
  const kinds = Object.entries(ev.by_error_type ?? {}).sort(
    ([a], [b]) => (order.indexOf(a) + 1 || 99) - (order.indexOf(b) + 1 || 99),
  );
  const officialKind = (code: string) =>
    ev.errors?.find((e) => e.error_type === code)?.error_type_label ?? official("errorType", code);
  const unmatched = ev.unmatched_alerts ?? [];
  const byYear = useMemo(() => {
    const m = new Map<string, number>();
    for (const u of unmatched) m.set(u.period.slice(0, 4), (m.get(u.period.slice(0, 4)) ?? 0) + 1);
    return [...m.entries()].sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0]));
  }, [unmatched]);
  const notes = useMemo(() => [...new Set(unmatched.map((u) => u.note).filter((n): n is string => !!n))], [unmatched]);
  const [showAll, setShowAll] = useState(false);

  return (
    <>
      <section className="panel flex flex-col gap-5 p-6" aria-labelledby="headline-title">
        <div className="flex flex-col gap-1">
          <h2 id="headline-title" className="m-0 text-[22px] font-extrabold">
            {t("Validation result")}
          </h2>
          <p className="m-0 text-[15px] text-ink-muted">
            {startedAt && <>{t("Check validated: started {when} on the validation data.", { when: fmt.when(startedAt) })} </>}
            {ev.evaluated_at
              ? t("Compared {when} with the sealed list of {n} known issues.", { when: fmt.when(ev.evaluated_at), n: c.errors_total })
              : t("Compared with the sealed list of {n} known issues.", { n: c.errors_total })}
          </p>
          <span className="auditor">
            {t("run")} <span className="mono break-all">{runId}</span>
          </span>
        </div>
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
          <div role="group" aria-label={label("term", "recall")} className="flex flex-col gap-1.5 rounded-xl bg-page p-4">
            <span className="text-sm font-semibold text-ink-muted">{label("term", "recall")}</span>
            <span className={`font-title text-[44px] font-extrabold leading-tight ${c.errors_missed === 0 ? "text-done" : "text-ink"}`}>
              {c.errors_found} <span className="text-[22px] text-ink-muted">{t("of {total}", { total: c.errors_total })}</span>
            </span>
            <span className="text-sm leading-normal">
              {c.errors_missed === 0
                ? t("None missed.")
                : t("{n} missed. The table below shows which kind.", { n: c.errors_missed })}
            </span>
          </div>
          <div role="group" aria-label={t("Recall")} className="flex flex-col gap-1.5 rounded-xl bg-page p-4">
            <span className="text-sm font-semibold text-ink-muted">{t("Recall")}</span>
            <span className="font-title text-[44px] font-extrabold leading-tight text-ink">{pctWhole(ev.recall)}</span>
            <span className="text-sm leading-normal">{t("Share of the known issues that AEGIS found.")}</span>
            <span className="auditor">{t("Official measure: recall {pct} · stored value {value}", { pct: pctWhole(ev.recall), value: exact(ev.recall) })}</span>
          </div>
          <div role="group" aria-label={t("Precision")} className="flex flex-col gap-1.5 rounded-xl bg-page p-4">
            <span className="text-sm font-semibold text-ink-muted">{t("Precision")}</span>
            <span className="font-title text-[44px] font-extrabold leading-tight text-ink">{pctWhole(ev.precision)}</span>
            <span className="text-sm leading-normal">
              {t("{a} of {b} alerts matched a known issue.", { a: formatNumber(c.alerts_matching), b: formatNumber(c.alerts_total) })}{" "}
              {t("The other {n} did not match a known issue.", { n: formatNumber(c.alerts_unmatched) })}{" "}
              {unmatched.length > 0 && <a href="#unmatched-title">{t("See what they are below.")}</a>}
            </span>
            <span className="auditor">
              {t("Official measure: precision {pct} · stored value {value}", { pct: pctWhole(ev.precision), value: exact(ev.precision) })}
              {typeof ev.group_precision === "number" &&
                t(" · counted by number instead of by alert: {match} of {total} (stored value {value})", { match: c.groups_matching ?? "—", total: c.groups_total ?? "—", value: exact(ev.group_precision) })}
            </span>
          </div>
        </div>
      </section>

      <section className="panel flex flex-col gap-3 overflow-x-auto p-6" aria-labelledby="kinds-title">
        <h2 id="kinds-title" className="m-0 text-[22px] font-extrabold">
          {t("Result by kind of issue")}
        </h2>
        <table className="stack-sm w-full min-w-[520px] border-collapse text-sm">
          <caption className="sr-only">{t("Known issues by kind: how many are in the sealed list and how many AEGIS found.")}</caption>
          <thead>
            <tr className="text-left text-xs text-ink-muted">
              <th scope="col" className="w-[46%] border-b border-line p-3 font-semibold">{t("Kind of issue")}</th>
              <th scope="col" className="w-[14%] border-b border-line p-3 text-center font-semibold">{t("Known")}</th>
              <th scope="col" className="w-[14%] border-b border-line p-3 text-center font-semibold">{t("Found")}</th>
              <th scope="col" className="w-[26%] border-b border-line p-3 font-semibold">{t("Result")}</th>
            </tr>
          </thead>
          <tbody>
            {kinds.map(([code, k]) => (
              <tr key={code}>
                <th scope="row" className="border-b border-chip p-3 text-left font-medium">
                  {label("errorType", code)}
                  <span className="block text-xs font-normal text-ink-muted">{officialKind(code)}</span>
                </th>
                <td data-label={t("Known")} className="border-b border-chip p-3 text-center">{k.errors}</td>
                <td data-label={t("Found")} className="border-b border-chip p-3 text-center">{k.found}</td>
                <td className="border-b border-chip p-3 max-sm:pt-1.5">
                  {k.missed === 0 ? (
                    <span className="rounded-full bg-done-bg px-2.5 py-1 text-xs font-semibold text-done">{t("✓ All found")}</span>
                  ) : k.found === 0 ? (
                    <span className="rounded-full bg-first-bg px-2.5 py-1 text-xs font-semibold text-first">{t("None found")}</span>
                  ) : (
                    <span className="rounded-full bg-soon-bg px-2.5 py-1 text-xs font-semibold text-soon">{t("{n} missed", { n: k.missed })}</span>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
          <tfoot>
            <tr>
              <th scope="row" className="p-3 text-left font-bold">{t("Total")}</th>
              <td data-label={t("Known")} className="p-3 text-center font-bold">{c.errors_total}</td>
              <td data-label={t("Found")} className="p-3 text-center font-bold">{c.errors_found}</td>
              <td className="p-3" />
            </tr>
          </tfoot>
        </table>

        {(ev.errors?.length ?? 0) > 0 && (
          <details className="rounded-xl border border-line px-4 py-2">
            <summary className="min-h-[44px] cursor-pointer py-2.5 text-[15px] font-semibold">
              {t("See each known issue and the alerts that matched it")}
            </summary>
            <ul className="m-0 flex list-none flex-col gap-3 p-0 pb-3">
              {ev.errors!.map((e) => (
                <li key={e.id} className="flex flex-col gap-1 border-t border-chip pt-3 text-sm">
                  <span>
                    <span className="font-semibold">{label("errorType", e.error_type)}</span> · {where(e.series_id, label)} ·{" "}
                    {(e.periods ?? []).length > 1 ? t("{from} to {to}", { from: e.periods![0], to: e.periods![e.periods!.length - 1] }) : e.periods?.[0]}
                    {" · "}
                    {e.found ? <span className="font-semibold text-done">{t("found")}</span> : <span className="font-semibold text-accent">{t("missed")}</span>}
                    {e.methods && e.methods.length > 0 && <>{t(" by {methods}", { methods: e.methods.map((m) => label("method", m)).join(", ") })}</>}
                  </span>
                  {(e.matching_alert_ids ?? []).length > 0 && (
                    <span className="flex flex-wrap gap-x-3 gap-y-1">
                      {e.matching_alert_ids!.map((a) => (
                        <Link key={a} to={`/alerts/${encodeURIComponent(a)}`} className="font-mono text-xs">
                          {a}
                        </Link>
                      ))}
                    </span>
                  )}
                  <span className="auditor">{t("Register entry {id}", { id: e.id })}</span>
                </li>
              ))}
            </ul>
          </details>
        )}
        <span className="text-[13px] text-ink-muted">
          {t("With {n} known issues, this validation shows that the approach works on this data. It does not prove how it would perform on every dataset.", { n: c.errors_total })}
        </span>
      </section>

      {unmatched.length > 0 && (
        <section className="panel flex flex-col gap-3 p-6" aria-labelledby="unmatched-title">
          <h2 id="unmatched-title" className="m-0 text-[22px] font-extrabold">
            {t("The {n} other alerts", { n: formatNumber(unmatched.length) })}
          </h2>
          <p className="m-0 max-w-[760px] text-[15px] leading-relaxed text-ink-body">
            {tr("These alerts did not match a known issue. That does not make them wrong: each one is still a possible issue for a person to look at in {link}. Here is when they happened:", {
              link: <Link to="/alerts">{t("Things to check")}</Link>,
            })}
          </p>
          <ul className="m-0 flex list-none flex-wrap gap-2 p-0" aria-label={t("Other alerts by year")}>
            {byYear.map(([y, n]) => (
              <li key={y} className="rounded-full bg-chip px-3 py-1.5 text-[13px] font-semibold">
                {tn(n, "{year}: {n} alert", "{year}: {n} alerts", { year: y })}
              </li>
            ))}
          </ul>
          {notes.map((n) => (
            <blockquote key={n} className="m-0 border-l-[3px] border-line pl-4 text-[15px] leading-relaxed text-ink-body">
              <OriginalText>{n}</OriginalText>
              <span className="block text-xs text-ink-muted">{t("Note saved with the comparison")}</span>
            </blockquote>
          ))}
          <details open={showAll} onToggle={(e) => setShowAll((e.target as HTMLDetailsElement).open)} className="rounded-xl border border-line px-4 py-2">
            <summary className="min-h-[44px] cursor-pointer py-2.5 text-[15px] font-semibold">{t("See the list")}</summary>
            {showAll && (
              <div className="overflow-x-auto pb-2">
                <table className="stack-sm w-full min-w-[520px] border-collapse text-sm">
                  <caption className="sr-only">{t("Alerts that did not match a known issue")}</caption>
                  <thead>
                    <tr className="text-left text-xs text-ink-muted">
                      <th scope="col" className="border-b border-line p-2 font-semibold">#</th>
                      <th scope="col" className="border-b border-line p-2 font-semibold">{t("Importance")}</th>
                      <th scope="col" className="border-b border-line p-2 font-semibold">{t("Where")}</th>
                      <th scope="col" className="border-b border-line p-2 font-semibold">{t("Why it was flagged")}</th>
                    </tr>
                  </thead>
                  <tbody>
                    {unmatched.map((u) => (
                      <tr key={u.alert_id}>
                        <td data-label="#" className="border-b border-chip p-2 text-ink-muted">{u.rank ?? "—"}</td>
                        <td className="border-b border-chip p-2">
                          <ImportanceChip severity={u.severity} />
                        </td>
                        <th scope="row" className="border-b border-chip p-2 text-left font-semibold">
                          <Link to={`/alerts/${encodeURIComponent(u.alert_id)}`}>{where(u.series_id, label)}</Link>
                          <span className="block text-xs font-normal text-ink-muted">{u.period}</span>
                        </th>
                        <td data-label={t("Why it was flagged")} className="border-b border-chip p-2">{label("reason", u.reason_code)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </details>
        </section>
      )}

      <section className="panel flex flex-col gap-3 p-6" aria-labelledby="how-title">
        <h2 id="how-title" className="m-0 text-[22px] font-extrabold">
          {t("How this validation works")}
        </h2>
        <ol className="m-0 flex max-w-[760px] list-decimal flex-col gap-2 pl-5 text-[15px] leading-relaxed text-ink-body">
          <li>{t("The validation data is a copy of the original data that contains known, recorded issues. Their list is sealed: AEGIS never reads it while it searches.")}</li>
          <li>{t("AEGIS runs its usual check. Its alerts are then locked with a fingerprint, so they cannot change without it showing.")}</li>
          <li>{t("Only then is the sealed list opened and compared with the locked alerts, with a fixed matching rule.")}</li>
        </ol>
        <p className="m-0 max-w-[760px] text-[15px] leading-relaxed text-ink-body">
          {t("Recall is the share of the known issues that AEGIS found. Precision is the share of the alerts that matched a known issue. An alert that matches no known issue is still a possible issue for a person to review.")}
        </p>
      </section>

      <section className="flex flex-col gap-2" aria-label={t("Downloads and technical detail")}>
        <div className="flex flex-wrap gap-3">
          <a className="btn-secondary min-h-[44px] px-4 py-2 text-sm" href={runFileUrl(runId, "evaluation.md")} download>
            {t("Download the validation report (Markdown)")}
          </a>
          <a className="btn-secondary min-h-[44px] px-4 py-2 text-sm" href={runFileUrl(runId, "evaluation.json")} download>
            {t("Download the results (JSON)")}
          </a>
        </div>
      </section>
    </>
  );
}

/* ------------------------------------------------------- page */
/** Online demo without the answer card (D-064): the stored result of the official practice check. */
function OfficialResult({ runId, startedAt }: { runId: string; startedAt?: string | null }) {
  const [ev, setEv] = useState<Evaluation | null>(null);
  useEffect(() => {
    const ctrl = new AbortController();
    getEvaluation(runId, ctrl.signal)
      .then((r) => setEv(r.evaluation ?? null))
      .catch(() => setEv(null));
    return () => ctrl.abort();
  }, [runId]);
  if (!ev) return null;
  return <Results ev={ev} runId={runId} startedAt={startedAt} />;
}

export default function Practice() {
  const { t, label, official, text, apiMsg, screen, fmt } = useT();
  const formatNumber = fmt.number;
  const formatWhen = fmt.when;
  const { session } = useSession();
  const noAnswerCard = session.public_mode && !session.compare_available;
  const { runs, selected, selectRun, loading: runsLoading, error: runsError, reload, refreshSelected } = useRuns();
  const { role } = useRole();
  const runId = selected?.run_id ?? null;
  const [data, setData] = useState<EvaluationAnswer | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [tick, setTick] = useState(0);
  const [busy, setBusy] = useState(false);
  const [actionError, setActionError] = useState<string | null>(null);
  const [nameError, setNameError] = useState<string | null>(null);
  const [message, setMessage] = useState<string | null>(null);

  useEffect(() => {
    if (!runId) return;
    const ctrl = new AbortController();
    setError(null);
    getEvaluation(runId, ctrl.signal)
      .then((d) => setData(d))
      .catch((e: unknown) => {
        if ((e as Error)?.name === "AbortError") return;
        setError(e instanceof ApiError ? e.message : text("genericError"));
      });
    return () => ctrl.abort();
  }, [runId, tick]);

  useEffect(() => {
    setActionError(null);
    setNameError(null);
    setMessage(null);
  }, [runId]);

  /** The practice check that was already compared (to jump to it from another check). */
  const comparedRun = useMemo(
    () => runs.find((r) => r.evaluated === true && !r.replay_of) ?? runs.find((r) => r.evaluated === true) ?? null,
    [runs],
  );

  const act = useCallback(
    async (kind: "freeze" | "evaluate", name: string) => {
      if (!runId) return;
      setActionError(null);
      setMessage(null);
      if (!name) {
        setNameError(t("Please type your name or ID."));
        return;
      }
      setNameError(null);
      rememberName(name);
      setBusy(true);
      try {
        const res = kind === "freeze" ? await freezeRun(runId, name, role) : await evaluateRun(runId, name);
        setMessage(res.message ? apiMsg(res.message) : null);
        setTick((t) => t + 1);
        reload();
        refreshSelected();
      } catch (e) {
        if (e instanceof ApiError) {
          if (e.fields.by) setNameError(e.fields.by);
          else setActionError(e.message);
        } else setActionError(text("genericError"));
      } finally {
        setBusy(false);
      }
    },
    [runId, role, reload, refreshSelected],
  );

  const current = data && data.run_id === runId ? data : null;
  const st = current?.state;
  const nMistakes = current?.evaluation?.counts.errors_total;

  const header = (
    <PageHeader
      title={screen("practice")}
      purpose={
        nMistakes
          ? t("AEGIS is tested on a copy of the data that contains {n} known, recorded issues. Their list is sealed: AEGIS searches without seeing it. Once the results are locked, the list is opened and compared: issues found, missed, precision and recall.", { n: nMistakes })
          : t("AEGIS is tested on a copy of the data that contains known, recorded issues. Their list is sealed: AEGIS searches without seeing it. Once the results are locked, the list is opened and compared: issues found, missed, precision and recall.")
      }
    />
  );

  if (runsLoading && !selected)
    return (
      <>
        {header}
        <div className="panel">
          <Loading />
        </div>
      </>
    );
  if (runsError)
    return (
      <>
        {header}
        <ErrorBox message={runsError} onRetry={reload} />
      </>
    );
  if (!selected)
    return (
      <>
        {header}
        <section className="panel flex flex-col items-start gap-3">
          <h2 className="m-0 text-2xl font-extrabold">{t("No check yet")}</h2>
          <p className="m-0 text-[15px] text-ink-muted">{t("Start a check on the validation data first.")}</p>
          <Link to="/" className="btn-primary">
            {t("Start a check →")}
          </Link>
        </section>
      </>
    );

  const showOfficial =
    comparedRun && comparedRun.run_id !== runId ? (
      <button type="button" className="btn-secondary" onClick={() => selectRun(comparedRun.run_id)}>
        {t("Show the official validation check")}
      </button>
    ) : null;

  return (
    <>
      {header}
      <div className="w-full max-w-[460px]">
        <RunSwitcher />
      </div>

      {error && <ErrorBox message={error} onRetry={() => setTick((t) => t + 1)} />}
      {!error && !current && (
        <div className="panel">
          <Loading text={t("Loading the validation results…")} />
        </div>
      )}

      {current && st && !st.is_practice_dataset && (
        <section className="panel flex flex-col items-start gap-3" aria-labelledby="notpractice-title">
          <h2 id="notpractice-title" className="m-0 text-2xl font-extrabold">
            {current.dataset === "imported"
              ? t("This check used your own file")
              : t("This check used the {data}", { data: label("dataset", current.dataset ?? "").toLowerCase() })}
          </h2>
          {current.dataset === "imported" && (
            <p className="m-0 max-w-[720px] text-[15px] leading-relaxed text-ink-body">
              {t("Imported files have no sealed list of known issues, so there is nothing to compare with.")}{" "}
              {t("Its alerts are still things to check, and its proof folder works as usual.")}
            </p>
          )}
          <p className="m-0 max-w-[720px] text-[15px] leading-relaxed text-ink-body">
            {t("Detection validation needs the {data}: a copy of the original data with a sealed list of known issues. Only there can AEGIS be compared with that list. Choose a validation check above, or start one.", { data: label("dataset", st.practice_dataset ?? "test").toLowerCase() })}
          </p>
          <div className="flex flex-wrap gap-3">
            {showOfficial}
            <Link to="/" className="btn-primary">
              {t("Start a validation check →")}
            </Link>
          </div>
        </section>
      )}

      {current && st && st.is_practice_dataset && (
        <>
          {st.frozen && current.frozen && (
            <span className="self-start rounded-full bg-chip px-3.5 py-2 text-[13px] font-semibold">
              <LockIcon />
              {st.evaluated
                ? t("The results were locked before the sealed list was opened")
                : t("The results were locked {when} by {name}", { when: formatWhen(current.frozen.frozen_at), name: current.frozen.frozen_by ?? "—" })}
            </span>
          )}

          {!st.frozen && (
            <>
              <StepCard
                id="lock"
                perm="practice.freeze"
                step={t("Part 1 of 2")}
                title={t("Lock the results")}
                text={t("Locking saves this check's list of {n} alerts with a fingerprint. After that, nobody can change the alerts without it showing, so the comparison with the sealed list is fair.", { n: formatNumber(selected.alerts_total ?? null) })}
                official={t("{term} (FR-EVAL-01)", { term: official("term", "freeze") })}
                button={t("Lock the results")}
                disabledReason={
                  st.can_freeze
                    ? null
                    : selected.status !== "COMPLETED"
                      ? t("This check did not finish, so its results cannot be locked. Start a new validation check.")
                      : t("This check has no alerts to lock.")
                }
                onSubmit={(n) => act("freeze", n)}
                busy={busy}
                message={message}
                error={actionError}
                nameError={nameError}
              />
              {showOfficial && <div>{showOfficial}</div>}
            </>
          )}

          {st.frozen && !st.evaluated && noAnswerCard && (
            <>
              <section className="panel flex flex-col gap-3" aria-labelledby="compare-title">
                <span className="text-[13px] font-semibold text-ink-muted">{t("Part 2 of 2")}</span>
                <h2 id="compare-title" className="m-0 text-[22px] font-extrabold">
                  {t("Compare with the sealed list")}
                </h2>
                <p className="m-0 rounded-xl bg-chip px-4 py-3 text-[15px]">
                  {t("The sealed list of known issues is not on this server: the comparison is done on the team PC.")}
                  {comparedRun ? t(" Below: the official result.") : ""}
                </p>
                <span className="auditor">{t("Official: {term}", { term: t("{term} (FR-EVAL-03) · not available on the online demo (D-064)", { term: official("term", "evaluation") }) })}</span>
              </section>
              {comparedRun && (
                <>
                  <p className="m-0 flex flex-col gap-0.5 text-[15px] text-ink-muted">
                    {t("The official validation check, compared on the team PC:")}
                    <span className="auditor">
                      {text("auditorPrefix")} {t("run")} <span className="font-mono">{comparedRun.run_id}</span>
                    </span>
                  </p>
                  <OfficialResult runId={comparedRun.run_id} startedAt={comparedRun.started_at} />
                </>
              )}
            </>
          )}

          {st.frozen && !st.evaluated && !noAnswerCard && (
            <>
              <StepCard
                id="compare"
                perm="practice.evaluate"
                step={t("Part 2 of 2")}
                title={t("Compare with the sealed list")}
                text={t("AEGIS opens the sealed list of known issues for the first time and compares it with the locked alerts. The result is saved with the check.")}
                official={t("{evaluation} (FR-EVAL-03) · matching rule {id} v{v}", { evaluation: official("term", "evaluation"), id: current.matching_rule?.id ?? "", v: current.matching_rule?.version ?? "" })}
                button={t("Compare with the sealed list")}
                disabledReason={
                  st.can_evaluate
                    ? null
                    : st.alerts_unchanged_since_freeze === false
                      ? t("The alerts changed after they were locked, so the comparison is not allowed. Start a new validation check.")
                      : t("This check cannot be compared right now.")
                }
                onSubmit={(n) => act("evaluate", n)}
                busy={busy}
                message={message}
                error={actionError}
                nameError={nameError}
              />
              {showOfficial && <div>{showOfficial}</div>}
            </>
          )}

          {st.evaluated && current.evaluation && (
            <>
              {message && <p className="m-0 text-[15px] font-semibold text-done">{message}</p>}
              <Results ev={current.evaluation} runId={current.run_id} startedAt={selected.started_at} />
              <p className="auditor m-0 break-words">
                {text("auditorPrefix")} {t("sealed list of known issues (sealed register) {file} fingerprint", { file: current.evaluation.register?.file ?? "" })}{" "}
                <span className="font-mono">{current.evaluation.register?.sha256 ?? "—"}</span> (
                {current.evaluation.register?.hash_check ? apiMsg(current.evaluation.register.hash_check) : t("not checked")}) · {t("matching rule")}{" "}
                {current.evaluation.matching_rule?.id ?? current.matching_rule?.id} v
                {current.evaluation.matching_rule?.version ?? current.matching_rule?.version}
                {t(" · results locked {when} by {name} · locked list fingerprint", { when: current.frozen?.frozen_at ?? current.evaluation.frozen?.frozen_at ?? "—", name: current.frozen?.frozen_by ?? "—" })}{" "}
                <span className="font-mono">{current.frozen?.sha256 ?? current.evaluation.frozen?.sha256 ?? "—"}</span> ·
                {t(" · compared {when}", { when: current.evaluation.evaluated_at ?? "—" }).replace(/^ · /, " ")}
              </p>
            </>
          )}
        </>
      )}
    </>
  );
}
