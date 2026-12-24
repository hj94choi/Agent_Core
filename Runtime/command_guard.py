"""Exact command selection and review. No remote fetch, shell eval, or privilege change."""
from __future__ import annotations

import hashlib
import os
import re
import stat
import subprocess
import sys
import threading
import time
from pathlib import Path

from .checkpoint import checked_dir, digest, digest_ok, fields, ident, require, get_task, LocalStore, Conflict

OPERATIONS={'CLONE','BUILD','UPDATE','VERIFY'}
PRIVILEGES={'NORMAL','NON_ELEVATED_REQUIRED','ADMIN_REQUIRED'}
# Review coverage, not a claim that each scenario was executed on this host.
UPDATE_REVIEW_CHECKS=frozenset({'update_target','update_entrypoint','update_running',
    'update_tray','update_stopped','update_active_job','update_legacy',
    'update_lock_drift','update_build_failure','update_relaunch'})


def path_component(value):
    # A filesystem name is not a task/operation identifier; allow leading '_'.
    return (isinstance(value,str) and re.fullmatch(r'[A-Za-z0-9_][A-Za-z0-9_.-]{0,95}',value) is not None
            and not value.endswith('.') and value.split('.')[0].upper() not in
            {'CON','PRN','AUX','NUL',*(f'COM{i}' for i in range(1,10)),*(f'LPT{i}' for i in range(1,10))})


def file_hash(root, relative):
    require(isinstance(relative,str) and all(path_component(p) for p in relative.split('/')), 'unsafe relative path')
    target=root.joinpath(*relative.split('/'))
    require(target.resolve()==target, 'linked path')
    for p in (target,*target.parents):
        if p==root:
            break
        info=p.lstat()
        require(not stat.S_ISLNK(info.st_mode) and not getattr(info,'st_file_attributes',0)&0x400,'linked input')
    info=target.lstat()
    require(stat.S_ISREG(info.st_mode) and info.st_nlink==1,'unsafe input')
    with target.open('rb') as f:
        h=hashlib.file_digest(f,'sha256').hexdigest() if hasattr(hashlib,'file_digest') else hashlib.sha256(f.read()).hexdigest()
    return h


def contract_valid(c):
    require(fields(c,'schema command_id version operation project_id source_identity scope_digest authority_ref entrypoint inputs runtime hosts privilege parameter_schema required_checks regression_refs'), 'contract fields')
    require(type(c['schema']) is int and c['schema']==1 and all(ident(c[k]) for k in ('command_id','version','project_id')) and c['operation'] in OPERATIONS,'command identity')
    require(isinstance(c['source_identity'],str) and re.fullmatch(r'[a-f0-9]{40}|[a-f0-9]{64}',c['source_identity']), 'source identity')
    require(digest_ok(c['scope_digest']) and isinstance(c['authority_ref'],str) and bool(c['authority_ref']),'scope binding')
    require(c['runtime'] in {'python','python-unittest','powershell','cmd'} and c['privilege'] in PRIVILEGES and isinstance(c['hosts'],list) and c['hosts'] and all(ident(x) for x in c['hosts']), 'host contract')
    require(isinstance(c['inputs'],dict) and 1<=len(c['inputs'])<=64 and c['entrypoint'] in c['inputs'] and all(isinstance(p,str) and digest_ok(h) for p,h in c['inputs'].items()), 'input contract')
    if c['runtime']=='python-unittest':
        require(c['operation']=='VERIFY' and c['parameter_schema']==['unittest_case'], 'unittest contract')
        unittest_module(c['entrypoint'])
    else:
        require(isinstance(c['parameter_schema'],list) and len(c['parameter_schema'])<=16 and all(x in {'token','integer'} for x in c['parameter_schema']), 'parameter types')
    require(isinstance(c['required_checks'],list) and len(c['required_checks'])==len(set(c['required_checks'])) and all(ident(k) for k in c['required_checks']) and {'authority','source','host','scope','recovery'}<=set(c['required_checks']), 'required checks')
    if c['runtime']=='python-unittest':
        require('imports' in c['required_checks'], 'unittest import review required')
    require(isinstance(c['regression_refs'],list) and all(isinstance(x,str) and x for x in c['regression_refs']), 'regression refs')
    if c['operation']=='UPDATE':
        require(UPDATE_REVIEW_CHECKS<=set(c['required_checks']) and c['regression_refs']
                and all(x.strip() for x in c['regression_refs']), 'update lifecycle review required')
    return c


def unittest_module(entrypoint):
    # Only one named test method in a pinned project test source, never an arbitrary -m.
    require(isinstance(entrypoint,str) and entrypoint.endswith('.py'), 'unittest source')
    parts=entrypoint[:-3].split('/')
    require(all(re.fullmatch(r'[A-Za-z_][A-Za-z0-9_]*',p) for p in parts)
            and parts[-1].startswith('test_') and all(path_component(p) for p in entrypoint.split('/')), 'unittest source')
    return '.'.join(parts)


def verify_unittest_layout(root,c):
    # Avoid cwd shadowing of the standard-library launcher/dependencies. All other
    # material imports and interpreter compatibility require the independent imports check.
    stdlib={n.casefold() for n in sys.stdlib_module_names}
    require(not any(p.name.split('.')[0].casefold() in stdlib for p in root.iterdir()), 'unittest standard library shadow')
    parts=c['entrypoint'][:-3].split('/')
    folder=root
    for i,part in enumerate(parts):
        leaf=i==len(parts)-1
        allowed=part+'.py' if leaf else part
        require(not any(p.name.casefold().split('.')[0]==part.casefold() and p.name!=allowed
                        for p in folder.iterdir()), 'unittest ambiguous module')
        require(not (folder/'__pycache__').exists() and not (folder/'__pycache__').is_symlink(), 'unittest cached bytecode')
        if not leaf:
            folder=folder/part
            init=folder/'__init__.py'
            require(not any(p.name.split('.')[0].casefold()=='__init__' and p.name!='__init__.py'
                            for p in folder.iterdir()), 'unittest ambiguous initializer')
            if init.exists() or init.is_symlink():
                require(init.relative_to(root).as_posix() in c['inputs'], 'unittest initializer not pinned')


def prepare(c, parameters):
    contract_valid(c)
    require(isinstance(parameters,list) and len(parameters)==len(c['parameter_schema']), 'parameter count')
    for kind,value in zip(c['parameter_schema'],parameters):
        if kind=='unittest_case':
            prefix=unittest_module(c['entrypoint'])+'.'
            require(isinstance(value,str) and len(value)<=512 and value.startswith(prefix)
                    and re.fullmatch(r'[A-Za-z_][A-Za-z0-9_]*\.test_[A-Za-z0-9_]+',value[len(prefix):]) is not None, 'invalid unittest case')
        elif kind=='integer':
            require(type(value) is int and 0<=value<=10**9,'invalid integer')
        else:
            require(ident(value) and not value.startswith('-'), 'invalid token')
    return dict(contract=c,parameters=parameters)


def root_identity(root):
    root=checked_dir(root); info=root.stat()
    return digest([str(root),info.st_dev,info.st_ino])


def review(root, prepared, review_pin, observation, observation_pin):
    """Pins must come from separately trusted review and current observation, not draft producer."""
    try:
        require(fields(prepared,'contract parameters') and prepare(prepared['contract'],prepared['parameters'])==prepared,'invalid prepared command')
        c=prepared['contract']
        require(digest_ok(review_pin) and digest(prepared)==review_pin,'review pin mismatch')
        require(digest_ok(observation_pin) and digest(observation)==observation_pin,'observation pin mismatch')
        require(fields(observation,'review_digest source_identity root_digest host token checks inputs') and observation['review_digest']==review_pin,'observation binding')
        if observation['source_identity']!=c['source_identity'] or observation['host'] not in c['hosts']:
            return 'FAIL','source or host mismatch'
        token=observation['token']
        if token not in {'elevated','non_elevated'}:
            return 'UNVERIFIED','token unknown'
        if c['privilege']=='ADMIN_REQUIRED' and token!='elevated' or c['privilege']=='NON_ELEVATED_REQUIRED' and token!='non_elevated':
            return 'FAIL','token not eligible'
        checks=observation['checks']
        require(isinstance(checks,dict) and set(checks)<=set(c['required_checks']),'check scope')
        if 'FAIL' in checks.values():
            return 'FAIL','required check failed'
        obs_inputs=observation['inputs']
        require(isinstance(obs_inputs,dict) and set(obs_inputs)==set(c['inputs']),'input inventory mismatch')
        root=checked_dir(root)
        require(observation['root_digest']==root_identity(root),'root identity mismatch')
        for p,expected in c['inputs'].items():
            if obs_inputs[p]!=expected or file_hash(root,p)!=expected:
                return 'FAIL','input changed'
        if c['runtime']=='python-unittest':
            verify_unittest_layout(root,c)
        if c['operation']=='UPDATE' and any(checks.get(k)!='PASS' for k in UPDATE_REVIEW_CHECKS):
            return 'UNVERIFIED','update lifecycle evidence missing'
        if any(checks.get(k)!='PASS' for k in c['required_checks']):
            return 'UNVERIFIED','required evidence missing'
        return 'PASS','reviewed input and supplied observations match; not runtime proof'
    except FileNotFoundError:
        return 'FAIL','required input missing'
    except (OSError,ValueError,TypeError,KeyError,AttributeError) as e:
        return 'UNVERIFIED',str(e) if isinstance(e,ValueError) and str(e) in {'review pin mismatch','observation pin mismatch','observation binding','root identity mismatch','input inventory mismatch','check scope','invalid prepared command','verified absolute directory required','unsafe relative path','linked path','linked input','unsafe input','update lifecycle review required'} else type(e).__name__


def render(root,prepared,review_pin,observation,observation_pin):
    status,reason=review(root,prepared,review_pin,observation,observation_pin)
    if status!='PASS':
        return dict(status=status,reason=reason)
    c=prepared['contract']
    # Structured argv only. No unreviewed PowerShell or CMD string interpolation.
    return dict(status='PASS',privilege=c['privilege'],runtime=c['runtime'],entrypoint=c['entrypoint'],parameters=prepared['parameters'],review_digest=review_pin,reason=reason)


def reconcile_exit(exit_code, effect_verified=False):
    if type(exit_code) is not int:
        return 'UNVERIFIED'
    if exit_code!=0:
        return 'FAIL'
    return 'PASS' if effect_verified is True else 'UNVERIFIED'


def run_python(root,prepared,review_pin,observation,observation_pin,*,store,project_id,task_id,attempt_id,expected_generation,dispatch_id,now,log,progress=None):
    """Optional controlled Python entrypoint. Caller must persist attempt before dispatch.

    Claims a durable attempt before dispatch. Does not sandbox trusted scripts; no Windows shell/clipboard support in this pilot.
    Logs stay in caller's approved boundary. Return distinguishes child exit and effect.
    """
    result=render(root,prepared,review_pin,observation,observation_pin)
    if result['status']!='PASS':
        return dict(status=result['status'],reason=result.get('reason','review failed'),exit_code=None,
                    **failure_guidance(result.get('reason','review failed')))
    windows_pilot=False
    if result['runtime']=='python' and os.name=='nt':
        from .windows_pilot import WindowsPilotStore
        windows_pilot=type(store) is WindowsPilotStore
    if result['runtime'] not in {'python','python-unittest'} or (os.name!='posix' and not windows_pilot):
        return dict(status='UNVERIFIED',reason='native host adapter not verified',exit_code=None,
                    **failure_guidance('native host adapter not verified'))
    if windows_pilot:
        try:
            actual_token=store.verify_dispatch(root,prepared,project_id,task_id,attempt_id,dispatch_id,log)
        except (OSError,ValueError,TypeError,KeyError):
            return dict(status='BLOCKED',reason='Windows synthetic scope or ACL check failed',exit_code=None,automatic_retry=False)
    else:
        actual_token='elevated' if os.geteuid()==0 else 'non_elevated'
    if observation['token']!=actual_token or observation['host']!=sys.platform:
        return dict(status='UNVERIFIED',reason='actual host/token mismatch',exit_code=None,
                    **failure_guidance('actual host/token mismatch'))
    root=checked_dir(root)
    # The selected project and reviewed artifact must match a durable pending attempt.
    # Claim UNKNOWN before starting: a crashed or ambiguous dispatch is never retried.
    try:
        require(isinstance(store,LocalStore) and store.mode=='local' and prepared['contract']['project_id']==project_id,'project binding')
        state=store.load()
        require(state['generation']==expected_generation,'stale generation')
        record=get_task(state,project_id,task_id)
        require(record is not None and record['status']=='IN_PROGRESS' and record['source']['identity']==prepared['contract']['source_identity'] and record['authority_ref']==prepared['contract']['authority_ref'] and digest(record['scope'])==prepared['contract']['scope_digest'],'task binding')
        attempt=record['attempt']
        require(attempt is not None and attempt['id']==attempt_id and attempt['operation_digest']==review_pin and attempt['state']=='PENDING','pending attempt required')
        import copy
        next_record=copy.deepcopy(record)
        next_record['attempt']['state']='UNKNOWN'
        next_record['updated_at']=now
        post=store.apply(expected_generation,dispatch_id,'save',fresh=True,expected_record=digest(record),project_id=project_id,task_id=task_id,record=next_record)
        require(post['generation']==expected_generation+1 and get_task(post,project_id,task_id)['attempt']['state']=='UNKNOWN','dispatch claim not verified')
    except (OSError,ValueError,KeyError,TypeError) as e:
        reason=str(e) if isinstance(e,ValueError) and str(e) in _RECOVERY_REASONS else type(e).__name__
        return dict(status='BLOCKED',reason=reason,exit_code=None,**failure_guidance(reason))
    # Recheck material bytes immediately before process creation; if changed, retain
    # the claimed UNKNOWN attempt for reconciliation rather than retrying it.
    if review(root,prepared,review_pin,observation,observation_pin)[0]!='PASS':
        return dict(status='UNVERIFIED',reason='review changed after dispatch claim',exit_code=None)
    if windows_pilot:
        try:
            require(store.verify_dispatch(root,prepared,project_id,task_id,attempt_id,dispatch_id,log)==actual_token, 'actual host/token mismatch')
        except (OSError,ValueError,TypeError,KeyError):
            return dict(status='UNVERIFIED',reason='Windows synthetic scope or ACL changed after claim',exit_code=None,automatic_retry=False)
    flags=['-I','-S','-B'] if windows_pilot else ['-B']
    if result['runtime']=='python-unittest':
        # No caller-supplied interpreter switches, module names, discovery or shell.
        # Ignore Python environment/site injection; the pilot is stdlib-only.
        args=[sys.executable,'-E','-S','-B','-m','unittest','-v',result['parameters'][0]]
    else:
        args=[sys.executable,*flags,str(root/result['entrypoint']),*[str(v) for v in result['parameters']]]
    start=time.monotonic()
    # Log bytes are observed activity, never evidence of test completion or
    # proof of a hung child. No fixed total timeout or inferred ETA.
    def log_size():
        try:
            return os.fstat(log.fileno()).st_size
        except (OSError, ValueError, AttributeError):
            return None
    last_size=log_size()
    try:
        proc=subprocess.Popen(args,cwd=root,stdin=subprocess.DEVNULL,stdout=log,stderr=subprocess.STDOUT,shell=False)
    except (OSError,KeyboardInterrupt) as exc:
        return _interrupted_child(exc,None,None,log_size())
    return _observe_child(proc,start,log_size,last_size,progress)


def _interrupted_child(exc,proc,code,size):
    # No forced stop, blind replay, or claim of descendant quiescence.
    return dict(status='UNVERIFIED',reason='reconcile interrupted or failed dispatch',
                error_type=type(exc).__name__,exit_code=code,
                stage='CHILD_EXITED' if code is not None else 'WAIT_CHILD' if proc else 'START_CHILD',
                pid=proc.pid if proc else None,child_state='EXITED' if code is not None else 'UNKNOWN' if proc else 'NOT_OBSERVED',
                log_bytes=size,automatic_retry=False,clipboard='NOT_RUN')


def _observe_child(proc,start,log_size,last_size,progress):
    code=None
    last_activity=start
    last_report=None
    try:
        while True:
            code=proc.poll()
            tick=time.monotonic()
            size=log_size()
            if size is not None and size!=last_size:
                last_activity=tick
            last_size=size
            if progress and (last_report is None or tick-last_report>=1 or code is not None):
                progress(dict(elapsed_seconds=round(tick-start,2),eta='UNKNOWN',
                    state='RUNNING' if code is None else 'CHILD_EXITED',pid=proc.pid,
                    completed=0 if code is None else 1,total=1,unit='process',
                    log_bytes=size,seconds_since_log_activity=round(tick-last_activity,2) if size is not None else None,
                    exit_code=code))
                last_report=tick
            if code is not None:
                break
            time.sleep(.05)
        code=proc.wait()
        return dict(status=reconcile_exit(code),child_exit='PASS' if code==0 else 'FAIL',exit_code=code,elapsed_seconds=round(time.monotonic()-start,3),effect='UNVERIFIED',clipboard='NOT_RUN',pid=proc.pid,stage='CHILD_EXITED',log_bytes=log_size())
    except (OSError,KeyboardInterrupt) as exc:
        return _interrupted_child(exc,proc,code,log_size())
    finally:
        if proc.returncode is None:
            # Retain and reap the direct child while the host lives. Never block
            # the caller or settle the durable attempt from a late exit.
            try:
                threading.Thread(target=proc.wait,daemon=True).start()
            except RuntimeError:
                # Startup can fail during shutdown. Preserve the original error.
                pass


def result_text(attempt_id,result):
    require(ident(attempt_id),'attempt ID')
    return '\n'.join(['[RESULT_BEGIN]',f'Attempt: {attempt_id}',f'Result: {result["status"]}',f'Exit: {result.get("exit_code")}',f'Clipboard: {result.get("clipboard","NOT_RUN")}', '[RESULT_END]'])


# Review-only helpers reuse existing contracts. No new privilege or network route.
# Bounded diagnostics: no arbitrary exception text or unverified automatic retry.
_RECOVERY_REASONS={
    'stale generation':('STALE_GENERATION','RELOAD_AND_RECONCILE'),
    'generation changed; reconcile before retry':('STALE_GENERATION','RELOAD_AND_RECONCILE'),
    'fresh dispatch claim required':('STALE_GENERATION','RELOAD_AND_RECONCILE'),
    'record changed':('RECORD_CHANGED','RELOAD_AND_RECONCILE'),
    'pending attempt required':('ATTEMPT_NOT_PENDING','RECONCILE_EFFECT'),
    'dispatch claim not verified':('CLAIM_UNVERIFIED','RECONCILE_EFFECT'),
    'project binding':('PROJECT_BINDING','VERIFY_SCOPE'),
    'task binding':('TASK_BINDING','VERIFY_SCOPE'),
    'source or host mismatch':('SOURCE_OR_HOST_MISMATCH','REFRESH_HOST_SOURCE'),
    'actual host/token mismatch':('HOST_TOKEN_CHANGED','REFRESH_HOST_OBSERVATION'),
    'actual environment differs from observation':('HOST_TOKEN_CHANGED','REFRESH_HOST_OBSERVATION'),
    'variant privilege differs from required privilege':('PRIVILEGE_CONTRACT_MISMATCH','SELECT_REVIEWED_VARIANT'),
    'variant omits required checks':('REQUIRED_CHECK_SET_MISMATCH','SELECT_REVIEWED_VARIANT'),
    'token unknown':('TOKEN_UNKNOWN','OBSERVE_TOKEN'),
    'token not eligible':('TOKEN_INELIGIBLE','SELECT_REVIEWED_VARIANT'),
    'native host adapter not verified':('ADAPTER_UNVERIFIED','USE_ELIGIBLE_ADAPTER'),
    'required evidence missing':('EVIDENCE_MISSING','REUSE_OR_VERIFY_REQUIRED_CHECK'),
    'update lifecycle review required':('UPDATE_REVIEW_REQUIRED','REVIEW_PROJECT_UPDATE_CONTRACT'),
    'update lifecycle evidence missing':('UPDATE_EVIDENCE_MISSING','REUSE_OR_VERIFY_UPDATE_REVIEW'),
    'required check failed':('REQUIRED_CHECK_FAILED','DIAGNOSE_FAILED_CHECK'),
    'input changed':('INPUT_CHANGED','REVIEW_CHANGED_INPUT'),
    'required input missing':('INPUT_MISSING','RECOVER_EXACT_INPUT'),
    'FileExistsError':('CLAIM_OR_LOG_EXISTS','RECONCILE_EFFECT'),
}


def failure_guidance(reason):
    code,action=_RECOVERY_REASONS.get(reason,('REVIEW_REQUIRED','INSPECT_BOUNDED_DIAGNOSTIC'))
    return dict(reason_code=code,next_action=action,automatic_retry=False)


CHANGE_KINDS={'BUG_FIX','RECURRENCE_FIX','FEATURE','EXPERIMENT','REFACTOR','RETIREMENT'}


def actual_environment(root):
    """Observe current process token, not a PC label. Windows query is read-only."""
    root=checked_dir(root)
    token='unknown'
    if os.name=='posix':
        token='elevated' if os.geteuid()==0 else 'non_elevated'
    elif os.name=='nt':
        import ctypes
        from ctypes import wintypes
        kernel=ctypes.WinDLL('kernel32',use_last_error=True)
        adv=ctypes.WinDLL('advapi32',use_last_error=True)
        kernel.GetCurrentProcess.argtypes=[]
        kernel.GetCurrentProcess.restype=wintypes.HANDLE
        kernel.CloseHandle.argtypes=[wintypes.HANDLE]
        kernel.CloseHandle.restype=wintypes.BOOL
        adv.OpenProcessToken.argtypes=[wintypes.HANDLE,wintypes.DWORD,ctypes.POINTER(wintypes.HANDLE)]
        adv.OpenProcessToken.restype=wintypes.BOOL
        adv.GetTokenInformation.argtypes=[wintypes.HANDLE,ctypes.c_int,ctypes.c_void_p,wintypes.DWORD,ctypes.POINTER(wintypes.DWORD)]
        adv.GetTokenInformation.restype=wintypes.BOOL
        h=wintypes.HANDLE()
        if adv.OpenProcessToken(kernel.GetCurrentProcess(),0x0008,ctypes.byref(h)):
            try:
                elevated=wintypes.DWORD(); length=wintypes.DWORD()
                if adv.GetTokenInformation(h,20,ctypes.byref(elevated),ctypes.sizeof(elevated),ctypes.byref(length)) and length.value==ctypes.sizeof(elevated):
                    token='elevated' if elevated.value else 'non_elevated'
            finally:
                kernel.CloseHandle(h)
    return dict(host=sys.platform,token=token,root_digest=root_identity(root),
                native_adapter='POSIX_PYTHON' if os.name=='posix' else 'UNVERIFIED')


def select_command(root, candidates, binding):
    """Pick only independently reviewed equivalents for the actual environment.

    A variant has its own independent review and observation pins. Selection is
    not permission to dispatch, and no new variant or evidence is fabricated.
    The caller independently binds the requested logical operation and inputs.
    """
    require(fields(binding,'command_id operation project_id source_identity scope_digest authority_ref parameters privilege required_checks parameter_schema'), 'operation binding')
    require(binding['privilege'] in PRIVILEGES and isinstance(binding['required_checks'],list) and all(ident(k) for k in binding['required_checks']) and {'authority','source','host','scope','recovery'}<=set(binding['required_checks']), 'required operation checks')
    if binding['operation']=='UPDATE':
        require(UPDATE_REVIEW_CHECKS<=set(binding['required_checks']), 'update lifecycle review required')
    require(isinstance(candidates,list) and 0<len(candidates)<=16, 'candidate count')
    env=actual_environment(root); eligible=[]; rejected=[]
    if env['token']=='unknown':
        return dict(status='UNVERIFIED',reason='TOKEN_UNKNOWN',dispatch=False,environment=env)
    for i,x in enumerate(candidates):
        require(fields(x,'prepared review_pin observation observation_pin'), 'variant fields')
        prepared=x['prepared']; c=prepared['contract']; obs=x['observation']
        require(all(c.get(k)==v for k,v in binding.items() if k not in {'parameters','privilege','required_checks'})
                and prepared.get('parameters')==binding['parameters'], 'variant changes requested operation')
        status,reason=review(root,prepared,x['review_pin'],obs,x['observation_pin'])
        if c['privilege']!=binding['privilege']:
            status,reason='FAIL','variant privilege differs from required privilege'
        elif not set(binding['required_checks'])<=set(c['required_checks']):
            status,reason='FAIL','variant omits required checks'
        if status=='PASS' and any(obs.get(k)!=env[k] for k in ('host','token','root_digest')):
            status,reason='UNVERIFIED','actual environment differs from observation'
        if status=='PASS' and (c['runtime'] not in {'python','python-unittest'} or env['native_adapter']!='POSIX_PYTHON'):
            status,reason='UNVERIFIED','native host adapter not verified'
        if status=='PASS':
            eligible.append(i)
        else:
            rejected.append(dict(index=i,status=status,reason=reason,**failure_guidance(reason)))
    # Never choose between differing reviewed variants by arbitrary priority.
    distinct={candidates[i]['review_pin'] for i in eligible}
    if len(distinct)==1:
        return dict(status='PASS',index=eligible[0],review_pin=candidates[eligible[0]]['review_pin'],environment=env,rejected=rejected,dispatch=False)
    return dict(status='UNVERIFIED' if eligible or any(x['status']=='UNVERIFIED' for x in rejected) else 'BLOCKED',
                reason='AMBIGUOUS_VARIANTS' if eligible else 'NO_ELIGIBLE_VARIANT',environment=env,rejected=rejected,dispatch=False)


def source_plan(reviewed, current, review_pin, current_pin):
    """Pure source-delta preflight; transport must use actual pinned inventories/CAS.

    No file is written/deleted here. Current inventory and review originate from
    distinct trusted observations; hashes alone do not establish authorization.
    """
    require(fields(reviewed,'repository_id base_head kind objective allowed_paths cause_paths evidence_refs base proposed'), 'change review fields')
    require(fields(current,'repository_id head files'), 'current inventory fields')
    require(digest_ok(review_pin) and digest(reviewed)==review_pin and digest_ok(current_pin) and digest(current)==current_pin, 'inventory pin mismatch')
    require(type(reviewed['repository_id']) is int and reviewed['repository_id']>0 and current['repository_id']==reviewed['repository_id'], 'repository mismatch')
    def sha(v):return isinstance(v,str) and re.fullmatch(r'[0-9a-f]{40}',v) is not None
    require(sha(reviewed['base_head']) and sha(current['head']), 'commit identity')
    require(reviewed['kind'] in CHANGE_KINDS and isinstance(reviewed['objective'],str) and bool(reviewed['objective'].strip()), 'change purpose')
    def path_ok(p):
        return isinstance(p,str) and len(p)<=512 and all(re.fullmatch(r'[A-Za-z0-9_.-]+',x) and x not in {'.','..'} and x.lower()!='.git' for x in p.split('/'))
    def inventory(v):
        require(isinstance(v,dict) and len(v)<=10000 and all(path_ok(p) and fields(b,'blob mode') and sha(b['blob']) and b['mode'] in {'100644','100755','120000','160000'} for p,b in v.items()), 'invalid source inventory')
        require(not any('/'.join(p.split('/')[:i]) in v for p in v for i in range(1,len(p.split('/')))), 'file/directory collision')
    base=reviewed['base']; proposed=reviewed['proposed']; live=current['files']
    for v in (base,proposed,live):inventory(v)
    require(reviewed['base_head']!=current['head'] or base==live, 'same commit inventory mismatch')
    allowed=reviewed['allowed_paths']; causes=reviewed['cause_paths']; evidence=reviewed['evidence_refs']
    require(isinstance(allowed,list) and len(allowed)==len(set(allowed)) and all(path_ok(p) for p in allowed), 'allowed paths')
    require(isinstance(causes,list) and all(path_ok(p) and p in base for p in causes), 'cause paths')
    require(isinstance(evidence,list) and all(isinstance(x,str) and x.strip() for x in evidence), 'evidence refs')
    changed={p for p in set(base)|set(proposed) if base.get(p)!=proposed.get(p)}
    if not changed<=set(allowed):
        return dict(status='BLOCKED',reason='OUTSIDE_REVIEWED_SCOPE',paths=sorted(changed-set(allowed)),writes={},dispatch=False)
    if reviewed['kind'] in {'BUG_FIX','RECURRENCE_FIX'} and (not causes or not evidence):
        return dict(status='UNVERIFIED',reason='CAUSE_OR_REGRESSION_EVIDENCE_MISSING',writes={},dispatch=False)
    deleted=changed-set(proposed)
    if deleted:
        # Actual removal is outside this limited pilot, even for RETIREMENT.
        return dict(status='BLOCKED',reason='REMOVAL_REQUIRES_SEPARATE_REVIEW',paths=sorted(deleted),writes={},dispatch=False)
    if any(proposed[p]['mode'] not in {'100644','100755'} or (p in base and base[p]['mode']!=proposed[p]['mode']) for p in changed):
        return dict(status='BLOCKED',reason='TYPE_OR_MODE_CHANGE_REQUIRES_REVIEW',writes={},dispatch=False)
    conflicts=[]; already=[]; writes={}
    for p in sorted(changed):
        if live.get(p)==proposed[p]:already.append(p)
        elif live.get(p)==base.get(p) and not any(q.startswith(p+'/') or p.startswith(q+'/') for q in live if q!=p):
            writes[p]=dict(expected=live.get(p),postimage=proposed[p])
        else:conflicts.append(p)
    if conflicts:
        return dict(status='CONFLICT',reason='SOURCE_PREIMAGE_CHANGED',paths=conflicts,already_applied=already,writes={},dispatch=False)
    return dict(status='ISOLATED_REVIEW' if reviewed['kind']=='EXPERIMENT' else 'NO_CHANGE' if not writes else 'PLAN_READY',
                kind=reviewed['kind'],expected_head=current['head'],writes=writes,already_applied=already,
                preserved_concurrent_paths=sorted(p for p in set(base)|set(live) if p not in changed and base.get(p)!=live.get(p)),dispatch=False)


def optimized_source_plan(reviewed, current, review_pin, current_pin, verification, verification_pin):
    """Select checks for the pinned prospective tree; never dispatch or settle a gate.

    Reuse the legacy prepare_development rule: unknown/overlapping dependencies
    are affected, and elevated work selects all checks. The trusted caller supplies
    the complete approved inventory, complete dependency inputs (or None), current
    host/tool/policy context digest and independently observed prior receipts.
    Pins bind supplied metadata, not its truth. Recheck the actual candidate and
    context before using this advisory plan; no inferred cross-host equivalence.
    """
    out=source_plan(reviewed,current,review_pin,current_pin)
    if out['status'] not in {'PLAN_READY','NO_CHANGE'}:
        return out
    require((fields(verification,'review_pin current_pin candidate_digest context_digest risk checks')
             or fields(verification,'review_pin current_pin candidate_digest context_digest risk checks actions'))
            and digest_ok(verification_pin) and digest(verification)==verification_pin,
            'verification inventory pin mismatch')
    require(verification['review_pin']==review_pin and verification['current_pin']==current_pin,
            'verification source binding mismatch')
    files=dict(current['files'])
    files.update({p:v['postimage'] for p,v in out['writes'].items()})
    candidate=digest(files)
    require(verification['candidate_digest']==candidate,'verification candidate mismatch')
    context=verification['context_digest']
    require(context is None or digest_ok(context),'invalid verification context')
    risk=verification['risk']; checks=verification['checks']
    require(risk in {'routine','elevated'} and isinstance(checks,dict) and 0<len(checks)<=256,
            'invalid verification inventory')
    require(any(isinstance(c,dict) and c.get('class')=='mandatory' for c in checks.values()),
            'missing mandatory checks')
    base=reviewed['base']
    changed={p.casefold() for p in set(base)|set(files) if base.get(p)!=files.get(p)}
    # Include discovery additions, removals, aliases and non-code inputs only
    # when the reviewed inventory is complete. Case collisions defeat reuse.
    ambiguous=len({p.casefold() for p in files})!=len(files)
    rows={}
    for key,c in sorted(checks.items()):
        require(ident(key) and fields(c,'class check_digest inputs reuse prior')
                and c['class'] in {'mandatory','affected','remaining'}
                and digest_ok(c['check_digest']) and c['reuse'] in {'never','exact','inputs'},
                'invalid check contract')
        paths=c['inputs']; prior=c['prior']
        require(paths is None or (isinstance(paths,list) and 0<len(paths)<=10000
                and all(isinstance(p,str) and 0<len(p)<=512 and all(re.fullmatch(r'[A-Za-z0-9_.-]+',x)
                and x not in {'.','..'} and x.casefold()!='.git' for x in p.split('/')) for p in paths)
                and len({p.casefold() for p in paths})==len(paths)), 'invalid check inputs')
        if prior is not None:
            require(fields(prior,'status evidence_ref check_digest context_digest input_digest candidate_digest candidate_head')
                    and prior['status'] in {'PASS','FAIL','BLOCKED','UNVERIFIED','NOT_RUN'}
                    and isinstance(prior['evidence_ref'],str) and 0<len(prior['evidence_ref'].strip())<=2048
                    and all(digest_ok(prior[k]) for k in ('check_digest','context_digest','input_digest','candidate_digest'))
                    and isinstance(prior['candidate_head'],str) and re.fullmatch(r'[a-f0-9]{40}',prior['candidate_head']),
                    'invalid prior receipt')
        complete=(paths is not None and not ambiguous and all(p in files and files[p]['mode'] in {'100644','100755'} for p in paths))
        input_digest=digest({p:files[p] for p in paths}) if complete else None
        impacted=not complete or bool(changed & {p.casefold() for p in paths or []})
        # Never infer release acceptance or broaden a reuse policy. Elevated
        # tasks run all checks; required exact-candidate checks remain exact.
        eligible=(risk=='routine' and c['reuse']!='never' and complete and context is not None
                  and prior is not None and prior['status']=='PASS'
                  and prior['check_digest']==c['check_digest'] and prior['context_digest']==context
                  and prior['input_digest']==input_digest
                  and (c['reuse']=='inputs' or (out['status']=='NO_CHANGE'
                       and prior['candidate_digest']==candidate and prior['candidate_head']==current['head'])))
        if eligible:
            rows[key]=dict(action='REUSE',reason='MATCHING_REVIEWED_RECEIPT',evidence_ref=prior['evidence_ref'],input_digest=input_digest)
        elif (risk=='elevated' or c['class']!='remaining' or impacted or context is None
              or prior is not None or c['reuse']!='inputs'):
            rows[key]=dict(action='RUN',reason='CURRENT_CHECK_REQUIRED',input_digest=input_digest)
        else:
            rows[key]=dict(action='NOT_SELECTED',reason='REVIEWED_REMAINING_INPUTS_UNCHANGED',input_digest=input_digest)
    totals={action:sum(r['action']==action for r in rows.values()) for action in ('RUN','REUSE','NOT_SELECTED')}
    # NO_CHANGE describes source writes, not task completion. Keep the next
    # independently eligible work explicit, even after the source is current.
    pending=[key for key,row in rows.items() if row['action']=='RUN']
    next_action=('APPLY_REVIEWED_SOURCE' if out['writes'] else
                 'RUN_REQUIRED_CHECKS' if pending else 'REVIEW_ACCEPTANCE')
    extra={}
    if 'actions' in verification:
        extra['actions'],next_action=_actions_plan(out,verification,checks,rows,pending,next_action)
    return dict(out,verification=dict(status='PLAN_ONLY',candidate_digest=candidate,
                context_digest=context,inventory_digest=verification_pin,checks=rows,counts=totals,
                pending_checks=pending,next_action=next_action,
                dispatch=False,acceptance='UNVERIFIED',**extra))


def _actions_plan(out, verification, checks, rows, pending, next_action):
    """Budget only independently observed, necessary CI; keep every pending gate."""
    a=verification['actions']
    require(fields(a,'effect trigger trigger_minutes remaining_minutes checks observation_ref'), 'Actions inventory fields')
    def minutes(v):return v is None or (type(v) is int and v>=0)
    effect=a['effect']; trigger=a['trigger']; cost=a['trigger_minutes']; remaining=a['remaining_minutes']; remote=a['checks']; ref=a['observation_ref']
    require(type(effect) is bool and trigger in {'NONE','REQUIRED','UNNECESSARY','UNKNOWN'}
            and minutes(cost) and minutes(remaining), 'invalid Actions budget or trigger')
    require((ref is None or (isinstance(ref,str) and 0<len(ref.strip())<=2048))
            and (ref is not None or (remaining is None and (not effect or trigger=='UNKNOWN'))), 'Actions observation required')
    require(isinstance(remote,dict) and set(remote)<=set(checks) and all(fields(c,'minutes automatic')
            and minutes(c['minutes']) and type(c['automatic']) is bool for c in remote.values()), 'invalid Actions check inventory')
    automatic={k for k,c in remote.items() if c['automatic']}
    require((effect or not out['writes']) and (effect or trigger=='NONE')
            and (trigger!='NONE' or (cost==0 and not automatic))
            and (trigger!='REQUIRED' or bool(automatic)), 'Actions effect binding mismatch')
    local=[k for k in pending if k not in remote]
    write_reason=None; reserved=0
    if effect and trigger!='NONE':
        if trigger=='UNKNOWN':write_reason='ACTIONS_TRIGGER_UNKNOWN'
        elif trigger=='UNNECESSARY' or not automatic.intersection(pending):write_reason='ACTIONS_TRIGGER_UNNECESSARY'
        elif local:write_reason='LOCAL_CHECKS_FIRST'
        elif remaining is None or cost is None:write_reason='ACTIONS_BUDGET_UNKNOWN'
        elif cost>remaining:write_reason='ACTIONS_BUDGET_INSUFFICIENT'
        else:reserved=cost
    withheld=[]
    if write_reason:
        withheld=sorted(out['writes']);out.update(status='BLOCKED',reason=write_reason,writes={})
    order={'mandatory':0,'affected':1,'remaining':2}
    for k in sorted(pending,key=lambda k:(order[checks[k]['class']],k)):
        row=rows[k]
        if k not in remote:row.update(execution='LOCAL');continue
        c=remote[k]; estimate=c['minutes']
        if write_reason:route,reason='BLOCKED',write_reason
        elif local:route,reason='DEFER_LOCAL','LOCAL_CHECKS_FIRST'
        elif k in automatic:route,reason='WAIT_TRIGGER','COVERED_BY_REVIEWED_TRIGGER'
        elif remaining is None or estimate is None:route,reason='BLOCKED','ACTIONS_BUDGET_UNKNOWN'
        elif estimate>remaining-reserved:route,reason='BLOCKED','ACTIONS_BUDGET_INSUFFICIENT'
        else:
            route,reason='ACTIONS','REVIEWED_BUDGET_AVAILABLE';reserved+=estimate
        row.update(execution=route,execution_reason=reason)
    blocked=[k for k in pending if rows[k].get('execution')=='BLOCKED']
    eligible=[k for k in pending if rows[k].get('execution')=='ACTIONS']
    if local:next_action='RUN_LOCAL_CHECKS'
    elif write_reason:next_action='REVIEW_ACTIONS_BLOCKER'
    elif effect:next_action='APPLY_REVIEWED_SOURCE' if out['writes'] else 'REVIEW_GIT_EFFECT'
    elif eligible:next_action='REVIEW_ACTIONS_PLAN'
    elif blocked:
        next_action='REVIEW_ACTIONS_BLOCKER';out.update(status='BLOCKED',reason='REQUIRED_ACTIONS_CHECK_PENDING')
    return dict(effect=effect,write_status='BLOCKED' if write_reason else 'READY' if effect else 'NOT_REQUESTED',
                write_reason=write_reason,withheld_paths=withheld,trigger=trigger,remaining_minutes=remaining,
                planned_minutes=reserved,remaining_after_plan=None if remaining is None else remaining-reserved,
                local_pending=local,blocked_checks=blocked,dispatch=False),next_action


class GitObservationError(ValueError):
    def __init__(self, stage, reason, exit_code=None):
        super().__init__(reason)
        self.stage, self.reason, self.exit_code = stage, reason, exit_code


def git_switch_plan(root, binding, review_pin):
    """Read-only native Git preflight for an independently reviewed switch.

    Target commit must already exist locally. Never configure a remote, fetch,
    reset, stash, clean or infer ownership of a staged partial transition.
    The existing authorized executor must recheck this plan and settle effects.
    """
    require(fields(binding, 'root_digest source_branch source_head target_branch target_head partial_ref')
            and digest_ok(review_pin) and digest(binding)==review_pin, 'switch binding')
    root=checked_dir(root)
    require(root_identity(root)==binding['root_digest'], 'switch root mismatch')
    require(all(isinstance(binding[k],str) and re.fullmatch(r'[0-9a-f]{40}',binding[k])
                for k in ('source_head','target_head')), 'switch commit identity')
    require(all(isinstance(binding[k],str) and re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_./-]{0,127}',binding[k])
                for k in ('source_branch','target_branch')), 'switch branch identity')
    partial=binding['partial_ref']
    require(partial is None or isinstance(partial,str) and 0<len(partial.strip())<=2048, 'partial attempt evidence')
    def stop(reason, **kw):
        return dict(status='BLOCKED',reason=reason,dispatch=False,**kw)
    if any(k in os.environ for k in ('GIT_DIR','GIT_WORK_TREE','GIT_INDEX_FILE','GIT_COMMON_DIR','GIT_OBJECT_DIRECTORY','GIT_ALTERNATE_OBJECT_DIRECTORIES','GIT_NAMESPACE','GIT_CONFIG_PARAMETERS','GIT_CONFIG_COUNT')):
        return stop('GIT_ENVIRONMENT_OVERRIDE')
    prefix=['git','--no-replace-objects','--no-optional-locks','-c','core.fsmonitor=false','-C',str(root)]
    def git(*args, ok=(0,)):
        try:
            proc=subprocess.run([*prefix,*args],capture_output=True,check=False,timeout=30)
        except subprocess.TimeoutExpired as exc:
            raise GitObservationError(args[0],'GIT_OBSERVATION_TIMEOUT') from exc
        except OSError as exc:
            raise GitObservationError(args[0],'GIT_OBSERVATION_UNAVAILABLE') from exc
        if proc.returncode not in ok:
            raise GitObservationError(args[0],'GIT_OBSERVATION_FAILED',proc.returncode)
        return proc
    def value(*args):return git(*args).stdout.decode('utf-8').strip()
    for k in ('source_branch','target_branch'):
        require(value('check-ref-format','--branch',binding[k])==binding[k], 'invalid branch')
    if Path(value('rev-parse','--show-toplevel')).resolve()!=root:
        return stop('GIT_ROOT_MISMATCH')
    source=binding['source_head'];target=binding['target_head'];branch=binding['target_branch']
    actual=value('rev-parse','--verify','HEAD^{commit}')
    symbol=git('symbolic-ref','-q','HEAD',ok=(0,1))
    if symbol.returncode or symbol.stdout.decode('utf-8').strip()!='refs/heads/'+binding['source_branch'] or actual!=source:
        return stop('SOURCE_HEAD_OR_BRANCH_CHANGED')
    if value('rev-parse','--verify',target+'^{commit}')!=target:
        return stop('TARGET_COMMIT_CHANGED')
    states=('MERGE_HEAD','CHERRY_PICK_HEAD','REVERT_HEAD','rebase-apply','rebase-merge','sequencer','BISECT_LOG')
    markers=value('rev-parse',*[arg for state in states for arg in ('--git-path',state)]).splitlines()
    require(len(markers)==len(states),'Git operation path observation')
    for state,path in zip(states,markers):
        marker=Path(path)
        if (marker if marker.is_absolute() else root/marker).exists():return stop('GIT_OPERATION_IN_PROGRESS',operation=state)
    if git('ls-files','-u','-z').stdout:return stop('UNMERGED_INDEX')
    # Skip-worktree and assume-unchanged entries defeat an exact worktree observation.
    if any(row[:2]!=b'H ' for row in git('ls-files','-v','-z').stdout.split(b'\0') if row):
        return stop('TRACKED_INPUT_VISIBILITY_UNCERTAIN')
    if git('diff','--quiet','--no-ext-diff','--no-textconv','--ignore-submodules=none','--',ok=(0,1)).returncode:
        return stop('UNSTAGED_TRACKED_CHANGES')
    index_source=git('diff','--cached','--quiet','--no-ext-diff','--no-textconv',source,'--',ok=(0,1)).returncode==0
    index_target=git('diff','--cached','--quiet','--no-ext-diff','--no-textconv',target,'--',ok=(0,1)).returncode==0
    if not index_source and (not index_target or partial is None):
        return stop('PARTIAL_ATTEMPT_REVIEW_REQUIRED' if index_target else 'STAGED_CHANGES_DIFFER_FROM_TARGET')
    ref=git('show-ref','--verify','--quiet','refs/heads/'+branch,ok=(0,1))
    if ref.returncode==0 and value('rev-parse','--verify','refs/heads/'+branch+'^{commit}')!=target:
        return stop('EXISTING_TARGET_BRANCH_DIFFERS')
    # No --track or remote-name guessing. The immutable local object is sufficient
    # even for single-branch clones. Keep Git's normal collision protections.
    if branch==binding['source_branch'] and source==target and index_source:
        return dict(status='NO_CHANGE',reason='ALREADY_AT_TARGET',dispatch=False,argv=[])
    args=['git','--no-replace-objects','switch','--no-guess','--no-overwrite-ignore']
    if ref.returncode==0:args.append(branch)
    else:
        args.extend(['--no-track','-c',branch,target])
    return dict(status='PLAN_READY',reason='CLEAN_BASE' if index_source else 'REVIEWED_PARTIAL_TARGET',
                argv=args,source_head=source,target_head=target,dispatch=False,requires_recheck=True)
