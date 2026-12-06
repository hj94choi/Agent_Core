"""Verify a trusted Agent Core commit locally; no grant, upload or host mediation."""
import argparse
import ast
from collections import Counter
import hashlib
import io
import json
import os
from pathlib import Path, PurePosixPath
import platform
import re
import stat
import subprocess
import sys
import tarfile
import tempfile
import time
import unittest
import uuid

GROUPS = {
    'specification': ('Specification', 'tests'),
    'library': ('Harness', 'tests'),
    'runtime': ('Harness', 'portable_runtime'),
}
SHA = re.compile(r'[0-9a-f]{40}\Z')
DEVICES = {'CON', 'PRN', 'AUX', 'NUL', *(f'COM{i}' for i in range(1, 10)),
           *(f'LPT{i}' for i in range(1, 10))}


def digest(data):
    return hashlib.sha256(data).hexdigest()


def git_blob(data):
    return hashlib.sha1(b'blob ' + str(len(data)).encode('ascii') + b'\0' + data).hexdigest()


def json_bytes(value):
    return (json.dumps(value, indent=2, sort_keys=True, ensure_ascii=True) + '\n').encode('utf-8')


def environment():
    # Keep the existing interpreter and Git; do not inherit alternate Git roots
    # or ambient Python module paths. This is not a sandbox or a credential grant.
    env = {k: v for k, v in os.environ.items()
           if k.upper() not in
           {'GIT_DIR', 'GIT_WORK_TREE', 'GIT_COMMON_DIR', 'GIT_INDEX_FILE',
            'GIT_OBJECT_DIRECTORY', 'GIT_ALTERNATE_OBJECT_DIRECTORIES',
            'GIT_NAMESPACE', 'GIT_PREFIX', 'GIT_REPLACE_REF_BASE',
            'PYTHONPATH', 'PYTHONHOME', 'GH_TOKEN', 'GITHUB_TOKEN',
            'GH_ENTERPRISE_TOKEN', 'GITHUB_ENTERPRISE_TOKEN', 'SSH_AUTH_SOCK'}}
    env.update(GIT_TERMINAL_PROMPT='0', PYTHONDONTWRITEBYTECODE='1')
    return env


def git(root, env, *args):
    run = subprocess.run(['git', '--no-replace-objects', *args], cwd=root, env=env,
                         stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=False)
    if run.returncode:
        raise RuntimeError(f"Git {args[0]} failed ({run.returncode})")
    return run.stdout


def exact_sha(raw):
    value = raw.decode('ascii').strip()
    if not SHA.fullmatch(value):
        raise ValueError('expected a full SHA-1 Git object identity')
    return value


def checked_path(name):
    # This tool handles the trusted Core tree, not arbitrary consumer paths.
    parts = name.split('/')
    if any(not p or p in {'.', '..'} or p.lower() == '.git' or
           p.endswith(('.', ' ')) or p.split('.')[0].upper() in DEVICES or
           any(ord(c) < 32 or c in '\\:<>"|?*' for c in p) for p in parts):
        raise ValueError('unsupported committed path')
    return PurePosixPath(name)


def inventory(root, env, commit):
    entries = {}
    folded = set()
    raw = git(root, env, 'ls-tree', '-r', '-z', '--full-tree', commit)
    for row in raw.split(b'\0'):
        if not row:
            continue
        meta, name = row.split(b'\t', 1)
        mode, kind, oid = meta.decode('ascii').split()
        path = name.decode('utf-8')
        checked_path(path)
        if (kind != 'blob' or mode not in {'100644', '100755'} or not SHA.fullmatch(oid)
                or path.casefold() in folded):
            raise ValueError('unsupported or duplicate tracked entry')
        entries[path] = (mode, oid)
        folded.add(path.casefold())
    if not entries:
        raise ValueError('empty tracked inventory')
    directories = {str(parent) for name in entries for parent in PurePosixPath(name).parents if str(parent) != '.'}
    identities = list(entries) + list(directories)
    if len({p.casefold() for p in identities}) != len(identities):
        raise ValueError('case-insensitive path collision')
    return entries


def snapshot(root, env, commit, entries, dest):
    # Archive only committed inputs. Suppress host newline defaults for this
    # command (never alter repository settings); explicit archive attributes
    # still cannot omit or transform a blob without failing the exact check.
    archive = git(root, env, '-c', 'core.autocrlf=false', '-c', 'core.eol=lf',
                  'archive', '--format=tar', commit)
    seen = set()
    with tarfile.open(fileobj=io.BytesIO(archive), mode='r:') as tar:
        for member in tar:
            name = member.name
            path = checked_path(name)
            if member.isdir():
                continue
            if not member.isfile() or name not in entries or name in seen:
                raise ValueError('unexpected archive member')
            data = tar.extractfile(member).read()
            mode, oid = entries[name]
            if git_blob(data) != oid or bool(member.mode & 0o111) != (mode == '100755'):
                raise ValueError('archive byte or mode mismatch')
            out = dest.joinpath(*path.parts)
            out.parent.mkdir(parents=True, exist_ok=True)
            with out.open('xb') as handle:
                handle.write(data)
            if os.name != 'nt':
                out.chmod(0o755 if mode == '100755' else 0o644)
            seen.add(name)
    if seen != set(entries):
        raise ValueError('incomplete committed snapshot')


def plain(path, directory=False):
    info = path.lstat()
    kind = stat.S_ISDIR if directory else stat.S_ISREG
    return kind(info.st_mode) and not (getattr(info, 'st_file_attributes', 0) & 0x400)


def verify_snapshot(root, entries):
    """Detect changed, missing or injected inputs between independent stages."""
    seen = set()
    directories = {str(p) for name in entries for p in PurePosixPath(name).parents if str(p) != '.'}
    def failed(error):
        raise error
    for folder, dirs, files in os.walk(root, followlinks=False, onerror=failed):
        for name in dirs:
            path = Path(folder) / name
            if path.relative_to(root).as_posix() not in directories or not plain(path, True):
                raise ValueError('snapshot directory changed')
        for name in files:
            path = Path(folder) / name
            rel = path.relative_to(root).as_posix()
            if rel not in entries or not plain(path) or git_blob(path.read_bytes()) != entries[rel][1]:
                raise ValueError('snapshot file changed')
            if os.name != 'nt' and bool(path.stat().st_mode & 0o111) != (entries[rel][0] == '100755'):
                raise ValueError('snapshot file mode changed')
            seen.add(rel)
    if seen != set(entries):
        raise ValueError('snapshot inventory changed')


def expected_ids(root, entries, group):
    """Independent static inventory of the current flat, declarative unittest contract.

    No import or unittest discovery is used. Unsupported inheritance, dynamic
    loaders and nested test declarations must be reviewed before adoption.
    """
    component, folder = GROUPS[group]
    prefix = component + '/' + folder + '/'
    ids = []
    for name in sorted(entries):
        if not name.startswith(prefix) or not name.endswith('.py'):
            continue
        relative = name[len(prefix):]
        if not PurePosixPath(relative).name.startswith('test'):
            continue
        if '/' in relative or not re.fullmatch(r'test\w*\.py', relative, re.ASCII):
            raise ValueError('unsupported test module layout')
        node = ast.parse((root / name).read_bytes(), filename=name)
        if any(isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name == 'load_tests'
               for n in ast.walk(node)):
            raise ValueError('custom load_tests requires explicit inventory review')
        classes = [n for n in node.body if isinstance(n, ast.ClassDef)]
        if len({n.name for n in classes}) != len(classes):
            raise ValueError('duplicate test class declaration')
        declared = set()
        for cls in classes:
            methods = [n for n in cls.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))
                       and n.name.startswith('test')]
            bases = [ast.unparse(n) for n in cls.bases]
            if not methods:
                # A derived test class with inherited methods is not the supported
                # flat declaration contract; discovery will also expose extra IDs.
                if any(b in {'unittest.TestCase', 'TestCase'} for b in bases):
                    raise ValueError('empty or inherited test case requires review')
                continue
            if bases not in (['unittest.TestCase'], ['TestCase']) or cls.decorator_list or cls.keywords:
                raise ValueError('unsupported test case declaration')
            if len({m.name for m in methods}) != len(methods):
                raise ValueError('duplicate test method declaration')
            for method in methods:
                if isinstance(method, ast.AsyncFunctionDef) or method.decorator_list:
                    raise ValueError('decorated/async test requires explicit inventory review')
                declared.add(id(method))
                ids.append(f'{Path(relative).stem}.{cls.name}.{method.name}')
        # Catch declarations hidden under conditional/nested definitions rather
        # than accidentally accepting a smaller expected inventory.
        if any(isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and
               n.name.startswith('test') and id(n) not in declared for n in ast.walk(node)):
            raise ValueError('non-flat test declaration requires review')
    if not ids or len(set(ids)) != len(ids):
        raise ValueError('empty or duplicate expected test inventory')
    return sorted(ids)


def same_ids(actual, expected):
    return len(actual) == len(set(actual)) and Counter(actual) == Counter(expected)


def flatten(suite):
    for item in suite:
        if isinstance(item, unittest.TestSuite):
            yield from flatten(item)
        else:
            yield item.id()


class Result(unittest.TextTestResult):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.started, self.successes = [], []

    def startTest(self, test):
        self.started.append(test.id())
        super().startTest(test)

    def addSuccess(self, test):
        self.successes.append(test.id())
        super().addSuccess(test)


def suite_worker(root, group, expected, report):
    component, folder = GROUPS[group]
    work = root / component
    os.chdir(work)
    search = [str(work / folder), str(work)]
    sys.path[:0] = search
    os.environ['PYTHONPATH'] = os.pathsep.join(search)
    loader = unittest.TestLoader()
    suite = loader.discover(folder)
    discovered = list(flatten(suite))
    result = {'discovered': discovered, 'started': [], 'successes': [],
              'loader_errors': len(loader.errors), 'tests_run': 0, 'problems': {}, 'status': 'FAIL'}
    if not loader.errors and same_ids(discovered, expected):
        run = unittest.TextTestRunner(stream=sys.stdout, verbosity=2, resultclass=Result).run(suite)
        problems = {k: len(getattr(run, k)) for k in
                    ('failures', 'errors', 'skipped', 'expectedFailures', 'unexpectedSuccesses')}
        result.update(started=run.started, successes=run.successes,
                      tests_run=run.testsRun, problems=problems)
        if (run.wasSuccessful() and not any(problems.values()) and run.testsRun == len(expected)
                and same_ids(run.started, expected) and same_ids(run.successes, expected)):
            result['status'] = 'PASS'
    else:
        print('FAIL: discovered tests differ from independent source inventory', file=sys.stderr)
        for error in loader.errors:
            print(error, file=sys.stderr)
    report.write_bytes(json_bytes(result))
    return 0 if result['status'] == 'PASS' else 1


def valid_result(result, expected):
    return (result.get('status') == 'PASS' and result.get('loader_errors') == 0
            and result.get('tests_run') == len(expected)
            and result.get('problems') == dict.fromkeys(
                ('failures', 'errors', 'skipped', 'expectedFailures', 'unexpectedSuccesses'), 0)
            and all(isinstance(result.get(k), list) and same_ids(result[k], expected)
                    for k in ('discovered', 'started', 'successes')))


def output_dir(path, root):
    if path is None:
        parent = Path(tempfile.gettempdir()).resolve()
        if parent == root or root in parent.parents:
            raise ValueError('default evidence output must be outside the source checkout')
        return Path(tempfile.mkdtemp(prefix='agent-core-verify-', dir=parent))
    dest = Path(path).resolve()
    if dest == root or root in dest.parents:
        raise ValueError('evidence output must be outside the source checkout')
    dest.mkdir(exist_ok=False)
    return dest


def verify(root, args, out):
    env = environment()
    receipt = {'schema': 1, 'attempt': uuid.uuid4().hex, 'status': 'BLOCKED',
               'started_utc': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()),
               'python': sys.version, 'interpreter': sys.executable,
               'system': platform.platform(), 'stages': {},
               'baseline': {'status': 'NOT_RUN', 'requested': args.base_ref},
               'boundary': 'Local trusted-fixture verification; not independent host authority or authenticated producer evidence.'}
    start = time.monotonic()
    try:
        top = Path(git(root, env, 'rev-parse', '--show-toplevel').decode('utf-8').strip()).resolve()
        if top != root:
            raise ValueError('runner must be located at the repository root')
        commit = exact_sha(git(root, env, 'rev-parse', '--verify', 'HEAD^{commit}'))
        if args.commit is not None and args.commit != commit:
            raise ValueError('HEAD differs from requested exact commit')
        tree = exact_sha(git(root, env, 'rev-parse', '--verify', f'{commit}^{{tree}}'))
        entries = inventory(root, env, commit)
        receipt.update(commit=commit, tree=tree, tracked_files=len(entries),
                       inventory_sha256=digest(json_bytes(entries)),
                       git=git(root, env, '--version').decode('utf-8').strip())
        runner = (root / 'verify.py').read_bytes()
        # Python source CRLF is equivalent to LF on Windows. Execute the exact
        # committed LF snapshot below, never a dirty edited runner.
        if entries.get('verify.py', (None, None))[1] not in (git_blob(runner), git_blob(runner.replace(b'\r\n', b'\n'))):
            raise ValueError('running verifier differs from committed source')
        receipt['verifier_blob'] = entries['verify.py'][1]
        with tempfile.TemporaryDirectory(prefix='agent-core-source-', dir=out) as work:
            src = Path(work) / 'source'
            src.mkdir()
            snapshot(root, env, commit, entries, src)
            verify_snapshot(src, entries)
            expected = {g: expected_ids(src, entries, g) for g in GROUPS}
            receipt['expected_ids_sha256'] = digest(json_bytes(expected))
            receipt['expected_counts'] = {g: len(v) for g, v in expected.items()}
            receipt['status'] = 'FAIL'

            def stage(name, command, cwd):
                tick = time.monotonic()
                done = subprocess.run(command, cwd=cwd, env=env, stdout=subprocess.PIPE,
                                      stderr=subprocess.STDOUT, check=False)
                log = out / (name + '.log')
                with log.open('xb') as handle:
                    handle.write(done.stdout)
                row = {'command': command, 'cwd': str(cwd), 'exit': done.returncode,
                       'elapsed_s': round(time.monotonic() - tick, 6), 'log': log.name,
                       'log_bytes': len(done.stdout), 'log_sha256': digest(done.stdout),
                       'status': 'PASS' if done.returncode == 0 else 'FAIL'}
                receipt['stages'][name] = row
                if digest(log.read_bytes()) != row['log_sha256']:
                    row['status'] = 'FAIL'
                verify_snapshot(src, entries)
                return row

            python = [sys.executable, '-I', '-B']
            validator = src / 'Specification/tools/validate_protocol.py'
            command = [*python, str(validator)]
            if args.integration or args.base_ref:
                spec_root = root / 'Specification'
                if not plain(spec_root, True):
                    raise ValueError('unsafe specification checkout')
                for name in ('SPECIFICATION.md', 'RETIRED_IDS.txt'):
                    path = spec_root / name
                    if not plain(path) or path.read_bytes() != (src / 'Specification' / name).read_bytes():
                        raise ValueError('integration inputs differ from pinned commit')
                if args.base_ref and exact_sha(git(root, env, 'rev-parse', '--verify', args.base_ref + '^{commit}')) != args.base_ref:
                    raise ValueError('baseline is not the exact commit identity')
                command += ['--integration', '--root', str(root / 'Specification')]
                if args.base_ref:
                    command += ['--base-ref', args.base_ref]
                receipt['baseline']['status'] = 'UNVERIFIED'
            row = stage('structure', command, src / 'Specification')
            if args.integration or args.base_ref:
                receipt['baseline']['status'] = row['status']
                # Preserve the validator's exact observed baseline in its log.
                receipt['baseline']['log_sha256'] = row['log_sha256']
            for group, ids in expected.items():
                plan = Path(work) / (group + '-expected.json')
                report = Path(work) / (group + '-result.json')
                plan.write_bytes(json_bytes(ids))
                row = stage(group, [*python, str(src / 'verify.py'), '--_suite', group,
                                    str(plan), str(report)], src)
                row['expected_ids'] = ids
                if not report.is_file():
                    row['status'] = 'FAIL'
                    row['reason'] = 'missing worker result'
                    continue
                try:
                    result = json.loads(report.read_bytes())
                    row['result'] = result
                    if not valid_result(result, ids):
                        row['status'] = 'FAIL'
                except (ValueError, TypeError, AttributeError):
                    row['status'] = 'FAIL'
                    row['reason'] = 'invalid worker result'
            if exact_sha(git(root, env, 'rev-parse', '--verify', 'HEAD^{commit}')) != commit:
                raise RuntimeError('HEAD changed during verification')
            if set(receipt['stages']) == {'structure', *GROUPS} and all(row['status'] == 'PASS' for row in receipt['stages'].values()):
                receipt['status'] = 'PASS'
    except (OSError, RuntimeError, ValueError, SyntaxError, UnicodeError, tarfile.TarError) as exc:
        receipt['reason'] = str(exc)
        if receipt['status'] != 'FAIL':
            receipt['status'] = 'BLOCKED'
    except KeyboardInterrupt:
        receipt['status'] = 'BLOCKED'
        receipt['reason'] = 'interrupted; no automatic retry or settlement claim'
    receipt['elapsed_s'] = round(time.monotonic() - start, 6)
    receipt['finished_utc'] = time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())
    data = json_bytes(receipt)
    with (out / 'receipt.json').open('xb') as handle:
        handle.write(data)
    if (out / 'receipt.json').read_bytes() != data:
        raise RuntimeError('receipt readback mismatch')
    print(f"{receipt['status']}: {receipt.get('commit', 'unverified source')}; evidence: {out}")
    print(f"receipt SHA-256: {digest(data)}")
    return 0 if receipt['status'] == 'PASS' else 1


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    root = Path(__file__).resolve().parent
    if len(argv) == 4 and argv[0] == '--_suite' and argv[1] in GROUPS:
        return suite_worker(root, argv[1], json.loads(Path(argv[2]).read_bytes()), Path(argv[3]))
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--commit', help='Require this exact full HEAD commit SHA')
    cli.add_argument('--base-ref', help='Run existing integration validator against this exact ancestor SHA')
    cli.add_argument('--integration', action='store_true', help='Require specification integration validation (ancestor or verified initial root)')
    cli.add_argument('--output', help='New evidence directory outside checkout; default: OS temporary directory retained after run')
    args = cli.parse_args(argv)
    if any(v is not None and not SHA.fullmatch(v) for v in (args.commit, args.base_ref)):
        cli.error('commit and baseline must be full lowercase SHA-1 commit identities')
    try:
        out = output_dir(args.output, root)
        return verify(root, args, out)
    except (OSError, RuntimeError, ValueError) as exc:
        print(f'BLOCKED: {exc}', file=sys.stderr)
        return 1


if __name__ == '__main__':
    sys.exit(main())
