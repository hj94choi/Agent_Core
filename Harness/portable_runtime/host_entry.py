"""Private host entry point: local grant records plus explicit GitHub GET observations.

The operator must protect the host directory and interpreter/CLI installations from
candidate code and agents. File ownership/ACL trust is an external prerequisite.
No grant writer, token reader, fetch, arbitrary dispatch or automatic recovery.
"""
import argparse
from dataclasses import asdict
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import time

from context_plan import Profile, Source, discover
from git_context import Approval, Binding, ReadBlocked, ReadRequest, _Git, _binding, read_context
from harness.context import select
from harness.policy import safe_path, valid_id
from regression import File, Permit, Plan, _valid
from coordination import RecoveryObservation, _controller, _plain, recover_recorded, run_coordinated


def _require(ok, reason):
    if not ok:
        raise ReadBlocked(reason)


def _unique(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError('duplicate key')
        result[key] = value
    return result


def _load(path):
    _plain(path)
    with path.open('rb') as stream:
        raw = stream.read(262145)
    _require(len(raw) <= 262144, 'RECORD_SIZE_LIMIT')
    return json.loads(raw, object_pairs_hook=_unique)


def _keys(value, names):
    _require(isinstance(value, dict) and set(value) == set(names.split()), 'INVALID_RECORD')
    return value


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(',', ':'),
                                     ensure_ascii=True, allow_nan=False).encode('ascii')).hexdigest()


def policy_receipt(binding, document, policy):
    return dict(binding=asdict(binding), path=document.source.path, blob=document.blob,
                version=policy.version, rule_ids=[rule_id for rule_id, _ in policy.sections],
                sections_sha256=digest(policy.sections))


def _exe(value):
    _require(isinstance(value, str) and Path(value).is_absolute() and Path(value).is_file()
             and (os.name != 'nt' or Path(value).suffix.lower() == '.exe'), 'EXECUTABLE_UNAVAILABLE')
    return value


def _remote(binding):
    _require(_binding(binding), 'INVALID_SOURCE_BINDING')
    match = re.fullmatch(r'https://github\.com/([A-Za-z0-9-]{1,39})/([A-Za-z0-9_.-]{1,100})', binding.origin)
    _require(match is not None, 'UNSUPPORTED_REMOTE')
    owner, repo = match.groups()
    repo = repo.removesuffix('.git')
    _require(repo not in ('', '.', '..'), 'UNSUPPORTED_REMOTE')
    branch = binding.ref.removeprefix('refs/remotes/origin/') if binding.ref.startswith('refs/remotes/origin/') else binding.ref.removeprefix('refs/heads/')
    _require(all(p not in ('', '.', '..') for p in branch.split('/')), 'INVALID_REMOTE_REF')
    return owner + '/' + repo, branch


class GitHub:
    """Existing gh login only; fixed read-only endpoints, no token arguments or output."""
    def __init__(self, executable, cwd):
        self.executable = _exe(executable)
        self.cwd = cwd

    def get(self, endpoint):
        allowed = {'PATH', 'SYSTEMROOT', 'WINDIR', 'COMSPEC', 'PATHEXT', 'HOME', 'USERPROFILE',
                   'APPDATA', 'LOCALAPPDATA', 'XDG_CONFIG_HOME', 'LANG', 'LC_ALL', 'LC_CTYPE'}
        env = {k: v for k, v in os.environ.items() if k.upper() in allowed}
        env.update(GH_PROMPT_DISABLED='1', GH_NO_UPDATE_NOTIFIER='1', GH_HOST='github.com')
        try:
            result = subprocess.run([self.executable, 'api', '--hostname', 'github.com', '--method', 'GET', endpoint],
                                    cwd=self.cwd, env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                    stderr=subprocess.DEVNULL, timeout=20, check=False)
            _require(result.returncode == 0 and len(result.stdout) <= 262144, 'REMOTE_OBSERVATION_UNAVAILABLE')
            return json.loads(result.stdout, object_pairs_hook=_unique)
        except (OSError, ValueError, subprocess.SubprocessError):
            raise ReadBlocked('REMOTE_OBSERVATION_UNAVAILABLE') from None

    def verify_repository(self, binding, repository_id=None):
        name, branch = _remote(binding)
        repo = self.get('repos/' + name)
        _require(isinstance(repo, dict) and repo.get('full_name') == name
                 and isinstance(repo.get('permissions'), dict) and repo['permissions'].get('pull') is True,
                 'REMOTE_REPOSITORY_OR_PERMISSION_MISMATCH')
        if repository_id is not None:
            _require(type(repository_id) is int and repository_id > 0
                     and type(repo.get('id')) is int and repo['id'] == repository_id,
                     'REMOTE_REPOSITORY_ID_MISMATCH')
        return name, branch

    def verify(self, binding, repository_id=None):
        name, branch = (self.verify_repository(binding) if repository_id is None
                        else self.verify_repository(binding, repository_id))
        ref = self.get('repos/' + name + '/git/ref/heads/' + branch)
        _require(isinstance(ref, dict) and ref.get('ref') == 'refs/heads/' + branch
                 and isinstance(ref.get('object'), dict) and ref['object'].get('type') == 'commit'
                 and ref['object'].get('sha') == binding.revision, 'REMOTE_REF_CHANGED')



class Host:
    """Trust local operator-protected records, not the request or model as authority."""
    def __init__(self, directory):
        self.root = Path(directory).absolute()
        _plain(self.root, True)
        self.root = self.root.resolve(strict=True)
        self.config = _keys(_load(self.root / 'host.json'), 'host_id git gh journal canonical')
        _require(valid_id(self.config['host_id']), 'INVALID_HOST')
        self.canonical = _keys(self.config['canonical'], 'alias root origin ref path')
        configured = Binding(self.canonical['alias'], self.canonical['root'], self.canonical['origin'],
                             self.canonical['ref'], '0' * 40)
        _remote(configured)
        _require(safe_path(self.canonical['path']), 'INVALID_CANONICAL_PATH')
        self.git = _exe(self.config['git'])
        journal = self.config['journal']
        _require(isinstance(journal, str) and Path(journal).is_absolute(), 'INVALID_JOURNAL')
        self.journal = Path(journal).resolve(strict=True)
        _plain(self.journal, True)
        _require(not self.journal.is_relative_to(self.root) and not self.root.is_relative_to(self.journal), 'HOST_JOURNAL_OVERLAP')
        self.remote = GitHub(self.config['gh'], self.root)
        self.config_digest = digest(self.config)

    def grant(self, action, request):
        _require(digest(_load(self.root / 'host.json')) == self.config_digest, 'HOST_CONFIG_CHANGED')
        record = _keys(_load(self.root / 'grant.json'), 'grant_id host_id action request_sha256 active expires_at')
        _require(valid_id(record['grant_id']) and record['host_id'] == self.config['host_id']
                 and record['action'] == action and record['request_sha256'] == digest(request)
                 and record['active'] is True and type(record['expires_at']) is int
                 and time.time() < record['expires_at'], 'HOST_GRANT_DENIED')
        return record

    def scope(self, bindings):
        for b in bindings:
            _remote(b)
            root = Path(b.root).resolve(strict=True)
            _require(not self.root.is_relative_to(root) and not root.is_relative_to(self.root)
                     and not self.journal.is_relative_to(root) and not root.is_relative_to(self.journal), 'HOST_SOURCE_OVERLAP')

    def observed(self, action, request, initial):
        _require(self.grant(action, request) == initial, 'HOST_GRANT_CHANGED')

    def freshness(self, bindings):
        for b in bindings:
            self.remote.verify(b)

    def canonical_source(self, binding, path):
        _require(_binding(binding) and safe_path(path)
                 and dict(alias=binding.alias, root=binding.root, origin=binding.origin,
                          ref=binding.ref, path=path) == self.canonical, 'CANONICAL_SOURCE_MISMATCH')

    def execution_policy(self, request, plan, initial):
        """Verify the exact approved code-task policy at a current designated ref."""
        self.observed('run', request, initial)
        expected = _keys(request['policy'], 'binding path blob version rule_ids sections_sha256')
        binding = Binding(**expected['binding'])
        self.canonical_source(binding, expected['path'])
        _require(plan.policy_sha256 == digest(expected), 'POLICY_PLAN_MISMATCH')
        self.scope((binding,))
        self.freshness((binding,))
        self.observed('run', request, initial)
        reader = _Git(self.git)
        identity = reader.identity(binding)
        doc = reader.blob(identity[0], binding, Source(binding.alias, expected['path'], 'canonical_policy'))
        policy = select(doc.content, doc.blob, 'code')
        actual = policy_receipt(binding, doc, policy)
        _require(actual == expected, 'POLICY_EVIDENCE_MISMATCH')
        self.freshness((binding,))
        _require(reader.identity(binding) == identity, 'CANONICAL_IDENTITY_CHANGED')
        self.observed('run', request, initial)

    def read_documents(self, request):
        initial = self.grant('read', request)
        _keys(request, 'profile kind task_id bindings allowed_sources target user_context')
        p = _keys(request['profile'], 'canonical standards_repo standards_prefix projects private_context')
        profile = Profile(tuple(p['canonical']), p['standards_repo'], p['standards_prefix'],
                          tuple((alias, tuple(paths)) for alias, paths in p['projects']),
                          None if p['private_context'] is None else tuple(p['private_context']))
        bindings = tuple(Binding(**row) for row in request['bindings'])
        allowed = tuple(tuple(row) for row in request['allowed_sources'])
        sources = discover(profile, request['kind'], allowed_sources=allowed, target=request['target'], user_context=request['user_context'])
        expected = ReadRequest(request['task_id'], request['kind'], request['target'], sources, bindings, request['user_context'])
        _require(valid_id(expected.task_id) and 0 < len(bindings) <= 64 and len(bindings) == len({s.repository for s in sources})
                 and {b.alias for b in bindings} == {s.repository for s in sources}, 'BINDING_SCOPE_MISMATCH')
        canonical = next(b for b in bindings if b.alias == profile.canonical[0])
        self.canonical_source(canonical, profile.canonical[1])
        self.scope(bindings)
        self.freshness(bindings)

        def authorize(observed):
            self.observed('read', request, initial)
            _require(observed == expected, 'REQUEST_CHANGED')
            return Approval(expected, initial['grant_id'], True)

        docs = read_context(profile, request['kind'], task_id=request['task_id'], bindings=bindings,
                            allowed_sources=allowed, authorize=authorize, git=self.git,
                            target=request['target'], user_context=request['user_context'])
        policy = select(docs[0].content, docs[0].blob, request['kind'], user_context=request['user_context'])
        self.freshness(bindings)
        self.observed('read', request, initial)
        return docs, policy

    def read(self, request):
        docs, policy = self.read_documents(request)
        # CLI returns identities only; no private document content goes to stdout.
        result = dict(status='PASS', observation='REMOTE_REF_BEFORE_AND_AFTER',
                      policy_version=policy.version, rule_ids=[rule_id for rule_id, _ in policy.sections],
                      documents=[dict(source=asdict(d.source), revision=d.revision, blob=d.blob, sha256=d.sha256) for d in docs])
        if request['kind'] == 'code' and request['user_context'] is False:
            binding = next(Binding(**row) for row in request['bindings'] if row['alias'] == docs[0].source.repository)
            receipt = policy_receipt(binding, docs[0], policy)
            result.update(policy_receipt=receipt, policy_sha256=digest(receipt))
        return result

    def feedback(self, request):
        """Observe a scoped feedback plan; never issue an execution grant."""
        from harness.ownership import Claim, Ledger, _scope, _rows, _expected, _host_cli, _local_token_gate, resume_feedback_checkpoint
        from harness.orchestration import _ids
        initial = self.grant('feedback', request)
        fields = 'context ownership untouched capabilities stop'
        _keys(request, fields + ' host_context' if 'host_context' in request else fields)
        context = _keys(request['context'], 'repository repository_id issue_number issue_id '
                        'target_repository target_repository_id target_branch state_commit '
                        'state_sha256 expected_ledger')
        owner = _keys(request['ownership'], 'generation claims')
        ledger = Ledger(owner['generation'], tuple(
            Claim(_scope(row['scope']), row['executor'], row['token'], row['generation'])
            for row in (_keys(item, 'scope executor token generation') for item in _rows(owner['claims']))))
        _expected(ledger, context['expected_ledger'])
        untouched, capabilities = _rows(request['untouched']), _rows(request['capabilities'])
        _require(_ids(untouched) and _ids(capabilities) and type(request['stop']) is bool,
                 'INVALID_FEEDBACK_OBSERVATION')
        host_context = _host_cli(json.dumps(request['host_context'])) if 'host_context' in request else None
        if host_context is not None:
            _require(host_context.host_id == self.config['host_id'], 'HOST_ID_MISMATCH')
            _require(_local_token_gate(host_context) is None, 'HOST_TOKEN_UNVERIFIED_OR_MISMATCH')
        authority_lost = False

        def current():
            nonlocal authority_lost
            _require(not authority_lost, 'FEEDBACK_AUTHORITY_LOST')
            try:
                self.observed('feedback', request, initial)
                _require(_local_token_gate(host_context) is None, 'HOST_TOKEN_UNVERIFIED_OR_MISMATCH')
            except (ReadBlocked, OSError, ValueError, TypeError, KeyError, AttributeError, RecursionError):
                authority_lost = True
                raise

        def get(endpoint):
            current()
            try:
                return self.remote.get(endpoint)
            finally:
                current()

        result = resume_feedback_checkpoint(get, ledger, **context, capabilities=capabilities,
                                            untouched=untouched, stop=request['stop'], host_context=host_context)
        current()
        # Never return private comment bodies, evidence refs, scope paths or grants.
        return dict(status='PASS' if result.intake_current else 'UNVERIFIED',
                    scope='FEEDBACK_PLANNING_ONLY', authority='UNVERIFIED', dispatch='NOT_RUN',
                    task_id=result.continuation.task_id, reason=result.continuation.reason,
                    intake_current=result.intake_current, review_current=result.review_current,
                    pending=len(result.pending), missing=len(result.missing),
                    stale=len(result.stale_tasks))

    def plan(self, raw):
        raw = dict(_keys(raw, 'task_id attempt_id host_id source files tests python policy_sha256'))
        raw['source'] = Binding(**raw['source'])
        raw['files'] = tuple(File(**row) for row in raw['files'])
        raw['tests'] = tuple(raw['tests'])
        plan = Plan(**raw)
        _require(_valid(plan) and plan.policy_sha256 is not None and plan.host_id == self.config['host_id'], 'INVALID_HOST_PLAN')
        self.scope((plan.source,))
        return plan

    def run(self, request, *, observe_selection=None):
        initial = self.grant('run', request)
        selected = 'selection' in request
        _keys(request, 'plan policy selection' if selected else 'plan policy')
        # An ordinary bounded run is not a selected-task or cross-host execution.
        # Selected work cannot silently fall back to the ordinary route.
        _require(callable(observe_selection) if selected else observe_selection is None,
                 'SELECTION_OBSERVER_REQUIRED_OR_UNEXPECTED')
        if selected:
            from harness.ownership import _scope, _scope_ok, require_selected_scope
            selection = _keys(request['selection'], 'mode scope source_repository_id '
                              'canonical_repository_id snapshot_sha256')
            _require(selection['mode'] == 'LOCAL_JOURNAL', 'SHARED_EXECUTION_UNAVAILABLE')
            _require(all(type(selection[k]) is int and selection[k] > 0
                         for k in ('source_repository_id', 'canonical_repository_id')),
                     'INVALID_SELECTION_IDENTITY')
            requested = _scope(selection['scope'])
            _require(_scope_ok(requested), 'INVALID_SELECTION_SCOPE')
        plan = self.plan(request['plan'])
        if selected:
            name, _ = _remote(plan.source)
            _require(requested.task_id == plan.task_id and requested.target == name.split('/')[1]
                     and requested.source_sha == plan.source.revision
                     and set(requested.paths) == {f.path for f in plan.files},
                     'SELECTION_PLAN_SCOPE_MISMATCH')
        self.execution_policy(request, plan, initial)
        self.freshness((plan.source,))

        def selection_current(p):
            if not selected:
                return
            self.observed('run', request, initial)
            canonical = Binding(**request['policy']['binding'])
            self.remote.verify_repository(p.source, selection['source_repository_id'])
            self.remote.verify_repository(canonical, selection['canonical_repository_id'])
            try:
                # Trusted in-process caller freshly observes state; the request
                # itself is neither current state nor execution authority.
                state = _keys(observe_selection(p), 'snapshot host_context capabilities stop')
                require_selected_scope(state['snapshot'], selection['snapshot_sha256'],
                                       requested=requested, host_id=p.host_id,
                                       host_context=state['host_context'],
                                       capabilities=state['capabilities'], stop=state['stop'])
            except Exception:
                raise ReadBlocked('CURRENT_SELECTION_UNVERIFIED') from None
            self.remote.verify(p.source, selection['source_repository_id'])
            self.remote.verify(canonical, selection['canonical_repository_id'])
            self.observed('run', request, initial)

        selection_current(plan)

        def authorize(observed):
            self.observed('run', request, initial)
            _require(observed == plan, 'REQUEST_CHANGED')
            return Permit(plan, initial['grant_id'], True)

        def current(p):
            self.freshness((p.source,))
            self.execution_policy(request, p, initial)

        def before_dispatch(p):
            current(p)
            selection_current(p)

        def settled(p, report):
            current(p)
            # Never release a completed dispatch based on a planning observation.
            return report.get('execution') == 'NOT_RUN'

        return run_coordinated(plan, authorize=authorize, git=self.git, journal=self.journal, settled=settled,
                               before_dispatch=before_dispatch)

    def recover(self, request):
        initial = self.grant('recover', request)
        _keys(request, 'plan observation')
        plan = self.plan(request['plan'])
        expected = _keys(request['observation'], 'claim_id plan_sha256 terminal_sha256 state host_id')
        reader = _Git(self.git)
        identity = reader.identity(plan.source, require_current_ref=False)
        self.remote.verify_repository(plan.source)

        def observe(current):
            self.observed('recover', request, initial)
            # New dispatch requires current refs. Recovery binds the historical
            # revision to existing terminal evidence and current pull permission.
            self.remote.verify_repository(plan.source)
            _require(reader.identity(plan.source, require_current_ref=False) == identity,
                     'SOURCE_IDENTITY_CHANGED')
            evidence = _keys(_load(self.root / 'settlement.json'), 'observation settled grant_id')
            _require(asdict(current) == expected and evidence == dict(observation=expected, settled=True,
                     grant_id=initial['grant_id']) and evidence['settled'] is True, 'SETTLEMENT_NOT_ESTABLISHED')
            self.observed('recover', request, initial)
            return RecoveryObservation(current, initial['grant_id'], True, True)

        # Independent authority writers must share this stable host lock.
        # Lock order: journal controller, then host; never reverse it.
        return recover_recorded(plan, journal=self.journal, observe=observe,
                                finalize=lambda: _controller(self.root))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=('read', 'run', 'recover', 'feedback'))
    parser.add_argument('--host', type=Path, required=True)
    parser.add_argument('--request', type=Path, required=True)
    args = parser.parse_args()
    try:
        host = Host(args.host)
        request = _load(args.request)
        result = getattr(host, args.action)(request)
    except (ReadBlocked, OSError, ValueError, TypeError, KeyError, RecursionError):
        # Do not echo request contents, local paths, credentials or raw gh errors.
        print(json.dumps(dict(status='BLOCKED', reason='HOST_REQUEST_BLOCKED')))
        return 2
    print(json.dumps(result, sort_keys=True))
    return 0 if result.get('status') == 'PASS' or result.get('coordination') == 'RELEASED' and args.action == 'recover' else 1


if __name__ == '__main__':
    raise SystemExit(main())
