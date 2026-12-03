"""Shared local test evidence primitives; no private export or deployment bindings."""
import ast
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import subprocess
import sys
import tempfile
from uuid import uuid4


def _digest(data):
    return hashlib.sha1(b'blob ' + str(len(data)).encode('ascii') + b'\0' + data).hexdigest()



_SUITE = '''import json, os, sys, unittest
sys.path.insert(0, os.getcwd())
expected, nonce = json.load(sys.stdin), sys.argv[1]
class Result(unittest.TextTestResult):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.started, self.passed = [], []
    def startTest(self, test):
        self.started.append(test.id())
        super().startTest(test)
    def addSuccess(self, test):
        self.passed.append(test.id())
        super().addSuccess(test)
def ids(suite):
    for item in suite:
        if isinstance(item, unittest.TestSuite):
            yield from ids(item)
        else:
            yield item.id()
suite = unittest.defaultTestLoader.discover('tests')
if sorted(ids(suite)) != expected:
    sys.exit(2)
r = unittest.TextTestRunner(verbosity=2, resultclass=Result).run(suite)
if not r.wasSuccessful():
    print('CORE_TEST_FAILED ' + nonce, flush=True)
    sys.exit(1)
if (r.testsRun != len(expected) or sorted(r.started) != expected or sorted(r.passed) != expected
        or r.skipped or r.expectedFailures or r.unexpectedSuccesses):
    sys.exit(2)
print('CORE_TEST_COMPLETE ' + nonce, flush=True)
'''


def _regular(path, directory=False):
    info = path.lstat()
    if (getattr(info, 'st_file_attributes', 0) & getattr(stat, 'FILE_ATTRIBUTE_REPARSE_POINT', 0)
            or not (stat.S_ISDIR(info.st_mode) if directory else stat.S_ISREG(info.st_mode))
            or not directory and info.st_nlink != 1):
        raise ValueError('nonregular preview entry')
    return info


def check_files(root, manifest):
    root = Path(root)
    _regular(root, True)
    expected = {}
    for entry in manifest['files']:
        path, sha, size = entry['path'], entry['blob'], entry['size']
        if (not isinstance(path, str) or not all(re.fullmatch(r'[A-Za-z0-9_.-]+', x) and x not in ('.', '..', '.git') for x in path.split('/'))
                or path in expected or not re.fullmatch(r'[a-f0-9]{40}', sha)
                or type(size) is not int or not 0 <= size <= 200_000):
            raise ValueError('invalid manifest entry')
        expected[path] = (sha, size)
    directories = {str(p).replace('\\', '/') for name in expected for p in Path(name).parents if str(p) != '.'}
    seen = set()
    for folder, dirs, files in os.walk(root, followlinks=False):
        for name in dirs:
            p = Path(folder) / name
            _regular(p, True)
            if p.relative_to(root).as_posix() not in directories:
                raise ValueError('unexpected preview directory')
        for name in files:
            p = Path(folder) / name
            info = _regular(p)
            rel = p.relative_to(root).as_posix()
            if rel not in expected or info.st_size != expected[rel][1] or _digest(p.read_bytes()) != expected[rel][0]:
                raise ValueError('preview file mismatch: ' + rel)
            seen.add(rel)
    if seen != set(expected):
        raise ValueError('missing preview files')
    return len(seen)


def expected_tests(root, count):
    ids = []
    for p in sorted((Path(root) / 'tests').glob('test_*.py')):
        for node in ast.parse(p.read_bytes()).body:
            if isinstance(node, ast.ClassDef):
                ids.extend(f'{p.stem}.{node.name}.{m.name}' for m in node.body
                           if isinstance(m, ast.FunctionDef) and m.name.startswith('test_'))
    if len(ids) != count or len(set(ids)) != count or not ids:
        raise ValueError('source test inventory mismatch')
    return sorted(ids)


def run_stage(root, args, log, *, input_data=None):
    # Trusted source only: this limits accidental environment/config inheritance,
    # not filesystem access or arbitrary network operations by candidate code.
    inherited = {'PATH', 'SYSTEMROOT', 'WINDIR', 'COMSPEC', 'PATHEXT', 'LANG', 'LC_ALL', 'LC_CTYPE'}
    env = {k: v for k, v in os.environ.items() if k.upper() in inherited}
    env.update(GIT_ALLOW_PROTOCOL='file', GIT_TERMINAL_PROMPT='0', GIT_NO_LAZY_FETCH='1',
               GIT_CONFIG_NOSYSTEM='1', GIT_CONFIG_GLOBAL=os.devnull)
    try:
        with tempfile.TemporaryDirectory(prefix='stage-', dir=Path(log).absolute().parent) as folder:
            profile = Path(folder)
            home = profile / 'home'
            home.mkdir()
            env.update(HOME=str(home), USERPROFILE=str(home))
            for key in ('APPDATA', 'LOCALAPPDATA', 'TEMP', 'TMP', 'TMPDIR', 'XDG_CONFIG_HOME',
                        'XDG_CACHE_HOME', 'XDG_DATA_HOME', 'XDG_STATE_HOME'):
                directory = profile / key
                directory.mkdir()
                env[key] = str(directory)
            with Path(log).open('xb') as out:
                input_options = {'stdin': subprocess.DEVNULL} if input_data is None else {'input': input_data}
                done = subprocess.run([sys.executable, '-I', '-B', *args], cwd=root, env=env,
                                      stdout=out, stderr=subprocess.STDOUT, timeout=180, check=False,
                                      **input_options)
            code = done.returncode
    except subprocess.TimeoutExpired:
        code = None
    digest = hashlib.sha256()
    with Path(log).open('rb') as handle:
        for chunk in iter(lambda: handle.read(65536), b''):
            digest.update(chunk)
    return dict(status='PASS' if code == 0 else 'FAIL' if code == 1 else 'UNVERIFIED', exit_code=code,
                log_sha256=digest.hexdigest())


def suite_args(nonce):
    return ['-c', _SUITE, nonce]


def check_command_length(args):
    # Windows CreateProcessW counts UTF-16 code units including terminating NUL.
    if os.name == 'nt':
        command = subprocess.list2cmdline([sys.executable, '-I', '-B', *args])
        if len(command.encode('utf-16-le')) // 2 + 1 > 32767:
            raise ValueError('WINDOWS_COMMAND_LINE_LIMIT')


def run_suite(root, expected, log, *, nonce=None):
    nonce = uuid4().hex if nonce is None else nonce
    if not isinstance(nonce, str) or not re.fullmatch(r'[a-f0-9]{32}', nonce):
        raise ValueError('invalid test attempt nonce')
    args = suite_args(nonce)
    check_command_length(args)
    # The validated inventory no longer contributes to the OS command line.
    report = run_stage(root, args, log, input_data=json.dumps(expected).encode('ascii'))
    with Path(log).open('rb') as handle:
        handle.seek(max(0, Path(log).stat().st_size - 256))
        tail = handle.read().splitlines()
    marker = tail[-1] if tail else b''
    expected_marker = {'PASS': 'CORE_TEST_COMPLETE ', 'FAIL': 'CORE_TEST_FAILED '}.get(report['status'])
    completed = expected_marker is not None and marker == (expected_marker + nonce).encode('ascii')
    if not completed:
        report['status'] = 'UNVERIFIED'
    report.update(completion_receipt=completed, expected_tests=len(expected))
    return report
