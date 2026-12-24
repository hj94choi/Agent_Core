"""Command-line entry point for Agent Core."""

import json
import sys
import time


def _plain_request(argv):
    return len(argv) == 1 and argv[0] in ("delivery", "orchestrate")


# Delivery options also operate only on JSON. No path arguments are accepted.
# Keep the Path-valued ROOT for library callers and all other commands.
if __name__ == "__main__" and (sys.argv[1:2] == ["delivery"] or _plain_request(sys.argv[1:])):
    from os.path import dirname, realpath
    ROOT = dirname(dirname(realpath(__file__)))
else:
    from pathlib import Path
    ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from Agent_Harness.contracts import _unique_fields
from Agent_Harness.git_source import SourceError, check_change_scope, resolve_commit


def coordinate(mode="orchestrate", *, accepted=None, sessions=None, write_ids=(), durations=()):
    try:
        data = sys.stdin.buffer.read(1_048_577)
        if len(data) > 1_048_576:
            raise ValueError("Goal request exceeds 1 MiB")
        request = json.loads(data.decode("utf-8-sig"), object_pairs_hook=_unique_fields)
        if mode == "delivery":
            from Agent_Harness.delivery import delivery, session_batch
            if not isinstance(request, dict) or set(request) != {"plan", "targets", "receipts", "control"}:
                raise ValueError("Expected plan, targets, receipts and control")
            result = delivery(**request, accepted=accepted)
            if sessions is not None:
                estimates = {}
                for key, value in durations:
                    if key in estimates or not value.isascii() or not value.isdecimal():
                        raise ValueError("Supply each read step once with integer milliseconds")
                    estimates[key] = int(value)
                result["sessions"] = session_batch(**request, accepted=accepted,
                                                   capacity=sessions, writes=write_ids,
                                                   duration_ms=estimates)
            elif write_ids or durations:
                raise ValueError("Supply --sessions with --write-id or --duration-ms")
            if result["status"] == "COMPLETE" and not result["deliverable"]:
                result["status"] = "UNBOUND"
        else:
            from Agent_Harness.orchestration import orchestrate
            result = orchestrate(request)
    except (SourceError, ValueError, RecursionError, OverflowError, OSError) as error:
        print(json.dumps(dict(status="INVALID", reason=str(error))))
        return 2
    print(json.dumps(result))
    if mode == "delivery":
        return int(result["status"] != "COMPLETE")
    return int(result["status"] == "HOLD")


def local_copy(argv):
    import argparse
    from Agent_Harness.workspace import recovery_copy
    parser = argparse.ArgumentParser(description=recovery_copy.__doc__, allow_abbrev=False)
    parser.add_argument("mode", choices=("protect", "recover"))
    parser.add_argument("--repo", type=Path, required=True)
    parser.add_argument("--backup", type=Path, required=True)
    parser.add_argument("--allow-path", action="append", required=True)
    parser.add_argument("--sha256", required=argv[0] == "recover")
    args = parser.parse_args(argv)
    if args.mode == "protect" and args.sha256 is not None:
        parser.error("Only recover accepts a receipt digest")
    try:
        print(json.dumps(recovery_copy(args.repo, args.backup, args.allow_path, restore=args.sha256)))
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


def main(argv=None, *, root=ROOT):
    argv = sys.argv[1:] if argv is None else list(argv)
    if _plain_request(argv):
        return coordinate(argv[0])

    # A single canonical commitment is unambiguous. Keep the binding check in
    # delivery and let argparse handle every other spelling or combination.
    if (len(argv) == 3 and argv[:2] == ["delivery", "--accepted"]
            and len(argv[2]) == 64 and all(c in "0123456789abcdef" for c in argv[2])):
        return coordinate("delivery", accepted=argv[2])

    import argparse
    if argv and argv[0] == "delivery":
        parser = argparse.ArgumentParser(prog="core.py delivery", allow_abbrev=False)
        parser.add_argument("--accepted", help="Commitment saved at intake, independent of receipts")
        parser.add_argument("--sessions", type=int, help="Plan assignments for 0 to 4 total host slots")
        parser.add_argument("--duration-ms", action="append", nargs=2, default=[],
                            metavar=("STEP", "MS"), help="Estimated duration of an independent read")
        parser.add_argument("--write-id", action="append", default=[],
                            help="Include this independently authorized isolated step in the plan")
        options = parser.parse_args(argv[1:])
        return coordinate("delivery", accepted=options.accepted,
                          sessions=options.sessions, write_ids=options.write_id, durations=options.duration_ms)
    if argv and argv[0] in ("protect", "recover"):
        return local_copy(argv)
    if argv and argv[0] in ("feedback-hook", "feedback-hooks"):
        from Agent_Harness.feedback_hook import main as hook
        return hook(argv, ROOT)
    if argv and argv[0] == "feedback":
        parser = argparse.ArgumentParser(description="Read local project observations without running checks.")
        parser.add_argument("--repo", action="append", type=Path, required=True)
        parser.add_argument("--observations", type=Path, required=True)
        args = parser.parse_args(argv[1:])
        try:
            from Agent_Harness.feedback import review_projects
            print(json.dumps(review_projects(args.repo, args.observations)))
        except Exception as error:
            print(json.dumps(dict(status="UNVERIFIED", reason=type(error).__name__)))
            return 2
        return 0
    parser = argparse.ArgumentParser(description=__doc__, epilog="Use delivery with JSON on stdin to reconcile goals. Use feedback --help to review local observations.")
    parser.add_argument("mode", choices=("instructions", "snapshot", "check", "audit", "verify", "prepare", "paths", "orchestrate", "protect", "recover"))
    parser.add_argument("--ref", help="Local ref (default: HEAD); explicit fallback for prepare --live")
    parser.add_argument("--live", action="store_true", help="Read the current public GitHub main for prepare")
    parser.add_argument("--index", action="store_true",
                        help="Return public provenance and ordered rule IDs for prepare --live only")
    parser.add_argument("--recheck", action="store_true",
                        help="Compare prepare --live with an accepted full --ref commit, without stale fallback")
    parser.add_argument("--base-ref", help="Reviewed comparison baseline for audit or verify")
    parser.add_argument("--repo", type=Path, help="Review a project. Plain verify --repo checks working files only.")
    parser.add_argument("--observations", type=Path, help="Save compact project outcomes in a chosen local directory")
    parser.add_argument("--output", type=Path, help="Write to a new file instead of stdout")
    parser.add_argument("--reviewed-move", nargs=2, action="append", default=[], metavar=("OLD", "NEW"),
                        help="Reviewed one-to-one edited move with exact commit IDs and matching file types")
    parser.add_argument("--allow-path", action="append", default=[], metavar="PATH",
                        help="Check exact committed file scope in audit; repeat per allowed path")
    parser.add_argument("--unit-test", action="append", default=[], metavar="SELECTOR",
                        help="Run reviewed finite unittest selectors after exact scope audit; repeat per selector")
    parser.add_argument("--expected-tests", type=int, help="Exact required test count for --unit-test")
    parser.add_argument("--test-timeout", type=int, metavar="SECONDS",
                        help="Project test runner timeout in seconds (default 1800, maximum 86400)")
    parser.add_argument("--require-test", action="append", default=[], metavar="ID",
                        help="Require this exact test ID in the selected suite. Repeat for each required case.")
    parser.add_argument("--baseline-receipt", type=Path, metavar="JSON",
                        help="Keep the reviewed baseline test IDs and compare their outcomes.")
    parser.add_argument("--role-review", type=Path, action="append", default=[], metavar="JSON",
                        help="Reconcile a pinned cross-role review with freshly observed unit tests.")
    parser.add_argument("--role-review-sha256", action="append", default=[], metavar="SHA256",
                        help="Independently reviewed SHA-256 of --role-review.")
    args = parser.parse_args(argv)
    if args.index and (args.mode != "prepare" or not args.live or args.ref is not None or args.recheck):
        parser.error("--index requires prepare --live without --ref or --recheck")
    if args.recheck and args.mode != "prepare":
        parser.error("--recheck is only for prepare")
    if args.observations and (not args.repo or not (args.mode == "verify" or args.mode == "audit" and args.unit_test)):
        parser.error("--observations needs project verification or a scoped project test run")
    if args.mode in ("protect", "recover"):
        parser.error("Put protect or recover before the options")
    if args.mode == "orchestrate":
        parser.error("orchestrate reads a JSON request from stdin and takes no options")

    from Agent_Harness.context import SPECIFICATION_URL, live_index, prepare_context, read_context
    from Agent_Harness.verification import (PROJECT_TEST_TIMEOUT, audit_files, baseline_outcomes,
                                            baseline_receipt, checked_outcomes,
                                            check_context, check_checkout_paths, compare_outcomes,
                                            read_role_review, verify_core, verify_project_unittest)

    previous = None
    if args.mode == "verify" and args.repo:
        try:
            if not args.baseline_receipt:
                if args.expected_tests is not None or args.test_timeout is not None or any(
                        v for k, v in vars(args).items() if k not in {"mode", "repo", "observations"}):
                    parser.error("Plain verify --repo accepts only the project root")
                from Agent_Harness.workspace import audit_workspace
                started = time.monotonic_ns()
                result = audit_workspace(args.repo)
                attach_observations(args, result, started)
                print(json.dumps(result))
                return int(bool(result["findings"]))
            if (not args.ref or not args.allow_path or args.unit_test or args.expected_tests is not None
                    or args.base_ref or args.require_test or args.role_review or args.role_review_sha256):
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
    if args.reviewed_move and (args.mode not in {"audit", "verify"} or not args.ref):
        parser.error("--reviewed-move requires audit or verify with explicit --base-ref and --ref")
    if args.mode not in {"instructions", "snapshot"} and args.output:
        parser.error("--output is only for instructions and snapshot")
    if (args.mode in {"audit", "verify"}) != bool(args.base_ref):
        parser.error("--base-ref is required for audit and verify only")
    if args.mode != "audit" and args.repo:
        parser.error("--repo is available for project audit and verification")
    if args.mode != "prepare" and args.live:
        parser.error("--live is only for prepare")
    if args.mode == "prepare":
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
    ref = args.ref or "HEAD"
    try:
        if args.mode == "verify":
            return verify_core(root, args.base_ref, ref, reviewed_moves=args.reviewed_move)
        if args.mode == "audit":
            started = time.monotonic_ns()
            if args.allow_path:
                changed, outside = check_change_scope(args.repo or root, args.base_ref, ref, args.allow_path)
                print(f"{'REVIEW' if outside else 'PASS'} {args.base_ref}..{ref} | committed path scope | {len(changed)} changed", flush=True)
                for path in outside:
                    print(f"OUTSIDE_SCOPE {json.dumps(path)}", flush=True)
                if outside:
                    review_evidence(args, "scope", outside, started)
                    return 1
            output, status = audit_files(args.repo or root, args.base_ref, ref, reviewed_moves=args.reviewed_move)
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
        else:
            output = instructions + "\n"
        if args.output:
            with args.output.open("xb") as destination:
                destination.write(output.encode("utf-8"))
        else:
            sys.stdout.buffer.write(output.encode("utf-8"))
    except (SourceError, OSError, UnicodeError) as error:
        print(f"Agent Core: {error}", file=sys.stderr)
        return 2 if args.mode in {"audit", "verify"} else 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
