"""Command-line entry point for Agent Core."""

import json
import sys
import time


def direct_request(argv):
    """Recognize only the JSON invocations that must start without argparse or pathlib."""
    if len(argv) == 1 and argv[0] in ("delivery", "orchestrate"):
        return argv[0], None
    if (len(argv) == 3 and argv[:2] == ["delivery", "--accepted"]
            and len(argv[2]) == 64 and all(c in "0123456789abcdef" for c in argv[2])):
        return "delivery", argv[2]
    return None


if __name__ == "__main__" and direct_request(sys.argv[1:]):
    from os.path import dirname, realpath
    ROOT = dirname(dirname(realpath(__file__)))
else:
    from pathlib import Path
    ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from Agent_Harness.contracts import _unique_fields
from Agent_Harness.git_source import SourceError, check_change_scope, resolve_commit


def coordinate(mode="orchestrate", *, accepted=None, sessions=None, write_ids=(), durations=(),
               handoff_ms=None):
    try:
        data = sys.stdin.buffer.read(1_048_577)
        if len(data) > 1_048_576:
            raise ValueError("Goal request exceeds 1 MiB")
        request = json.loads(data.decode("utf-8-sig"), object_pairs_hook=_unique_fields)
        if mode == "outcome":
            from Agent_Harness.outcome import assess
            result = assess(request, accepted)
        elif mode == "delivery":
            from Agent_Harness.delivery import delivery
            if not isinstance(request, dict) or set(request) != {"plan", "targets", "receipts", "control"}:
                raise ValueError("Expected plan, targets, receipts and control")
            estimates = {}
            if sessions is not None:
                for key, value in durations:
                    if key in estimates or not value.isascii() or not value.isdecimal():
                        raise ValueError("Supply each read step once with integer milliseconds")
                    estimates[key] = int(value)
            elif write_ids or durations:
                raise ValueError("Supply --sessions with --write-id or --duration-ms")
            result = delivery(**request, accepted=accepted, capacity=sessions,
                              writes=write_ids, duration_ms=estimates, handoff_ms=handoff_ms)
            if result["status"] == "COMPLETE" and not result["deliverable"]:
                result["status"] = "UNBOUND"
        else:
            from Agent_Harness.orchestration import orchestrate
            result = orchestrate(request)
    except (SourceError, ValueError, RecursionError, OverflowError, OSError) as error:
        print(json.dumps(dict(status="INVALID", reason=str(error))))
        return 2
    print(json.dumps(result))
    if mode == "outcome":
        return int(result["status"] != "VERIFIED")
    if mode == "delivery":
        return int(result["status"] != "COMPLETE")
    return int(result["status"] == "HOLD")


def _evidence_answer(report):
    """Project a freshly checked report onto the fixed final-answer schema."""
    event = report["event"]
    changes = ("regressed", "still_failing", "recovered")
    counts = [report["comparison"][key]["count"] for key in changes] if "comparison" in report else [0, 0, 0]
    return [event["target"], event["control"], report["tests"], report["failed"]["count"],
            report["unconfirmed"]["count"], *counts]


def local_copy(args):
    from Agent_Harness.workspace import recovery_copy
    digest = args.sha256 if args.mode == "recover" else None
    try:
        print(json.dumps(recovery_copy(args.repo, args.backup, args.allow_path, restore=digest)))
    except (OSError, SourceError, ValueError) as error:
        print(f"Agent Core: {error}", file=sys.stderr)
        return 2
    return 0


def attach_observations(args, receipt, started):
    if args.observations is None:
        return
    # A storage failure must not change or replay the original operation.
    try:
        from Agent_Harness.feedback import from_receipt, record
        event = from_receipt(args.repo, receipt, elapsed_ms=(time.monotonic_ns() - started) // 1_000_000)
        report = record(args.repo, args.observations, event)
        receipt["feedback"] = dict(saved=True, samples=report["observations"],
                                   review_next=[t["category"] for t in report["topics"]
                                                if t["repeated"] or t["latest_observation"] != "PASS"][:5])
    except Exception as error:
        receipt["feedback"] = dict(saved=False, reason=type(error).__name__)


def review_evidence(args, kind, findings, started):
    if args.observations:
        result = dict(check=kind, status="REVIEW", base=args.base_ref, commit=args.ref,
                      findings=list(findings), tests="NOT_RUN", completion="NOT_RUN")
        attach_observations(args, result, started)
        result.pop("findings")
        print(json.dumps(result))


SOURCE_COMMANDS = {
    "instructions": "Print the starter instructions from a local commit.",
    "snapshot": "Export the instructions and specification for offline use.",
    "check": "Validate the committed Core context.",
    "prepare": "Prepare a local or live Core context as JSON.",
    "paths": "Check the spelling of tracked paths in the current checkout.",
    "audit": "Review committed changes and optionally run scoped project tests.",
    "verify": "Verify Core changes or inspect a project workspace or test receipt.",
}


def source_options(parser, mode):
    # None describes the union of options accepted before a command by older callers.
    parser.add_argument("--ref", help="Local commit or ref (default: HEAD)")
    if mode in (None, "instructions", "snapshot"):
        parser.add_argument("--output", type=Path, help="Write to a new file instead of stdout")
    if mode in (None, "instructions"):
        parser.add_argument("--task-stdin", action="store_true",
                            help="Read one UTF-8 task and return guidance for a host retaining verified Core rules.")
    if mode in (None, "prepare"):
        parser.add_argument("--live", action="store_true",
                            help="Read public GitHub main, using an explicit --ref as fallback")
        parser.add_argument("--index", action="store_true",
                            help="Return public provenance and ordered rule IDs for --live only")
        parser.add_argument("--recheck", action="store_true",
                            help="Compare --live with an accepted full --ref commit without fallback")
    if mode not in (None, "audit", "verify"):
        return
    parser.add_argument("--base-ref", help="Reviewed comparison baseline")
    parser.add_argument("--repo", type=Path, help="Project root. Plain verify checks working files and applicable desktop evidence.")
    parser.add_argument("--observations", type=Path, help="Save compact project outcomes in a local directory")
    parser.add_argument("--reviewed-split", nargs="+", default=[], metavar="PATH",
                        help="Original QUICKSTART.md followed by new reference pages in reading order")
    parser.add_argument("--reviewed-move", nargs=2, action="append", default=[], metavar=("OLD", "NEW"),
                        help="Reviewed one-to-one edited move with exact commit IDs and matching file types")
    parser.add_argument("--allow-path", action="append", default=[], metavar="PATH",
                        help="Check exact committed file scope. Repeat per allowed path.")
    parser.add_argument("--baseline-receipt", type=Path, metavar="JSON",
                        help="Keep the reviewed baseline test IDs and compare their outcomes.")
    parser.add_argument("--test-timeout", type=int, metavar="SECONDS",
                        help="Project test runner timeout in seconds (default 1800, maximum 86400)")
    if mode in (None, "verify"):
        parser.add_argument("--csharp", action="store_true",
                            help="Review C# project roots and test file placement")
        parser.add_argument("--csharp-log", action="append", default=[], metavar="FILE",
                            help="Check a plain MSBuild log relative to the project root (repeatable)")
        parser.add_argument("--design", action="store_true",
                            help="Require reviewed design references and current rendered measurements")
        parser.add_argument("--desktop-interactions", action="store_true",
                            help="Require a desktop interaction inventory even for unrecognized controls")
        parser.add_argument("--desktop", action="store_true",
                            help="Require a desktop window plan even without recognized project markers")
    if mode == "verify":
        # Receipt replay fills the audit selection from the receipt, never from CLI selectors.
        parser.set_defaults(unit_test=None, expected_tests=None, require_test=(), role_review=(),
                            role_review_sha256=())
        return
    parser.add_argument("--unit-test", action="append", default=[], metavar="SELECTOR",
                        help="Run reviewed finite unittest selectors after exact scope audit. Repeat per selector.")
    parser.add_argument("--expected-tests", type=int, help="Exact required test count for --unit-test")
    parser.add_argument("--require-test", action="append", default=[], metavar="ID",
                        help="Require this exact test ID in the selected suite. Repeat for each required case.")
    parser.add_argument("--role-review", type=Path, action="append", default=[], metavar="JSON",
                        help="Reconcile a pinned cross-role review with freshly observed unit tests.")
    parser.add_argument("--role-review-sha256", action="append", default=[], metavar="SHA256",
                        help="Independently reviewed SHA-256 of --role-review.")


def command_first(argv):
    """Keep legacy leading options in order, even when a value is a command name."""
    if not argv or not argv[0].startswith("-") or argv[0] in ("-h", "--help"):
        return argv
    import argparse
    prefix = argparse.ArgumentParser()
    source_options(prefix, None)
    prefix.add_argument("tail", nargs=argparse.REMAINDER)
    tail = prefix.parse_args(argv).tail
    if not tail or tail[0] not in SOURCE_COMMANDS:
        prefix.error("Put the command before its options")
    return [tail[0], *argv[:-len(tail)], *tail[1:]]


def command_parser():
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="mode", required=True, title="commands", metavar="COMMAND")

    def command(name, description, *, allow_abbrev=False):
        return commands.add_parser(name, help=description, description=description, allow_abbrev=allow_abbrev)

    for name, description in SOURCE_COMMANDS.items():
        source_options(command(name, description, allow_abbrev=True), name)

    release = command("public-release", "Check public app documentation and optional local ZIP assets offline.")
    release.add_argument("--repo", required=True, type=Path, help="Project directory containing README.md")
    release.add_argument("--notes", required=True, type=Path, help="Reader-facing release notes in Markdown")
    release.add_argument("--repository", required=True, metavar="OWNER/REPO", help="Target GitHub repository")
    release.add_argument("--version", required=True, help="Release tag, including the leading v")
    release.add_argument("--asset", required=True, help="Exact versioned ZIP filename")
    release.add_argument("--description", required=True, help="Current or proposed repository description")
    release.add_argument("--purpose", required=True, action="append", metavar="WORD",
                         help="Specific function word expected in the description and README introduction. Repeatable.")
    release.add_argument("--reviewed-title", help="Exact independently reviewed README title for a brand or alias")
    release.add_argument("--locale-exception", action="append", choices=("readme", "notes", "description"),
                         default=[], help="Allow a localized opening for this surface only. Repeatable.")
    release.add_argument("--artifacts", type=Path, help="Check the named ZIP and its .sha256 file in this directory")

    command("orchestrate", "Plan the next stage from a JSON request on stdin.")
    outcome = command("outcome", "Assess one project result and its corrections from JSON on stdin.")
    outcome.add_argument("--accepted", required=True, help="Original delivery commitment saved at intake")
    evidence = command("test-evidence", "Summarize saved project test results for one outcome without running tests.")
    evidence.add_argument("--answer", action="store_true",
                          help="Emit only the final JSON array of two verdicts and six test ID counts.")
    evidence.add_argument("--receipt", required=True, type=Path, help="Final scoped audit JSON file")
    evidence.add_argument("--receipt-sha256", help="Check the exact current receipt against its saved digest.")
    evidence.add_argument("--ref", required=True, help="Reviewed full project commit")
    evidence.add_argument("--target-test", required=True, action="append", help="Requested behavior test ID. Repeatable.")
    evidence.add_argument("--control-test", required=True, action="append", help="Preservation test ID. Repeatable.")
    evidence.add_argument("--baseline-receipt", type=Path, help="Original baseline file used by audit")
    evidence.add_argument("--base-ref", help="Reviewed full baseline commit")
    batch = command("test-evidence-batch", "Return checked answers for a pinned list of local test receipts.")
    batch.add_argument("--manifest", required=True, type=Path, help="Local JSON list of 1 to 32 requests")
    batch.add_argument("--sha256", required=True, help="Reviewed SHA-256 of the request list")
    delivery = command("delivery", "Reconcile a plan and its receipts from JSON on stdin.")
    delivery.add_argument("--accepted", help="Commitment saved at intake, independent of receipts")
    delivery.add_argument("--sessions", type=int, help="Plan assignments for 0 to 4 total host slots")
    delivery.add_argument("--handoff-ms", type=int,
                          help="Draft only: overhead per extra worker, with --sessions and --duration-ms")
    delivery.add_argument("--duration-ms", action="append", nargs=2, default=[],
                          metavar=("STEP", "MS"), help="Estimated duration of an independent read")
    delivery.add_argument("--write-id", action="append", default=[],
                          help="Include this independently authorized isolated step in the plan")

    protect = command("protect", "Save selected project files to a new private directory.")
    recover = command("recover", "Restore missing files without replacing existing paths.")
    for sub in (protect, recover):
        sub.add_argument("--repo", type=Path, required=True, help="Project root")
        sub.add_argument("--backup", type=Path, required=True, help="Private backup directory")
        sub.add_argument("--allow-path", action="append", required=True, help="Exact project path. Repeat per file.")
    recover.add_argument("--sha256", required=True, help="Digest from the original protection receipt")

    feedback = command("feedback", "Read local project observations without running checks.", allow_abbrev=True)
    feedback.add_argument("--repo", action="append", type=Path, required=True, help="Repeat per project root.")
    event = command("feedback-hook", "Process one local hook event from JSON on stdin.")
    config = command("feedback-hooks", "Print local hook configuration without installing it.")
    gate = command("completion-gate", "Run a reviewed check on changed turns alongside feedback.")
    gate.add_argument("--state", dest="observations", type=Path, required=True)
    gate.add_argument("check", nargs=argparse.REMAINDER, help="Fixed command after --")
    for sub in (event, config):
        sub.add_argument("--check", nargs=argparse.REMAINDER, help="Optional trusted project check")
    for sub in (event, config, gate):
        sub.add_argument("--repo", type=Path, required=True, help="Trusted project root")
    for sub in (feedback, event, config):
        sub.add_argument("--observations", type=Path, required=True, help="Private observation directory")
    return parser


def main(argv=None, *, root=ROOT):
    argv = sys.argv[1:] if argv is None else list(argv)
    request = direct_request(argv)
    if request:
        mode, accepted = request
        return coordinate(mode, accepted=accepted)

    parser = command_parser()
    args = parser.parse_args(command_first(argv))
    if args.mode == "public-release":
        from Agent_Harness.public_release import check_release
        report = check_release(args.repo, args.notes, args.repository, args.version, args.asset,
                               args.description, args.purpose, reviewed_title=args.reviewed_title,
                               locale_exception=args.locale_exception, artifacts=args.artifacts)
        print(json.dumps(report))
        return int(report["status"] != "PASS")
    if args.mode == "delivery":
        return coordinate(args.mode, accepted=args.accepted, sessions=args.sessions,
                          write_ids=args.write_id, durations=args.duration_ms, handoff_ms=args.handoff_ms)
    if args.mode == "orchestrate":
        return coordinate(args.mode)
    if args.mode == "outcome":
        return coordinate(args.mode, accepted=args.accepted)
    if args.mode == "test-evidence-batch":
        from Agent_Harness.outcome import test_batch
        try:
            reports = test_batch(args.manifest, args.sha256)
        except (SourceError, ValueError, OSError, RecursionError) as error:
            print(f"Agent Core: {error}", file=sys.stderr)
            return 2
        answers = {key: _evidence_answer(report) if report is not None else None
                   for key, report in reports.items()}
        print(json.dumps(answers, separators=(",", ":")))
        if None in answers.values():
            return 2
        return int(any(answer[:2] != ["PASS", "PASS"] for answer in answers.values()))
    if args.mode == "test-evidence":
        from Agent_Harness.outcome import test_evidence
        try:
            report = test_evidence(args.receipt, args.ref, args.target_test, args.control_test,
                                   baseline=args.baseline_receipt, base=args.base_ref,
                                   expected_sha256=args.receipt_sha256)
        except (SourceError, ValueError, OSError, RecursionError) as error:
            print(f"Agent Core: {error}", file=sys.stderr)
            return 2
        if args.answer:
            print(json.dumps(_evidence_answer(report), separators=(",", ":")))
        else:
            print(json.dumps(report))
        return int(any(report["event"][key] != "PASS" for key in ("target", "control")))
    if args.mode in ("protect", "recover"):
        return local_copy(args)
    if args.mode in ("feedback-hook", "feedback-hooks", "completion-gate"):
        from Agent_Harness.feedback_hook import main as hook
        return hook(args, ROOT)
    if args.mode == "feedback":
        return feedback(args)
    if args.mode in ("audit", "verify"):
        return review(args, root, parser)
    if args.mode == "prepare":
        return prepare(args, root, parser)
    return local_context(args, root)


def feedback(args):
    try:
        from Agent_Harness.feedback import review_projects
        print(json.dumps(review_projects(args.repo, args.observations)))
    except Exception as error:
        print(json.dumps(dict(status="UNVERIFIED", reason=type(error).__name__)))
        return 2
    return 0


def prepare(args, root, parser):
    from Agent_Harness.context import live_index, prepare_context
    if args.index and (not args.live or args.ref is not None or args.recheck):
        parser.error("--index requires prepare --live without --ref or --recheck")
    try:
        if args.index:
            result = live_index()
        else:
            result = prepare_context(root, args.live, args.ref, recheck=args.recheck)
    except (SourceError, OSError, UnicodeError) as error:
        print(json.dumps({"status": "UNVERIFIED", "reason": str(error)}))
        return 2
    print(json.dumps(result, ensure_ascii=True))
    return 0 if result["status"] == "READY" else 2


def review(args, root, parser):
    if args.reviewed_split and (args.baseline_receipt or (args.mode == "verify" and args.repo)):
        parser.error("--reviewed-split requires a committed source audit")
    from Agent_Harness.verification import (PROJECT_TEST_TIMEOUT, audit_files, baseline_outcomes,
                                            baseline_receipt, checked_outcomes, compare_outcomes,
                                            read_role_review, verify_core, verify_project_unittest)

    if args.observations and (not args.repo or args.mode == "audit" and not args.unit_test):
        parser.error("--observations needs project verification or a scoped project test run")
    if args.mode == "verify" and args.csharp and (not args.repo or args.baseline_receipt):
        parser.error("--csharp requires plain verify --repo")
    if args.mode == "verify" and args.csharp_log and (not args.repo or args.baseline_receipt):
        parser.error("--csharp-log requires plain verify --repo")
    if args.mode == "verify" and args.design and (not args.repo or args.baseline_receipt):
        parser.error("--design requires plain verify --repo")
    if args.mode == "verify" and args.desktop_interactions and (not args.repo or args.baseline_receipt):
        parser.error("--desktop-interactions requires plain verify --repo")
    if args.mode == "verify" and args.desktop and (not args.repo or args.baseline_receipt):
        parser.error("--desktop requires plain verify --repo")
    previous = None
    if args.mode == "verify" and args.repo:
        try:
            if not args.baseline_receipt:
                if (args.ref is not None or args.base_ref is not None or args.test_timeout is not None
                        or args.allow_path or args.reviewed_move):
                    parser.error("Plain verify --repo accepts only the project root")
                from Agent_Harness.workspace import audit_workspace
                started = time.monotonic_ns()
                result = audit_workspace(args.repo, csharp=args.csharp, csharp_logs=args.csharp_log,
                                         desktop=args.desktop, design=args.design,
                                         desktop_interactions=args.desktop_interactions)
                attach_observations(args, result, started)
                print(json.dumps(result))
                return int(bool(result["findings"]))
            if not args.ref or not args.allow_path or args.base_ref:
                parser.error("Receipt replay needs --ref and --allow-path. Use audit for a changed test plan.")
            prior, digest = baseline_receipt(args.baseline_receipt)
            if not isinstance(prior, dict) or prior.get("role_review") is not None:
                raise SourceError("Use audit with a fresh review for reviewed role plans.")
            args.base_ref = prior.get("commit")
            before = checked_outcomes(prior, args.base_ref)
            args.unit_test = prior.get("selectors")
            args.expected_tests = len(before)
            previous = before, digest
            args.mode = "audit"
        except (OSError, SourceError) as error:
            print(f"Agent Core: {error}", file=sys.stderr)
            return 2
    if args.test_timeout is not None and (not args.unit_test or not 1 <= args.test_timeout <= 86400):
        parser.error("--test-timeout needs a project test run and 1 to 86400 seconds")
    if args.role_review or args.role_review_sha256:
        if len(args.role_review) != 1 or len(args.role_review_sha256) != 1 or not args.require_test:
            parser.error("Supply one --role-review and --role-review-sha256 with explicit --require-test IDs")
    if args.unit_test or args.expected_tests is not None or args.require_test or args.baseline_receipt:
        if (args.mode != "audit" or not args.allow_path or not args.ref or not args.unit_test
                or args.expected_tests is None or args.expected_tests < 1):
            parser.error("Project tests require audit, exact refs, --allow-path, --unit-test and --expected-tests")
    if args.allow_path and (args.mode != "audit" or not args.ref):
        parser.error("--allow-path requires audit with explicit --base-ref and --ref")
    if args.reviewed_split and not args.ref:
        parser.error("--reviewed-split needs explicit commit IDs and a committed source audit")
    if args.reviewed_move and not args.ref:
        parser.error("--reviewed-move requires audit or verify with explicit --base-ref and --ref")
    if not args.base_ref:
        parser.error("--base-ref is required for audit and verify")
    ref = args.ref or "HEAD"
    try:
        if args.mode == "verify":
            return verify_core(root, args.base_ref, ref, reviewed_moves=args.reviewed_move,
                               reviewed_split=args.reviewed_split)
        started = time.monotonic_ns()
        if args.allow_path:
            changed, outside = check_change_scope(args.repo or root, args.base_ref, ref, args.allow_path)
            print(f"{'REVIEW' if outside else 'PASS'} {args.base_ref}..{ref} | committed path scope | {len(changed)} changed", flush=True)
            for path in outside:
                print(f"OUTSIDE_SCOPE {json.dumps(path)}", flush=True)
            if outside:
                review_evidence(args, "scope", outside, started)
                return 1
        output, status = audit_files(args.repo or root, args.base_ref, ref, reviewed_moves=args.reviewed_move,
                                     reviewed_split=args.reviewed_split)
        sys.stdout.buffer.write(output.encode("utf-8"))
        sys.stdout.flush()
        if status:
            review_evidence(args, "source", [line for line in output.splitlines()
                                            if line.startswith(("REMOVED ", "SHRUNK "))], started)
        if not status and args.unit_test:
            if args.role_review:
                review = read_role_review(args.role_review[0], args.role_review_sha256[0],
                                          args.base_ref, ref, changed, args.require_test)
            required = list(args.require_test)
            if args.baseline_receipt:
                before, digest = previous or baseline_outcomes(args.baseline_receipt, args.base_ref)
                required.extend(name for name in before if name not in args.require_test)
            started = time.monotonic_ns()
            receipt, status = verify_project_unittest(
                args.repo or root, ref, args.unit_test, args.expected_tests,
                required_tests=required,
                timeout=PROJECT_TEST_TIMEOUT if args.test_timeout is None else args.test_timeout)
            if args.baseline_receipt:
                receipt.update(baseline_receipt_sha256=digest,
                               comparison=compare_outcomes(before, receipt))
            receipt.update(base=args.base_ref, allowed_paths=args.allow_path,
                           changed_paths=list(changed), selectors=args.unit_test,
                           check="scoped_unittest", completion="NOT_RUN")
            if args.role_review:
                # Only this invocation's checked child results can satisfy the pinned IDs.
                outcomes = receipt.get("outcomes", {})
                absent = "NOT_RUN" if receipt.get("stage") == "selection" else "UNVERIFIED"
                for finding in review["findings"]:
                    finding["proof"] = {name: outcomes.get(name, absent) for name in finding["proof"]}
                review["status"] = "CONSISTENT" if status == 0 else "BLOCKED"
                receipt["role_review"] = review
            attach_observations(args, receipt, started)
            print(json.dumps(receipt), flush=True)
        return status
    except (SourceError, OSError, UnicodeError) as error:
        print(f"Agent Core: {error}", file=sys.stderr)
        return 2


def local_context(args, root):
    from Agent_Harness.context import SPECIFICATION_URL, read_context
    from Agent_Harness.verification import check_context, check_checkout_paths

    ref = args.ref or "HEAD"
    try:
        if args.mode == "paths":
            commit = resolve_commit(root, ref)
            if resolve_commit(root, "HEAD") != commit:
                raise SourceError("Path check requires the requested commit checked out.")
            print(check_checkout_paths(root, commit))
            return 0
        context = read_context(root, ref)
        commit, version, instructions, specification = context
        if args.mode == "check":
            output = check_context(root, context) + "\n"
        elif args.mode == "snapshot":
            output = (
                f"# Agent Core conversation snapshot\n\n"
                f"- Local source commit: `{commit}`\n"
                f"- Specification version: `{version}`\n"
                f"- [Current public specification]({SPECIFICATION_URL})\n\n"
                "Use for an authorized offline read. The snapshot does not establish current GitHub state.\n\n"
                f"## Custom instructions\n\n```text\n{instructions}\n```\n\n"
                f"## Committed specification\n\n{specification}"
            )
        elif args.task_stdin:
            from Agent_Harness.task_scope import MAX_TEXT, instructions as task_instructions
            raw = sys.stdin.buffer.read(4 * MAX_TEXT + 1)
            if len(raw) > 4 * MAX_TEXT:
                raise SourceError("Task input exceeds the byte limit.")
            try:
                output = task_instructions(raw.decode("utf-8-sig"), instructions) + "\n"
            except ValueError as error:
                raise SourceError("Expected one nonempty UTF-8 task.") from error
        else:
            output = instructions + "\n"
        if args.mode in ("instructions", "snapshot") and args.output:
            with args.output.open("xb") as destination:
                destination.write(output.encode("utf-8"))
        else:
            sys.stdout.buffer.write(output.encode("utf-8"))
    except (SourceError, OSError, UnicodeError) as error:
        print(f"Agent Core: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
