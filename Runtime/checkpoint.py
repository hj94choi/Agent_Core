"""Optional, bounded checkpoint pilot. Caller supplies authority and storage boundary."""
from __future__ import annotations

import copy
import hashlib
import json
import os
import re
import stat
import tempfile
from datetime import datetime, timezone
from pathlib import Path

LIMIT = 1024 * 1024
TASK_LIMIT = 16 * 1024
STATES = {'PLANNED', 'IN_PROGRESS', 'VERIFY_PENDING', 'WAITING_OWNER', 'BLOCKED', 'COMPLETE', 'ACCEPTED'}
TERMINAL = {'COMPLETE', 'ACCEPTED'}

class Conflict(ValueError):
    pass


def require(condition, message):
    if not condition:
        raise ValueError(message)


def ident(value):
    return isinstance(value, str) and re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.-]{0,95}', value) is not None and value not in {'.', '..'}


def digest_ok(value):
    return isinstance(value, str) and re.fullmatch(r'[a-f0-9]{64}', value) is not None


def raw(value):
    return (json.dumps(value, sort_keys=True, ensure_ascii=True, separators=(',', ':'), allow_nan=False) + '\n').encode('ascii')


def digest(value):
    return hashlib.sha256(raw(value)).hexdigest()


def decode(data):
    require(isinstance(data, bytes) and 0 < len(data) <= LIMIT, 'invalid size')
    def pairs(items):
        out = {}
        for k, v in items:
            require(k not in out, 'duplicate key')
            out[k] = v
        return out
    obj = json.loads(data.decode('utf-8'), object_pairs_hook=pairs, parse_constant=lambda _: (_ for _ in ()).throw(ValueError('invalid constant')))
    require(raw(obj) == data, 'noncanonical state')
    return obj


def timestamp(value):
    require(isinstance(value, str) and value.endswith('Z'), 'UTC timestamp required')
    return datetime.fromisoformat(value[:-1] + '+00:00')


def number(v):
    return type(v) is int and v >= 0


def fields(value, keys):
    return isinstance(value, dict) and set(value) == set(keys.split())


def strings(value):
    return isinstance(value, list) and all(isinstance(x, str) and 0 < len(x) <= 2048 for x in value)


def validate_task(t, mode):
    require(fields(t, 'objective scope authority_ref source host_requirements status completed pending evidence_refs attempt next_action command_refs updated_at accepted protected retained revision sequence previous_digest'), 'task fields')
    require(all(isinstance(t[k], str) and 0 < len(t[k]) <= 2048 for k in ('objective', 'authority_ref', 'next_action')), 'task text')
    require(fields(t['scope'], 'allowed excluded') and all(strings(v) for v in t['scope'].values()), 'scope')
    require(fields(t['source'], 'mode identity standards_digest') and t['source']['mode'] == mode and digest_ok(t['source']['standards_digest']), 'source mode')
    require(isinstance(t['source']['identity'], str) and re.fullmatch(r'[a-f0-9]{40}|[a-f0-9]{64}', t['source']['identity']), 'source identity')
    require(all(strings(t[k]) for k in ('host_requirements','completed','pending','evidence_refs','command_refs')), 'list fields')
    require(t['status'] in STATES and number(t['revision']) and t['revision'] > 0 and number(t['sequence']) and t['sequence'] > 0, 'task status')
    require(t['previous_digest'] is None or digest_ok(t['previous_digest']), 'previous digest')
    require(type(t['protected']) is bool and type(t['retained']) is bool, 'retention flags')
    timestamp(t['updated_at'])
    a = t['attempt']
    if a is not None:
        require(fields(a, 'id state operation_digest expected_effect observed_effect_ref') and ident(a['id']) and digest_ok(a['operation_digest']), 'attempt identity')
        require(a['state'] in {'PENDING','UNKNOWN','SETTLED'} and isinstance(a['expected_effect'], str) and bool(a['expected_effect']), 'attempt state')
        require((a['state'] == 'SETTLED' and isinstance(a['observed_effect_ref'], str) and bool(a['observed_effect_ref'])) or (a['state'] != 'SETTLED' and a['observed_effect_ref'] is None), 'attempt evidence')
    if t['status'] in TERMINAL:
        require(not t['pending'] and (a is None or a['state'] == 'SETTLED'), 'unsettled completion')
    acc = t['accepted']
    if acc is not None:
        require(fields(acc, 'sequence source scope approval_ref') and number(acc['sequence']) and 0 < acc['sequence'] <= t['sequence'] and acc['source'] == t['source'] and acc['scope'] == t['scope'] and isinstance(acc['approval_ref'], str) and bool(acc['approval_ref']), 'acceptance binding')
    require((t['status'] == 'ACCEPTED') == (acc is not None), 'acceptance state')
    require(len(raw(t)) <= TASK_LIMIT, 'oversized task')


def empty(domain, mode):
    require(ident(domain) and mode in {'git','local'}, 'domain')
    return dict(schema=1, domain=domain, mode=mode, generation=0, last_sequence=0, active=None, projects={}, last_operation=None)


def pointer(project, task, record):
    return dict(project_id=project, task_id=task, sequence=record['sequence'], digest=digest(record))


def validate(s):
    require(fields(s, 'schema domain mode generation last_sequence active projects last_operation') and type(s['schema']) is int and s['schema'] == 1, 'schema')
    require(ident(s['domain']) and s['mode'] in {'git','local'} and number(s['generation']) and number(s['last_sequence']) and s['generation'] >= s['last_sequence'], 'state identity')
    require(isinstance(s['projects'], dict) and len(raw(s)) <= LIMIT, 'projects')
    seen = set()
    for p, project in s['projects'].items():
        require(ident(p) and (s['mode'] != 'git' or p.isascii() and p.isdecimal() and p[0]!='0'), 'project identity')
        require(fields(project, 'revision selected tasks history') and number(project['revision']) and isinstance(project['tasks'], dict) and project['tasks'] and isinstance(project['history'],dict), 'project record')
        require(project['selected'] is None or project['selected'] in project['tasks'], 'selected task')
        history=project['history']
        for seq, item in history.items():
            require(fields(item,'task_id record') and ident(item['task_id']) and item['task_id'] in project['tasks'], 'history entry')
            h=item['record']; validate_task(h,s['mode'])
            require(seq==str(h['sequence']) and h['sequence']<=s['last_sequence'] and h['sequence'] not in seen and h['revision']<=project['revision'], 'history sequence conflict')
            seen.add(h['sequence'])
        for task, t in project['tasks'].items():
            require(ident(task), 'task identity')
            validate_task(t, s['mode'])
            require(t['sequence'] <= s['last_sequence'] and t['sequence'] not in seen and t['revision'] <= project['revision'], 'sequence conflict')
            seen.add(t['sequence'])
            chain=sorted([item['record'] for item in history.values() if item['task_id']==task]+[t],key=lambda x:x['sequence'])
            require(chain[-1] is t and chain[0]['previous_digest'] is None and all(y['previous_digest']==digest(x) and y['revision']>x['revision'] for x,y in zip(chain,chain[1:])), 'history chain mismatch')
    a = s['active']
    if a is not None:
        require(fields(a, 'project_id task_id sequence digest'), 'active shape')
        p = s['projects'].get(a['project_id'], {})
        t = p.get('tasks', {}).get(a['task_id'])
        require(t is not None and p['selected'] == a['task_id'] and a == pointer(a['project_id'], a['task_id'], t), 'active pointer mismatch')
    require(len(seen)==s['last_sequence'], 'incomplete sequence history')
    op = s['last_operation']
    require((s['generation'] == 0 and op is None) or (fields(op, 'id input_digest') and ident(op['id']) and digest_ok(op['input_digest'])), 'operation binding')
    return s


def get_task(s, p, t):
    return s['projects'].get(p, {}).get('tasks', {}).get(t)


def transition(s, expected_generation, operation_id, action, *, expected_record=None, **args):
    """Pure transaction. No access or write authority is inferred from state."""
    validate(s)
    require(ident(operation_id) and action in {'save','select','accept'}, 'operation')
    request = digest([expected_generation, action, expected_record, args])
    if s['last_operation'] and s['last_operation']['id'] == operation_id:
        if s['last_operation']['input_digest'] == request:
            return s
        raise Conflict('operation ID reused with different inputs')
    if expected_generation != s['generation']:
        raise Conflict('generation changed; reconcile before retry')
    p, t = args['project_id'], args['task_id']
    require(ident(p) and ident(t), 'identity')
    old = get_task(s, p, t)
    if (digest(old) if old is not None else None) != expected_record:
        raise Conflict('record changed')
    n = copy.deepcopy(s)
    if action == 'select':
        require(args.get('explicit') is True and old is not None, 'explicit selection required')
        n['projects'][p]['selected'] = t
        n['active'] = pointer(p, t, old)
    else:
        if action == 'accept':
            require(old is not None and old['status'] == 'COMPLETE' and args.get('sequence') == old['sequence'] and args.get('source') == old['source'] and args.get('scope') == old['scope'] and isinstance(args.get('approval_ref'), str) and bool(args['approval_ref']), 'accept exact complete task')
            new = copy.deepcopy(old)
            new.update(status='ACCEPTED', accepted=dict(sequence=old['sequence'], source=old['source'], scope=old['scope'], approval_ref=args['approval_ref']), updated_at=args['updated_at'])
        else:
            new = copy.deepcopy(args['record'])
            if old is None and new.get('attempt') is not None:
                require(new['attempt']['state']=='PENDING','new attempt must be pending')
            require(new.get('status') != 'ACCEPTED' and new.get('accepted') is None, 'use accept operation')
            if old is not None:
                require(old['status'] not in TERMINAL, 'terminal task; new objective requires new task')
                require(old['scope'] == new['scope'] and old['authority_ref'] == new['authority_ref'] and old['objective']==new['objective'], 'scope or authority changed; separate authorized task required')
                prior = old['attempt']
                if prior and prior['state'] != 'SETTLED':
                    curr = new['attempt']
                    require(curr is not None and all(curr[k] == prior[k] for k in ('id','operation_digest','expected_effect')) and old['source']==new['source'], 'unsettled attempt cannot be replaced')
                    require(prior['state']!='UNKNOWN' or curr['state'] in {'UNKNOWN','SETTLED'},'attempt cannot return to pending')
                elif prior and new['attempt'] is not None and new['attempt']['id']==prior['id']:
                    require(new['attempt']==prior,'settled attempt cannot be reopened')
                if new['attempt'] is not None and (prior is None or new['attempt']['id']!=prior['id']):
                    used={x['record']['attempt']['id'] for x in n['projects'][p]['history'].values() if x['task_id']==t and x['record']['attempt'] is not None}
                    require(new['attempt']['id'] not in used and new['attempt']['state']=='PENDING','attempt ID cannot be reused')
                require(not old['protected'] or new['protected'], 'protected flag cannot be cleared')
                require(not old['retained'] or new['retained'], 'retention flag cannot be cleared')
        project = n['projects'].setdefault(p, dict(revision=0, selected=None, tasks={}, history={}))
        new.update(revision=project['revision']+1, sequence=n['last_sequence']+1, previous_digest=digest(old) if old is not None else None)
        validate_task(new, n['mode'])
        if old is not None and action == 'save' and all(new[k] == old[k] for k in new if k not in {'revision','sequence','previous_digest','updated_at'}):
            return s
        if old is not None:
            project['history'][str(old['sequence'])]={'task_id':t,'record':old}
        project['revision'] += 1
        project['tasks'][t] = new
        n['last_sequence'] += 1
        if n['active'] and (n['active']['project_id'],n['active']['task_id']) == (p,t):
            n['active'] = pointer(p,t,new)
    if n == s:
        return s
    n['generation'] += 1
    n['last_operation'] = dict(id=operation_id,input_digest=request)
    return validate(n)


def resolve(s, *, explicit=None, session=None, sequence=None):
    validate(s)
    if sequence is not None:
        require(number(sequence) and sequence>0,'invalid sequence')
        scope = explicit or session
        task = scope[1] if scope else None
        for p,project in s['projects'].items():
            if scope and scope[0] != p:
                continue
            item=project['history'].get(str(sequence))
            if item and (task is None or item['task_id'] == task):
                t,r=item['task_id'],item['record']
                return {'status':'HISTORICAL_REFERENCE','pointer':pointer(p,t,r),'record':r}
            for t,r in project['tasks'].items():
                if r['sequence']==sequence and (task is None or t == task):
                    return {'status':'HISTORICAL_REFERENCE','pointer':pointer(p,t,r),'record':r}
        return {'status':'BLOCKED','reason':'UNKNOWN_SEQUENCE'}
    choice = explicit or session
    if choice is None and s['active']:
        choice = (s['active']['project_id'],s['active']['task_id'])
    if choice is None:
        return {'status':'BLOCKED','reason':'NO_ACTIVE_TASK'}
    p,t = choice
    if t is None:
        project = s['projects'].get(p,{})
        selected = project.get('selected')
        candidates = [k for k,v in project.get('tasks',{}).items() if v['status'] not in TERMINAL]
        # A completed selection must not mask the only unfinished task.
        # Multiple unfinished tasks remain ambiguous; do not pick by timestamp.
        t = selected if selected in candidates else (candidates[0] if len(candidates)==1 else None)
    record = get_task(s,p,t)
    if record is None:
        return {'status':'BLOCKED','reason':'AMBIGUOUS_OR_MISSING_TASK'}
    return {'status':'SELECTED','pointer':pointer(p,t,record),'record':record}


def reconcile(record, observation, now):
    """Selection never authorizes execution. Facts must be supplied by eligible caller."""
    if record['attempt'] and record['attempt']['state'] != 'SETTLED':
        return 'RECONCILE_REQUIRED'
    if not isinstance(observation,dict) or not all(observation.get(k) is True for k in ('authority_verified','host_verified','effects_verified','evidence_applicable')) or observation.get('source') != record['source']:
        return 'BLOCKED'
    age = (timestamp(now)-timestamp(record['updated_at'])).total_seconds()
    if age < 0 or (age >= 7*86400 and observation.get('freshness_verified') is not True):
        return 'STALE'
    return 'COMPLETE' if record['status'] in TERMINAL else 'WAITING_OWNER' if record['status']=='WAITING_OWNER' else 'BLOCKED' if record['status']=='BLOCKED' else 'READY'


def plan_prune(s, now):
    """Dry-run; only review suggestions, never deletes even unreferenced records."""
    validate(s)
    out = []
    for p, project in s['projects'].items():
        for item in project['history'].values():
            t,record=item['task_id'],item['record']
            age=(timestamp(now)-timestamp(record['updated_at'])).days
            head=project['tasks'][t]
            if head['status']=='ACCEPTED' and age>=30 and record['status']=='COMPLETE' and not (record['protected'] or record['retained'] or record['attempt'] or record['evidence_refs'] or head['accepted']['sequence']==record['sequence']):
                out.append({'project_id':p,'task_id':t,'sequence':record['sequence'],'disposition':'REVIEW_ONLY','reason':'superseded completed summary; verify references and explicit authority'})
        for t, record in project['tasks'].items():
            age = (timestamp(now)-timestamp(record['updated_at'])).days
            keep = (s['active'] == pointer(p,t,record) or project['selected']==t or record['protected'] or record['retained'] or record['accepted'] is not None or record['attempt'] is not None or bool(record['evidence_refs']))
            if not keep and record['status']=='COMPLETE' and age>=90:
                out.append({'project_id':p,'task_id':t,'sequence':record['sequence'],'disposition':'REVIEW_ONLY','reason':'older completed summary; verify references and explicit authority'})
    return out


def checked_dir(root):
    root = Path(root)
    require(root.is_absolute() and root.is_dir() and root.resolve()==root, 'verified absolute directory required')
    for part in (root,*root.parents):
        info=part.lstat()
        require(stat.S_ISDIR(info.st_mode) and not getattr(info,'st_file_attributes',0)&0x400, 'linked directory')
    return root


class LocalStore:
    """Cooperating writers only; crash-held lock intentionally requires reconciliation."""
    def __init__(self, root, domain, mode):
        self.root=checked_dir(root)
        if os.name=='posix':
            require(self.root.stat().st_uid==os.geteuid() and self.root.stat().st_mode & 0o022==0, 'state directory ownership or permissions')
        self.domain=domain
        self.mode=mode
        self.path=self.root/'state.json'
        self.lock=self.root/'state.lock'
    def _write_preflight(self):
        require(os.name=='posix','Windows state-write adapter has not been verified in this pilot')
    def _verify_state_file(self, path, info):
        # Existing POSIX ownership checks remain in load(); explicit adapters may add checks.
        pass
    def _retain_uncertain_lock(self):
        return False
    def load(self):
        try:
            info=self.path.lstat()
        except FileNotFoundError:
            return empty(self.domain,self.mode)
        require(stat.S_ISREG(info.st_mode) and not getattr(info,'st_file_attributes',0)&0x400 and info.st_size<=LIMIT and info.st_nlink==1, 'unsafe state file')
        if os.name=='posix':
            require(info.st_uid==os.geteuid() and info.st_mode & 0o077==0, 'state file ownership or permissions')
        self._verify_state_file(self.path,info)
        s=validate(decode(self.path.read_bytes()))
        require((s['domain'],s['mode'])==(self.domain,self.mode), 'domain mismatch')
        return s
    def apply(self, expected_generation, operation_id, action, *, fresh=False, **args):
        require(ident(operation_id), 'invalid operation ID')
        self._write_preflight()
        fd=os.open(self.lock,os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600)
        temp=None
        temp_info=None
        replacement_attempted=False
        readback_verified=False
        lock_info=os.fstat(fd)
        try:
            self._verify_state_file(self.lock,lock_info)
            os.write(fd,operation_id.encode('ascii')); os.fsync(fd)
            current=self.load()
            if fresh and current['generation']!=expected_generation:
                raise Conflict('fresh dispatch claim required')
            post=transition(current,expected_generation,operation_id,action,**args)
            if post==current:
                return post
            with tempfile.NamedTemporaryFile(dir=self.root,prefix='.state-',delete=False) as f:
                temp=Path(f.name)
                temp_info=os.fstat(f.fileno())
                self._verify_state_file(temp,temp_info)
                f.write(raw(post)); f.flush(); os.fsync(f.fileno())
            require(self.load()==current,'state changed outside lock')
            if self._retain_uncertain_lock():
                self._write_preflight()
            replacement_attempted=True
            os.replace(temp,self.path); temp=None
            require(self.load()==post,'readback mismatch')
            readback_verified=True
            return post
        finally:
            os.close(fd)
            if temp is not None:
                if self._retain_uncertain_lock():
                    try:
                        self._verify_state_file(temp,temp_info)
                    except FileNotFoundError:
                        if not replacement_attempted:
                            raise
                    else:
                        temp.unlink()
                else:
                    temp.unlink()
            info=self.lock.lstat()
            if (info.st_dev,info.st_ino)==(lock_info.st_dev,lock_info.st_ino):
                if not (replacement_attempted and not readback_verified and self._retain_uncertain_lock()):
                    if self._retain_uncertain_lock():
                        self._verify_state_file(self.lock,lock_info)
                    self.lock.unlink()


def git_postimages(s):
    """Plan both files from one pinned snapshot. Caller must CAS and read back."""
    validate(s)
    require(s['mode']=='git','local-only state cannot be exported to Git')
    index={k:copy.deepcopy(v) for k,v in s.items() if k!='projects'}
    index['projects']={}
    files={}
    for p,record in s['projects'].items():
        path=f'checkpoints/projects/{p}.json'
        index['projects'][p]={'record_path':path,'revision':record['revision'],'digest':digest(record)}
        files[path]=raw(record)
    files['checkpoints/active.json']=raw(index)
    return files


def git_snapshot(index_bytes, project_files):
    index=decode(index_bytes)
    require(isinstance(index,dict) and index.get('mode')=='git' and isinstance(index.get('projects'),dict), 'invalid Git index')
    records={}
    require(set(project_files)=={v['record_path'] for v in index['projects'].values()}, 'incomplete Git snapshot')
    for p,entry in index['projects'].items():
        require(ident(p) and p.isascii() and p.isdecimal() and fields(entry,'record_path revision digest') and entry['record_path']==f'checkpoints/projects/{p}.json', 'invalid project reference')
        record=decode(project_files[entry['record_path']])
        require(digest(record)==entry['digest'] and record['revision']==entry['revision'], 'project digest mismatch')
        records[p]=record
    index['projects']=records
    return validate(index)


class GitStore:
    """Native Git CAS pilot on a caller-owned, isolated bare repo (no network).

    This is not a remote connector, permission grant, or protected branch writer.
    The approved remote controller must separately enforce equivalent constraints.
    """
    def __init__(self, root, domain, branch):
        self.root=checked_dir(root)
        self.domain=domain
        require(ident(domain) and ident(branch) and branch not in {'main','master'}, 'pilot branch required')
        self.ref='refs/heads/'+branch
        require(self.git('rev-parse','--is-bare-repository')==b'true\n' and not self.git('remote'), 'isolated bare repository required')
    def git(self,*args,data=None,env=None):
        import subprocess
        proc=subprocess.run(['git','--no-replace-objects','-C',str(self.root),*args],input=data,stdout=subprocess.PIPE,stderr=subprocess.PIPE,env=env,check=False)
        if proc.returncode:
            raise Conflict('Git operation failed; inspect effects before retry')
        return proc.stdout
    def head(self):
        sha=self.git('rev-parse','--verify',self.ref+'^{commit}').decode('ascii').strip()
        require(re.fullmatch(r'[0-9a-f]{40}|[0-9a-f]{64}',sha),'commit identity')
        return sha
    def load(self):
        head=self.head()
        listing=self.git('ls-tree','-r','--name-only',head,'checkpoints/').decode('utf-8').splitlines()
        index_path='checkpoints/active.json'
        state_paths=[p for p in listing if p.startswith('checkpoints/projects/')]
        if index_path not in listing:
            require(not state_paths,'missing Git index with existing records')
            return head,empty(self.domain,'git')
        index=self.git('show',head+':'+index_path)
        files={p:self.git('show',head+':'+p) for p in state_paths}
        state=git_snapshot(index,files)
        require(state['domain']==self.domain,'Git domain mismatch')
        return head,state
    def apply(self,expected_head,expected_generation,operation_id,action,**args):
        actual,current=self.load()
        if actual!=expected_head:
            raise Conflict('Git head changed; reconcile before retry')
        post=transition(current,expected_generation,operation_id,action,**args)
        if post==current:
            return actual,current
        images=git_postimages(post)
        # Use a private temporary index; no working tree checkout or user index mutation.
        with tempfile.TemporaryDirectory(prefix='stateful-index-') as work:
            env=os.environ.copy();env['GIT_INDEX_FILE']=str(Path(work)/'index')
            self.git('read-tree',actual,env=env)
            for path,data in images.items():
                blob=self.git('hash-object','-w','--stdin',data=data,env=env).decode('ascii').strip()
                self.git('update-index','--add','--cacheinfo',f'100644,{blob},{path}',env=env)
            tree=self.git('write-tree',env=env).decode('ascii').strip()
            child=self.git('commit-tree',tree,'-p',actual,'-m','checkpoint '+operation_id,env=env).decode('ascii').strip()
            require(self.git('rev-parse',child+'^').decode('ascii').strip()==actual,'candidate parent mismatch')
            for path,data in images.items():
                require(self.git('show',child+':'+path)==data,'candidate bytes mismatch')
            self.git('update-ref',self.ref,child,actual)
        observed,state=self.load()
        if observed!=child or state!=post:
            raise Conflict('Git result ambiguous; inspect history before retry')
        return observed,state


# Explicit lifecycle hooks, not a scheduler or chat interceptor. Keep schema 1.
CHECKPOINT_EVENTS = {'START','DECISION','IMPLEMENTED','VERIFIED','BLOCKER',
                     'BEFORE_EFFECT','AFTER_EFFECT','WAITING_OWNER','COMPLETE','NO_CHANGE','BLOCKER_RESOLVED'}


def settlement_required(old, rec):
    """Identify effect/check settlement without inferring evidence or authority."""
    if rec.get('status')=='COMPLETE':
        return True
    if old is None:
        return False
    if old['status']=='BLOCKED' and rec.get('status')!='BLOCKED':
        return True
    prior=old.get('attempt'); current=rec.get('attempt')
    return bool(set(old['pending'])-set(rec.get('pending',[])) or
                (prior and prior['state']!='SETTLED' and current and current.get('state')=='SETTLED'))


def event_plan(s, event, operation, *, observation=None, observation_pin=None, now=None):
    """Plan the existing save transaction; no new ledger or implicit authority."""
    require(event in CHECKPOINT_EVENTS, 'unknown checkpoint event')
    require(fields(operation, 'expected_generation operation_id action expected_record args')
            and operation['action']=='save' and isinstance(operation['args'],dict), 'event save required')
    require(type(operation['expected_generation']) is int, 'invalid generation')
    args=operation['args']
    require(fields(args,'project_id task_id record'), 'event fields')
    old=get_task(s,args['project_id'],args['task_id'])
    rec=args['record']
    require(isinstance(rec,dict), 'record required')
    if event=='NO_CHANGE':
        validate(s)
        require(ident(operation['operation_id']), 'operation ID')
        if operation['expected_generation']!=s['generation'] or (digest(old) if old is not None else None)!=operation['expected_record']:
            raise Conflict('generation or record changed; reconcile before retry')
        ignored={'revision','sequence','previous_digest','updated_at'}
        require(old is not None and {k:v for k,v in rec.items() if k not in ignored}=={k:v for k,v in old.items() if k not in ignored}, 'meaningful change cannot be skipped')
        return s
    if event=='BLOCKER_RESOLVED':
        require(old is not None and old['status']=='BLOCKED' and not old['protected'], 'protected or missing blocker; original gate required')
        require(isinstance(observation,dict) and digest_ok(observation_pin)
                and digest(observation)==observation_pin and observation.get('record_digest')==digest(old), 'blocker observation binding')
        require(now is not None and reconcile(old,observation,now)=='BLOCKED'
                and all(observation.get(k) is True for k in ('authority_verified','host_verified','effects_verified','evidence_applicable'))
                and observation.get('source')==old['source'], 'blocker prerequisites unresolved')
        require(observation.get('blocker_resolved') is True and observation.get('blocker_ref') in old['pending']
                and isinstance(observation.get('resolution_ref'),str) and bool(observation['resolution_ref'])
                and observation['resolution_ref'] in rec.get('evidence_refs',[]), 'missing independent blocker resolution')
        require(rec.get('status')=='IN_PROGRESS' and rec.get('source')==old['source']
                and set(old['pending'])-{observation['blocker_ref']}<=set(rec.get('pending',[]))
                and observation['blocker_ref'] not in rec.get('pending',[])
                and set(old['evidence_refs'])<=set(rec.get('evidence_refs',[])), 'unrelated pending work or evidence cannot be cleared')
    elif old is not None and old['status']=='BLOCKED' and rec.get('status')!='BLOCKED':
        require(False,'use independently verified blocker resolution')
    if event=='START':
        require(old is None, 'existing task; resume instead')
    if event in {'BEFORE_EFFECT','AFTER_EFFECT'}:
        require(isinstance(rec.get('attempt'),dict), 'effect attempt required')
        if event=='BEFORE_EFFECT':
            require(rec['attempt'].get('state')=='PENDING', 'pending attempt required')
        else:
            require(old is not None and old.get('attempt') is not None
                    and old['attempt']['id']==rec['attempt'].get('id')
                    and rec['attempt'].get('state') in {'UNKNOWN','SETTLED'}, 'reconcile same attempt')
    if event=='BLOCKER':
        require(rec.get('status')=='BLOCKED', 'blocker status required')
    if event=='WAITING_OWNER':
        require(rec.get('status')=='WAITING_OWNER', 'owner status required')
    if event=='COMPLETE':
        require(rec.get('status')=='COMPLETE', 'completion status required')
    # Removing pending work is a settlement, not a planning/source-write result.
    # Existing blocker recovery has its own independently bound observation above.
    terminal = rec.get('status') == 'COMPLETE'
    if terminal:
        require(old is not None and event in {'COMPLETE','AFTER_EFFECT'}, 'explicit completion of existing task required')
    if old is not None and event!='BLOCKER_RESOLVED':
        removed = set(old['pending']) - set(rec.get('pending', []))
        if settlement_required(old, rec):
            require(isinstance(observation,dict) and digest_ok(observation_pin)
                    and digest(observation)==observation_pin
                    and observation.get('record_digest')==digest(old)
                    and observation.get('proposed_digest')==digest(rec), 'settlement observation binding')
            require(now is not None and observation.get('source')==rec.get('source')==old['source']
                    and all(observation.get(k) is True for k in ('authority_verified','host_verified','effects_verified','evidence_applicable'))
                    and reconcile(rec,observation,now) in {'READY','WAITING_OWNER','BLOCKED','COMPLETE'}, 'settlement prerequisites unresolved')
            refs=observation.get('settled_checks')
            evidence=rec.get('evidence_refs',[])
            require(isinstance(refs,dict) and set(refs)==removed
                    and all(fields(v,'status evidence_ref') and v['status']=='PASS'
                            and isinstance(v['evidence_ref'],str) and bool(v['evidence_ref'].strip())
                            and v['evidence_ref'] in evidence for v in refs.values())
                    and set(old['evidence_refs'])<=set(evidence), 'missing verified pending-work settlement')
            if terminal:
                ref=observation.get('completion_ref')
                require(isinstance(ref,str) and bool(ref.strip()) and ref in evidence, 'missing completion evidence')
            prior=old.get('attempt')
            if prior and prior['state']!='SETTLED':
                current=rec.get('attempt')
                require(event=='AFTER_EFFECT' and isinstance(current,dict) and current.get('state')=='SETTLED'
                        and current.get('observed_effect_ref')==observation.get('effect_ref')
                        and current.get('observed_effect_ref') in evidence, 'unsettled effect cannot be completed')
    post=transition(s,operation['expected_generation'],operation['operation_id'],'save',
                    expected_record=operation['expected_record'],**args)
    return post


def resume_decision(s, observation, observation_pin, now, *, explicit=None, session=None, sequence=None):
    """Bind independent current facts to the selected record; never dispatch."""
    selection=resolve(s,explicit=explicit,session=session,sequence=sequence)
    if selection['status']!='SELECTED':
        return dict(status=selection['status'],selection=selection,dispatch=False)
    record=selection['record']
    if not (isinstance(observation,dict) and digest_ok(observation_pin)
            and digest(observation)==observation_pin
            and observation.get('record_digest')==selection['pointer']['digest']):
        return dict(status='UNVERIFIED',reason='OBSERVATION_NOT_BOUND',selection=selection,dispatch=False)
    status=reconcile(record,observation,now)
    if status=='BLOCKED' and record['status']=='BLOCKED':
        # A new observation does not silently erase the original gate.
        status='REVIEW_BLOCKER' if all(observation.get(k) is True for k in
            ('authority_verified','host_verified','effects_verified','evidence_applicable')) and observation.get('source')==record['source'] else 'BLOCKED'
    return dict(status=status,selection=selection,dispatch=False)
