"""AEGIS command line: ``python -m aegis <command>`` (SRS section 4.11).

Commands delegate to the same functions the web interface uses (NFR-02):
    run            -> aegis.pipeline.runner.run(RunRequest)
    replay         -> aegis.evidence.replay.replay(run_id)
    verify         -> aegis.evidence.verify.verify(run_id)
    freeze         -> aegis.evaluation.freeze.freeze(run_id)
    evaluate       -> aegis.evaluation.evaluate.evaluate(run_id)
    change         -> aegis.governance.change.change(param, value, requested_by, reason, profile_path)
    reviewer-time  -> aegis.evaluation.reviewer_time.summarize(session)
    list           -> aegis.pipeline.runs.list_runs()

A command whose module is not built yet prints a friendly message and exits with code 2.
Errors are shown as plain messages, never as a traceback (use --debug to see one).
"""
from __future__ import annotations

import argparse
import importlib
import json
import sys
from pathlib import Path
from typing import Any, Callable, Optional, Sequence

EXIT_OK = 0
EXIT_FAILED = 1
EXIT_UNAVAILABLE = 2


class CommandUnavailable(Exception):
    """The module or function behind a command does not exist yet."""


def _load(module: str, func: str) -> Callable[..., Any]:
    try:
        mod = importlib.import_module(module)
    except ModuleNotFoundError as exc:
        # Only "not available" when the missing module is the target itself (or its package);
        # a missing import INSIDE an existing module is a real problem and must surface.
        if exc.name and (module == exc.name or module.startswith(exc.name + ".")):
            raise CommandUnavailable(f"This command is not available yet (module {module}).") from exc
        raise
    fn = getattr(mod, func, None)
    if not callable(fn):
        raise CommandUnavailable(
            f"This command is not available yet (function {func} in module {module})."
        )
    return fn


def _ensure_utf8_output() -> None:
    """Windows consoles may use cp1252; never crash on a non-ASCII character."""
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(errors="replace")  # type: ignore[attr-defined]
        except (AttributeError, ValueError):
            pass


def _to_plain(result: Any) -> Any:
    from aegis.io_utils import to_jsonable

    return to_jsonable(result)


def _print_result(result: Any, as_json: bool) -> None:
    if result is None:
        return
    if isinstance(result, str):
        print(result)
        return
    plain = _to_plain(result)
    if as_json or not isinstance(plain, dict):
        print(json.dumps(plain, indent=2, ensure_ascii=False, sort_keys=True))
        return
    width = max((len(str(k)) for k in plain), default=0)
    for k, v in plain.items():
        if isinstance(v, (dict, list)):
            v = json.dumps(v, ensure_ascii=False, sort_keys=True)
        print(f"  {str(k).ljust(width)} : {v}")


def _exit_code_for(result: Any) -> int:
    """1 when the result says something failed (status FAILED_*, ok/identical False), else 0."""
    plain = _to_plain(result) if result is not None and not isinstance(result, str) else None
    if isinstance(plain, dict):
        status = str(plain.get("status", ""))
        if status.startswith("FAILED"):
            return EXIT_FAILED
        for key in ("ok", "passed", "identical", "intact"):
            if plain.get(key) is False:
                return EXIT_FAILED
    return EXIT_OK


# --------------------------------------------------------------------------- command handlers
def _cmd_run(args: argparse.Namespace) -> int:
    from aegis.models import RunRequest

    run = _load("aegis.pipeline.runner", "run")
    request = RunRequest(dataset=args.dataset, profile_path=args.profile, run_by=args.run_by)
    print(f"Running AEGIS on the {args.dataset} dataset ...")
    result = run(request)
    if args.json:
        _print_result(result, True)
    else:
        r = _to_plain(result)
        sev = r.get("alerts_by_severity", {}) or {}
        print(f"Run ID        : {r.get('run_id')}")
        print(f"Status        : {r.get('status')}")
        print(f"Rows loaded   : {r.get('rows_loaded')}")
        print(
            f"Checks        : {r.get('checks_passed')} passed, {r.get('checks_warned')} warnings, "
            f"{r.get('checks_failed')} failed"
        )
        print(
            f"Alerts        : {r.get('alerts_total')} possible issues to review "
            f"(High {sev.get('High', 0)}, Medium {sev.get('Medium', 0)}, Low {sev.get('Low', 0)})"
        )
        if r.get("evidence_version") is not None:
            print(
                f"Evidence      : version {r.get('evidence_version')}, "
                f"{r.get('completion_pct')}% complete, {r.get('evidence_status')}"
            )
        print(f"Run folder    : {r.get('run_dir')}")
        if r.get("message"):
            print(f"Note          : {r.get('message')}")
    return _exit_code_for(result)


def _simple(module: str, func: str, label: str) -> Callable[[argparse.Namespace], int]:
    def handler(args: argparse.Namespace) -> int:
        fn = _load(module, func)
        print(f"{label} {args.run_id} ...")
        result = fn(args.run_id)
        _print_result(result, args.json)
        return _exit_code_for(result)

    return handler


def _cmd_change(args: argparse.Namespace) -> int:
    fn = _load("aegis.governance.change", "change")
    result = fn(
        param=args.param,
        value=args.value,
        requested_by=args.requested_by,
        reason=args.reason,
        profile_path=args.profile,
        activate=False,  # V2 four-eyes (D-076): another approver activates it in the app
    )
    _print_result(result, args.json)
    if not args.json:
        print(f"Waiting for approval: another person with the approver role approves change "
              f"{result.get('change_id')} in the app (Settings & changes); the requester cannot.")
    return _exit_code_for(result)


def _cmd_reviewer_time(args: argparse.Namespace) -> int:
    fn = _load("aegis.evaluation.reviewer_time", "summarize")
    result = fn(args.session) if args.session else fn()
    _print_result(result, args.json)
    return _exit_code_for(result)


def _cmd_users(args: argparse.Namespace) -> int:
    """V2 accounts (D-076, D-078: sign-in by email, no passwords, no links). ``users list`` shows every
    account; ``users add <email> --roles reviewer,analyst`` adds one (acting as the superadmin, like the
    server operator); ``users init-superadmin`` makes sure the superadmin of the settings exists (it is
    also created automatically on first start). Works inside the Docker container too
    (``docker compose exec <service> python -m aegis users list``)."""
    import importlib

    accounts = importlib.import_module("api.accounts")
    try:
        if args.action == "list":
            users = accounts.list_users()
            if args.json:
                print(json.dumps(users, indent=2, ensure_ascii=False, sort_keys=True))
                return EXIT_OK
            print(f"{len(users)} account(s) in {accounts.users_dir()}:")
            for u in users:
                tags = (" [superadmin]" if u["is_superadmin"] else "") + ("" if u["active"] else " [deactivated]")
                print(f"  {u['email']}  roles: {', '.join(u['roles'])}{tags}")
            return EXIT_OK
        if args.action == "init-superadmin":
            out = accounts.ensure_superadmin()
            word = "created" if out["created"] else "already exists: nothing changed"
            print(f"The superadmin {out['user']['email']} {word}. Sign in by typing this email address.")
            return EXIT_OK
        if not args.email:
            print("Please give the email address: python -m aegis users add <email> --roles viewer",
                  file=sys.stderr)
            return EXIT_FAILED
        roles = [x.strip() for x in (args.roles or "").split(",") if x.strip()]
        if not roles:
            roles = list(accounts.load_roles().get("default_roles") or [])
        u = accounts.create_user(args.email, roles, None)
    except accounts.AccountError as exc:
        print(exc.message, file=sys.stderr)
        return EXIT_FAILED
    print(f"Account added: {u['email']} (roles: {', '.join(u['roles'])}). They sign in by typing this email "
          "address.")
    return EXIT_OK


def list_runs(dataset: Optional[str] = None, status: Optional[str] = None) -> list[dict]:
    """Runs of the runs folder (newest first) via aegis.pipeline.runs, optionally filtered."""
    from aegis.context import runs_root
    from aegis.pipeline.runs import list_runs as _list_runs

    rows = _list_runs(runs_root())  # runs_root() reports settings problems (e.g. a bad env var)
    if dataset:
        rows = [r for r in rows if r.get("dataset") == dataset]
    if status:
        rows = [r for r in rows if r.get("status") == status]
    return rows


def _cmd_list(args: argparse.Namespace) -> int:
    rows = list_runs(args.dataset, args.status)
    if args.json:
        print(json.dumps(rows, indent=2, ensure_ascii=False))
        return EXIT_OK
    if not rows:
        print("No runs yet. Start one with: python -m aegis run --dataset reference")
        return EXIT_OK
    cols = [("run_id", "Run ID"), ("started_at", "Started"), ("dataset", "Dataset"),
            ("status", "Status"), ("alerts_total", "Alerts"), ("evidence_version", "Evidence"),
            ("completion_pct", "Complete %"), ("evidence_status", "Pack")]
    table = [[("" if r.get(k) is None else (f"v{r.get(k)}" if k == "evidence_version" else str(r.get(k))))
              for k, _ in cols] for r in rows]
    widths = [max(len(h), *(len(row[i]) for row in table)) for i, (_, h) in enumerate(cols)]
    print("  ".join(h.ljust(w) for (_, h), w in zip(cols, widths)))
    print("  ".join("-" * w for w in widths))
    for row in table:
        print("  ".join(c.ljust(w) for c, w in zip(row, widths)))
    print(f"\n{len(rows)} run(s).")
    return EXIT_OK


# --------------------------------------------------------------------------- parser
def _dataset_choices() -> list[str]:
    try:
        from aegis.config import load_app_settings

        return list(load_app_settings().datasets)
    except Exception:  # noqa: BLE001 - settings problems are reported when the command runs
        return ["reference", "test"]


def build_parser() -> argparse.ArgumentParser:
    def _common(default: Any) -> argparse.ArgumentParser:
        c = argparse.ArgumentParser(add_help=False)
        c.add_argument("--json", action="store_true", default=default,
                       help="print the result as JSON")
        c.add_argument("--debug", action="store_true", default=default,
                       help="show the full technical details (traceback) if something fails")
        return c

    # The options work before or after the command; sub-command copies must not reset them.
    top_common = _common(False)
    common = _common(argparse.SUPPRESS)

    parser = argparse.ArgumentParser(
        prog="python -m aegis",
        description=(
            "AEGIS checks a saved BIS credit dataset, finds unusual observations (alerts = possible "
            "issues to review, never confirmed errors), explains them and keeps a complete, "
            "verifiable evidence pack for every run."
        ),
        epilog="Example: python -m aegis run --dataset reference",
        parents=[top_common],
    )
    sub = parser.add_subparsers(dest="command", metavar="<command>")

    p = sub.add_parser("run", parents=[common], help="run all stages on a saved dataset",
                       description="Load, check quality, detect, explain and write the evidence "
                                   "pack for one saved dataset.")
    p.add_argument("--dataset", required=True, choices=_dataset_choices(),
                   help="which saved dataset to use")
    p.add_argument("--profile", default=None,
                   help="profile settings file to use (default: the one in config/app_settings)")
    p.add_argument("--run-by", default="cli", help="who starts the run (name or ID), default: cli")
    p.set_defaults(handler=_cmd_run)

    for name, module, func, label, help_text in (
        ("replay", "aegis.evidence.replay", "replay", "Replaying run",
         "rerun a saved run from its saved input and settings and compare the alerts (EV-04)"),
        ("verify", "aegis.evidence.verify", "verify", "Verifying run",
         "recompute every file hash of a run and list changed or missing files (EV-03)"),
        ("freeze", "aegis.evaluation.freeze", "freeze", "Freezing alerts of run",
         "lock (hash) the alerts of a test run before any comparison with the error register"),
        ("evaluate", "aegis.evaluation.evaluate", "evaluate", "Evaluating run",
         "compare a frozen test run with the sealed error register (found / missed, precision, "
         "recall)"),
    ):
        sp = sub.add_parser(name, parents=[common], help=help_text, description=help_text)
        sp.add_argument("run_id", help="the run ID, e.g. RUN-20261214-153012-test-a1f3")
        sp.set_defaults(handler=_simple(module, func, label))

    p = sub.add_parser("list", parents=[common], help="list saved runs",
                       description="List the runs saved in the runs folder.")
    p.add_argument("--dataset", default=None, help="show only runs of this dataset")
    p.add_argument("--status", default=None, help="show only runs with this status, e.g. COMPLETED")
    p.set_defaults(handler=_cmd_list)

    p = sub.add_parser("change", parents=[common],
                       help="request a settings change: creates a new profile version (old kept)",
                       description="Change one profile setting through the governed workflow: a new "
                                   "profile version is created, the old one is kept, the change is "
                                   "logged and non-regression tests are run.")
    p.add_argument("--param", required=True,
                   help="setting to change, e.g. detection.robust_z.threshold")
    p.add_argument("--value", required=True, help="new value")
    p.add_argument("--requested-by", required=True, help="who asks for the change")
    p.add_argument("--reason", required=True, help="why the change is needed")
    p.add_argument("--profile", default=None, help="profile to start from (default: active one)")
    p.set_defaults(handler=_cmd_change)

    p = sub.add_parser("reviewer-time", parents=[common],
                       help="summarise reviewer-time test results (median time, agreement)",
                       description="Summarise the reviewer-time test: median decision time per "
                                   "format, agreement and unresolved alerts.")
    p.add_argument("--session", default=None, help="results file or folder of one test session")
    p.set_defaults(handler=_cmd_reviewer_time)

    p = sub.add_parser("users", parents=[common],
                       help="accounts: list them, add one, or make sure the superadmin exists",
                       description="AEGIS accounts (V2, D-078: sign-in by email, no passwords). 'list' shows "
                                   "every account; 'add <email> --roles reviewer,analyst' adds one; "
                                   "'init-superadmin' makes sure the superadmin of "
                                   "the active accounts settings (default config/accounts_settings_v1.1.yaml) exists.")
    p.add_argument("action", choices=["list", "add", "init-superadmin"], help="what to do")
    p.add_argument("email", nargs="?", default=None, help="the person's email (add only)")
    p.add_argument("--roles", default=None,
                   help="comma-separated roles for 'add' (default: the default roles of the active roles file, config/roles_v1.1.yaml)")
    p.set_defaults(handler=_cmd_users)
    return parser


def main(argv: Optional[Sequence[str]] = None) -> int:
    _ensure_utf8_output()
    parser = build_parser()
    args = parser.parse_args(argv)
    if not getattr(args, "command", None):
        parser.print_help()
        return EXIT_OK
    try:
        return int(args.handler(args) or EXIT_OK)
    except CommandUnavailable as exc:
        print(str(exc), file=sys.stderr)
        return EXIT_UNAVAILABLE
    except KeyboardInterrupt:
        print("Stopped by the user.", file=sys.stderr)
        return EXIT_FAILED
    except Exception as exc:  # noqa: BLE001 - plain message instead of a traceback
        if getattr(args, "debug", False):
            raise
        from aegis.config import ConfigError

        if isinstance(exc, ConfigError):
            print(f"Settings problem: {exc}", file=sys.stderr)
            return EXIT_UNAVAILABLE
        if isinstance(exc, FileNotFoundError):
            print(f"Not found: {exc}", file=sys.stderr)
            return EXIT_FAILED
        print(f"AEGIS stopped: {type(exc).__name__}: {exc}", file=sys.stderr)
        print("Run the same command with --debug to see the technical details.", file=sys.stderr)
        return EXIT_FAILED


if __name__ == "__main__":
    sys.exit(main())
