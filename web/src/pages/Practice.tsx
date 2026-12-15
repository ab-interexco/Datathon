import { LockMark, useEditGate, useSession } from "../lib/session";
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
import { entries, label, official, TEXT } from "../lib/words";
import { formatNumber, formatWhen } from "../lib/format";

/** D-059: whole percent for people (matches evaluation.md, e.g. 28%); exact stored value for auditors. */
const pctWhole = (v: number | null | undefined) => (typeof v === "number" ? `${Math.round(v * 100)}%` : "—");
const exact = (v: number | null | undefined) => (typeof v === "number" ? String(v) : "—");

function LockIcon() {
  return (
    <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="#111111" strokeWidth="2.2" aria-hidden="true" className="mr-1.5 inline align-[-2px]">
      <rect x="5" y="11" width="14" height="10" rx="2" />
      <path d="M8 11V7a4 4 0 0 1 8 0v4" />
    </svg>
  );
}

function where(seriesId: string | undefined): string {
  const [c, s] = String(seriesId ?? "").split(".");
  return `${label("country", c)} · ${label("series", s)}`;
}

/* ------------------------------------------------------- step cards (lock / compare) */
function StepCard({
  id,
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
  const { guard } = useEditGate();
  const submit = (e: FormEvent) => {
    e.preventDefault();
    if (guard()) return;
    onSubmit(name.trim());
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
          <TextField
            id={`${id}-by`}
            label="Your name or ID"
            value={name}
            onChange={(e) => setName(e.target.value)}
            disabled={busy}
            error={nameError}
            className="flex-[1_1_220px]"
            autoComplete="off"
          />
          <div className="pt-[25px]">
            <button type="submit" disabled={busy} className="btn-primary disabled:opacity-60">
              {busy ? "Working…" : (
                <>
                  <LockMark />
                  {button}
                </>
              )}
            </button>
          </div>
        </form>
      )}
      {error && <ErrorBox message={error} />}
      {message && <p className="m-0 text-[15px] font-semibold text-done">{message}</p>}
      <span className="auditor">Official: {off}</span>
    </section>
  );
}

/* ------------------------------------------------------- results */
function Results({ ev, runId }: { ev: Evaluation; runId: string }) {
  const c = ev.counts;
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
      <div className="grid grid-cols-1 gap-5 md:grid-cols-2">
        <section className="panel flex flex-col gap-2 p-6" aria-label="Hidden mistakes found">
          <span className="text-sm text-ink-muted">{label("term", "recall")}</span>
          <span className={`font-title text-[56px] font-extrabold leading-tight ${c.errors_missed === 0 ? "text-done" : "text-ink"}`}>
            {c.errors_found} <span className="text-[28px] text-ink-muted">of {c.errors_total} ({pctWhole(ev.recall)})</span>
          </span>
          <span className="text-sm leading-normal">
            {c.errors_missed === 0
              ? "None missed."
              : `${c.errors_missed} missed. The table below shows which kind.`}
          </span>
          <span className="auditor">Official measure: recall {pctWhole(ev.recall)} · stored value {exact(ev.recall)}</span>
        </section>
        <section className="panel flex flex-col gap-2 p-6" aria-label="Alerts that pointed at a hidden mistake">
          <span className="text-sm text-ink-muted">{label("term", "precision")}</span>
          <span className="font-title text-[56px] font-extrabold leading-tight text-ink">
            {c.alerts_matching} <span className="text-[28px] text-ink-muted">of {c.alerts_total} ({pctWhole(ev.precision)})</span>
          </span>
          <span className="text-sm leading-normal">
            The other {formatNumber(c.alerts_unmatched)} did not point at a hidden mistake.{" "}
            {unmatched.length > 0 && <a href="#unmatched-title">See what they are below.</a>}
          </span>
          <span className="auditor">
            Official measure: precision {pctWhole(ev.precision)} · stored value {exact(ev.precision)}
            {typeof ev.group_precision === "number" &&
              ` · counted by number instead of by alert: ${c.groups_matching ?? "—"} of ${c.groups_total ?? "—"} (stored value ${exact(ev.group_precision)})`}
          </span>
        </section>
      </div>

      <section className="panel flex flex-col gap-3 overflow-x-auto p-6" aria-labelledby="kinds-title">
        <h2 id="kinds-title" className="m-0 text-[22px] font-extrabold">
          Mistake by mistake
        </h2>
        <table className="stack-sm w-full min-w-[520px] border-collapse text-sm">
          <caption className="sr-only">Hidden mistakes by kind: how many were hidden and how many AEGIS found.</caption>
          <thead>
            <tr className="text-left text-xs text-ink-muted">
              <th scope="col" className="w-[46%] border-b border-line p-3 font-semibold">Kind of mistake</th>
              <th scope="col" className="w-[14%] border-b border-line p-3 text-center font-semibold">Hidden</th>
              <th scope="col" className="w-[14%] border-b border-line p-3 text-center font-semibold">Found</th>
              <th scope="col" className="w-[26%] border-b border-line p-3 font-semibold">Result</th>
            </tr>
          </thead>
          <tbody>
            {kinds.map(([code, k]) => (
              <tr key={code}>
                <th scope="row" className="border-b border-chip p-3 text-left font-medium">
                  {label("errorType", code)}
                  <span className="block text-xs font-normal text-ink-muted">{officialKind(code)}</span>
                </th>
                <td data-label="Hidden" className="border-b border-chip p-3 text-center">{k.errors}</td>
                <td data-label="Found" className="border-b border-chip p-3 text-center">{k.found}</td>
                <td className="border-b border-chip p-3 max-sm:pt-1.5">
                  {k.missed === 0 ? (
                    <span className="rounded-full bg-done-bg px-2.5 py-1 text-xs font-semibold text-done">✓ All found</span>
                  ) : k.found === 0 ? (
                    <span className="rounded-full bg-first-bg px-2.5 py-1 text-xs font-semibold text-first">None found</span>
                  ) : (
                    <span className="rounded-full bg-soon-bg px-2.5 py-1 text-xs font-semibold text-soon">{k.missed} missed</span>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
          <tfoot>
            <tr>
              <th scope="row" className="p-3 text-left font-bold">Total</th>
              <td data-label="Hidden" className="p-3 text-center font-bold">{c.errors_total}</td>
              <td data-label="Found" className="p-3 text-center font-bold">{c.errors_found}</td>
              <td className="p-3" />
            </tr>
          </tfoot>
        </table>

        {(ev.errors?.length ?? 0) > 0 && (
          <details className="rounded-xl border border-line px-4 py-2">
            <summary className="min-h-[44px] cursor-pointer py-2.5 text-[15px] font-semibold">
              See each hidden mistake and the alerts that pointed at it
            </summary>
            <ul className="m-0 flex list-none flex-col gap-3 p-0 pb-3">
              {ev.errors!.map((e) => (
                <li key={e.id} className="flex flex-col gap-1 border-t border-chip pt-3 text-sm">
                  <span>
                    <span className="font-semibold">{label("errorType", e.error_type)}</span> · {where(e.series_id)} ·{" "}
                    {(e.periods ?? []).length > 1 ? `${e.periods![0]} to ${e.periods![e.periods!.length - 1]}` : e.periods?.[0]}
                    {" · "}
                    {e.found ? <span className="font-semibold text-done">found</span> : <span className="font-semibold text-accent">missed</span>}
                    {e.methods && e.methods.length > 0 && <> by {e.methods.map((m) => label("method", m)).join(", ")}</>}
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
                  <span className="auditor">Register entry {e.id}</span>
                </li>
              ))}
            </ul>
          </details>
        )}
        <span className="text-[13px] text-ink-muted">
          With only {c.errors_total} hidden mistakes, these results show the idea works. They do not prove how it would do on
          every dataset.
        </span>
      </section>

      {unmatched.length > 0 && (
        <section className="panel flex flex-col gap-3 p-6" aria-labelledby="unmatched-title">
          <h2 id="unmatched-title" className="m-0 text-[22px] font-extrabold">
            The {formatNumber(unmatched.length)} other alerts
          </h2>
          <p className="m-0 max-w-[760px] text-[15px] leading-relaxed text-ink-body">
            These alerts did not point at a hidden mistake. That does not make them wrong: each one is still something unusual
            for a person to look at in <Link to="/alerts">Things to check</Link>. Here is when they happened:
          </p>
          <ul className="m-0 flex list-none flex-wrap gap-2 p-0" aria-label="Other alerts by year">
            {byYear.map(([y, n]) => (
              <li key={y} className="rounded-full bg-chip px-3 py-1.5 text-[13px] font-semibold">
                {y}: {n} {n === 1 ? "alert" : "alerts"}
              </li>
            ))}
          </ul>
          {notes.map((n) => (
            <blockquote key={n} className="m-0 border-l-[3px] border-line pl-4 text-[15px] leading-relaxed text-ink-body">
              {n}
              <span className="block text-xs text-ink-muted">Note saved with the comparison</span>
            </blockquote>
          ))}
          <details open={showAll} onToggle={(e) => setShowAll((e.target as HTMLDetailsElement).open)} className="rounded-xl border border-line px-4 py-2">
            <summary className="min-h-[44px] cursor-pointer py-2.5 text-[15px] font-semibold">See the list</summary>
            {showAll && (
              <div className="overflow-x-auto pb-2">
                <table className="stack-sm w-full min-w-[520px] border-collapse text-sm">
                  <caption className="sr-only">Alerts that did not point at a hidden mistake</caption>
                  <thead>
                    <tr className="text-left text-xs text-ink-muted">
                      <th scope="col" className="border-b border-line p-2 font-semibold">#</th>
                      <th scope="col" className="border-b border-line p-2 font-semibold">Importance</th>
                      <th scope="col" className="border-b border-line p-2 font-semibold">Where</th>
                      <th scope="col" className="border-b border-line p-2 font-semibold">Why it was flagged</th>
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
                          <Link to={`/alerts/${encodeURIComponent(u.alert_id)}`}>{where(u.series_id)}</Link>
                          <span className="block text-xs font-normal text-ink-muted">{u.period}</span>
                        </th>
                        <td data-label="Why it was flagged" className="border-b border-chip p-2">{label("reason", u.reason_code)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </details>
        </section>
      )}

      <section className="flex flex-col gap-2" aria-label="Downloads and technical detail">
        <div className="flex flex-wrap gap-3">
          <a className="btn-secondary min-h-[44px] px-4 py-2 text-sm" href={runFileUrl(runId, "evaluation.md")} download>
            Download the comparison report (Markdown)
          </a>
          <a className="btn-secondary min-h-[44px] px-4 py-2 text-sm" href={runFileUrl(runId, "evaluation.json")} download>
            Download the results (JSON)
          </a>
        </div>
      </section>
    </>
  );
}

/* ------------------------------------------------------- page */
/** Online demo without the answer card (D-064): the stored result of the official practice check. */
function OfficialResult({ runId }: { runId: string }) {
  const [ev, setEv] = useState<Evaluation | null>(null);
  useEffect(() => {
    const ctrl = new AbortController();
    getEvaluation(runId, ctrl.signal)
      .then((r) => setEv(r.evaluation ?? null))
      .catch(() => setEv(null));
    return () => ctrl.abort();
  }, [runId]);
  if (!ev) return null;
  return <Results ev={ev} runId={runId} />;
}

export default function Practice() {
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
        setError(e instanceof ApiError ? e.message : TEXT.genericError);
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
        setNameError("Please type your name or ID.");
        return;
      }
      setNameError(null);
      rememberName(name);
      setBusy(true);
      try {
        const res = kind === "freeze" ? await freezeRun(runId, name, role) : await evaluateRun(runId, name);
        setMessage(res.message ?? null);
        setTick((t) => t + 1);
        reload();
        refreshSelected();
      } catch (e) {
        if (e instanceof ApiError) {
          if (e.fields.by) setNameError(e.fields.by);
          else setActionError(e.message);
        } else setActionError(TEXT.genericError);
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
      title="Practice results"
      purpose={
        <>
          We hid {nMistakes ? `${nMistakes} mistakes` : "mistakes"} in a copy of the data and locked the answer card away. AEGIS
          searched without seeing it. Then we open the card and compare.
        </>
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
          <h2 className="m-0 text-2xl font-extrabold">No check yet</h2>
          <p className="m-0 text-[15px] text-ink-muted">Start a check on the practice data first.</p>
          <Link to="/" className="btn-primary">
            Start a check →
          </Link>
        </section>
      </>
    );

  const showOfficial =
    comparedRun && comparedRun.run_id !== runId ? (
      <button type="button" className="btn-secondary" onClick={() => selectRun(comparedRun.run_id)}>
        Show the official practice check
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
          <Loading text="Loading the practice results…" />
        </div>
      )}

      {current && st && !st.is_practice_dataset && (
        <section className="panel flex flex-col items-start gap-3" aria-labelledby="notpractice-title">
          <h2 id="notpractice-title" className="m-0 text-2xl font-extrabold">
            {current.dataset === "imported"
              ? "This check used your own file"
              : `This check used the ${label("dataset", current.dataset ?? "").toLowerCase()}`}
          </h2>
          {current.dataset === "imported" && (
            <p className="m-0 max-w-[720px] text-[15px] leading-relaxed text-ink-body">
              Imported files have no answer card: nobody hid mistakes in them on purpose, so there is nothing to compare with.
              Its alerts are still things to check, and its proof folder works as usual.
            </p>
          )}
          <p className="m-0 max-w-[720px] text-[15px] leading-relaxed text-ink-body">
            Practice results need the {label("dataset", st.practice_dataset ?? "test").toLowerCase()}: a copy of the original
            data with mistakes hidden on purpose. Only there can AEGIS be compared with the answer card. Choose a practice check
            above, or start one.
          </p>
          <div className="flex flex-wrap gap-3">
            {showOfficial}
            <Link to="/" className="btn-primary">
              Start a practice check →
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
                ? "The alerts were locked before the answer card was opened"
                : `The alerts were locked ${formatWhen(current.frozen.frozen_at)} by ${current.frozen.frozen_by ?? "—"}`}
            </span>
          )}

          {!st.frozen && (
            <>
              <StepCard
                id="lock"
                step="Part 1 of 2"
                title="Lock the answers"
                text={
                  <>
                    Locking saves this check's list of {formatNumber(selected.alerts_total ?? null)} alerts with a fingerprint.
                    After that, nobody can change the alerts without it showing, so the comparison with the answer card is fair.
                  </>
                }
                official={`${official("term", "freeze")} (FR-EVAL-01)`}
                button="Lock the answers"
                disabledReason={
                  st.can_freeze
                    ? null
                    : selected.status !== "COMPLETED"
                      ? "This check did not finish, so its answers cannot be locked. Start a new practice check."
                      : "This check has no alerts to lock."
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
                <span className="text-[13px] font-semibold text-ink-muted">Part 2 of 2</span>
                <h2 id="compare-title" className="m-0 text-[22px] font-extrabold">
                  Open the answer card and compare
                </h2>
                <p className="m-0 rounded-xl bg-chip px-4 py-3 text-[15px]">
                  The answer card is not on this server: the comparison is done on the team PC.
                  {comparedRun ? " Below: the official result." : ""}
                </p>
                <span className="auditor">Official: {official("term", "evaluation")} (FR-EVAL-03) · not available on the online demo (D-064)</span>
              </section>
              {comparedRun && (
                <>
                  <p className="m-0 flex flex-col gap-0.5 text-[15px] text-ink-muted">
                    The official practice check, compared on the team PC:
                    <span className="auditor">
                      {TEXT.auditorPrefix} run <span className="font-mono">{comparedRun.run_id}</span>
                    </span>
                  </p>
                  <OfficialResult runId={comparedRun.run_id} />
                </>
              )}
            </>
          )}

          {st.frozen && !st.evaluated && !noAnswerCard && (
            <>
              <StepCard
                id="compare"
                step="Part 2 of 2"
                title="Open the answer card and compare"
                text="AEGIS opens the sealed list of hidden mistakes for the first time and compares it with the locked alerts. The result is saved with the check."
                official={`${official("term", "evaluation")} (FR-EVAL-03) · matching rule ${current.matching_rule?.id ?? ""} v${current.matching_rule?.version ?? ""}`}
                button="Open the answer card and compare"
                disabledReason={
                  st.can_evaluate
                    ? null
                    : st.alerts_unchanged_since_freeze === false
                      ? "The alerts changed after they were locked, so the comparison is not allowed. Start a new practice check."
                      : "This check cannot be compared right now."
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
              <Results ev={current.evaluation} runId={current.run_id} />
              <p className="auditor m-0 break-words">
                {TEXT.auditorPrefix} answer card (sealed register) {current.evaluation.register?.file ?? ""} fingerprint{" "}
                <span className="font-mono">{current.evaluation.register?.sha256 ?? "—"}</span> (
                {current.evaluation.register?.hash_check ?? "not checked"}) · matching rule{" "}
                {current.evaluation.matching_rule?.id ?? current.matching_rule?.id} v
                {current.evaluation.matching_rule?.version ?? current.matching_rule?.version} · alerts locked{" "}
                {current.frozen?.frozen_at ?? current.evaluation.frozen?.frozen_at ?? "—"} by {current.frozen?.frozen_by ?? "—"} · locked
                list fingerprint <span className="font-mono">{current.frozen?.sha256 ?? current.evaluation.frozen?.sha256 ?? "—"}</span> ·
                compared {current.evaluation.evaluated_at ?? "—"}
              </p>
            </>
          )}
        </>
      )}
    </>
  );
}
