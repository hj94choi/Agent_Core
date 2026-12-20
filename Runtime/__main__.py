"""Explicit CLI for an eligible controller; no credentials or network access here."""
import argparse
import base64
import hashlib
import json
import os
import re
import sys
from pathlib import Path
from .checkpoint import (LocalStore, resolve, plan_prune, decode, LIMIT, raw,
                         empty, git_snapshot, git_postimages, transition, digest,
                         checked_dir, fields, ident, require, event_plan, resume_decision, Conflict,
                         get_task, settlement_required)
from .command_guard import render, run_python, actual_environment, select_command, source_plan, optimized_source_plan, failure_guidance, file_hash, git_switch_plan, GitObservationError


def pinned_snapshot(data, domain, head):
    """Transport supplies the complete inventory from one independently pinned commit."""
    require(fields(data, 'head index projects'), 'snapshot fields')
    require(isinstance(head, str) and re.fullmatch(r'[a-f0-9]{40}', head)
            and data['head'] == head, 'pinned commit mismatch')
    require(isinstance(data['projects'], dict), 'project inventory')
    if data['index'] is None:
        require(not data['projects'], 'missing index with project records')
        return empty(domain, 'git')
    require(isinstance(data['index'], str) and all(isinstance(v, str) for v in data['projects'].values()), 'snapshot bytes')
    state = git_snapshot(data['index'].encode('utf-8'), {k:v.encode('utf-8') for k,v in data['projects'].items()})
    require(state['domain'] == domain, 'Git domain mismatch')
    return state


def plan_remote(data, domain, head):
    require(fields(data, 'snapshot operation'), 'plan fields')
    s = pinned_snapshot(data['snapshot'], domain, head)
    op = data['operation']
    require(fields(op, 'expected_generation operation_id action expected_record args') and isinstance(op['args'], dict), 'operation fields')
    require(type(op['expected_generation']) is int, 'invalid generation')
    if op['expected_generation'] != s['generation']:
        raise Conflict('stale generation')
    if op['action']=='save':
        args=op['args']
        old=get_task(s,args['project_id'],args['task_id'])
        require(not settlement_required(old,args['record']), 'settlement requires git-event-plan')
    n = transition(s, op['expected_generation'], op['operation_id'], op['action'], expected_record=op['expected_record'], **op['args'])
    return dict(base=head, expected_generation=s['generation'], generation=n['generation'],
                last_sequence=n['last_sequence'], operation_id=op['operation_id'],
                state_digest=digest(n), changed=n!=s,
                postimages={k:v.decode('ascii') for k,v in git_postimages(n).items()} if n!=s else {})


def delivery_artifact(root, prepared, review_pin, observation, observation_pin):
    """Export the exact reviewed UPDATE or VERIFY entrypoint, not console text.

    This is a read-only byte handoff; native parsing, interactive console behavior,
    script authorization, legacy exit and actual effects remain independently
    verified by the caller on the specific destination host.
    """
    out=render(root,prepared,review_pin,observation,observation_pin)
    if out['status']!='PASS':
        result=dict(status=out['status'],reason=out['reason'],dispatch=False,
                    **failure_guidance(out['reason']))
        # These two review dispositions are reached only after both pins and
        # the observation/contract shape have been checked by review().
        if out['reason'] in {'required check failed','required evidence missing',
                              'update lifecycle evidence missing'}:
            checks=observation['checks']
            result['unresolved_checks']={k:(checks[k] if isinstance(checks.get(k),str) and
                checks[k] in {'FAIL','BLOCKED','UNVERIFIED','NOT_RUN'} else 'UNVERIFIED')
                for k in sorted(prepared['contract']['required_checks']) if checks.get(k)!='PASS'}
            result['next_action']='VERIFY_OR_REPAIR_UNRESOLVED_CHECKS'
        return result
    c=prepared['contract']
    # A separately reviewed VERIFY artifact can gather missing evidence without
    # pretending that the UPDATE is eligible. This is transport, never dispatch.
    # Transport an existing entrypoint in its reviewed runtime. Never translate
    # a denied script to a different interpreter or synthesize an equivalent.
    suffixes={'powershell':('.ps1',), 'cmd':('.cmd','.bat'), 'python':('.py',)}
    if c['operation'] not in {'UPDATE','VERIFY'} or not c['entrypoint'].lower().endswith(suffixes.get(c['runtime'],())):
        return dict(status='UNVERIFIED',reason='reviewed UPDATE or VERIFY entrypoint required',dispatch=False)
    root=checked_dir(root)
    path=c['entrypoint']; expected=c['inputs'][path]
    try:
        if file_hash(root,path)!=expected:
            return dict(status='FAIL',reason='input changed',dispatch=False)
        with (root/path).open('rb') as stream:
            content=stream.read(LIMIT//2+1)
        if len(content)>LIMIT//2:
            return dict(status='UNVERIFIED',reason='delivery artifact exceeds size bound',dispatch=False)
        if hashlib.sha256(content).hexdigest()!=expected or file_hash(root,path)!=expected:
            return dict(status='FAIL',reason='input changed',dispatch=False)
    except FileNotFoundError:
        return dict(status='FAIL',reason='required input missing',dispatch=False)
    except (OSError,ValueError):
        return dict(status='UNVERIFIED',reason='delivery input could not be verified',dispatch=False)
    # Only these exact bytes may be handed off as a file within the approved scope.
    # No generated shell text or claim of execution/production eligibility.
    return dict(status='ARTIFACT_READY',review_status='PASS',dispatch=False,
                native_acceptance='UNVERIFIED',operation=c['operation'],runtime=c['runtime'],
                source_identity=c['source_identity'],
                review_digest=review_pin,observation_digest=observation_pin,
                entrypoint=path,sha256=expected,inputs=c['inputs'],
                parameters=prepared['parameters'],privilege=c['privilege'],
                content_base64=base64.b64encode(content).decode('ascii'))


def context_plan(data):
    """Resolve exact canonical text once per retained blob, not once per turn.

    current_blob must come from current independently verified canonical metadata;
    retained_blob means the caller actually still has verified full text in scope.
    No cache storage, retrieval, implicit authority, or cross-chat persistence.
    """
    require(fields(data,'current_blob retained_blob text'), 'context input fields')
    current=data['current_blob']; retained=data['retained_blob']; text=data['text']
    require(isinstance(current,str) and re.fullmatch(r'[a-f0-9]{40}',current)
            and (retained is None or isinstance(retained,str) and re.fullmatch(r'[a-f0-9]{40}',retained)), 'context blob identity')
    if text is None:
        return dict(status='REUSE' if retained==current else 'FETCH_REQUIRED',blob=current)
    require(isinstance(text,str) and 0<len(text)<=200000, 'context text bounds')
    content=text.encode('utf-8')
    require(hashlib.sha1(b'blob '+str(len(content)).encode('ascii')+b'\0'+content).hexdigest()==current, 'context identity mismatch')
    version=re.findall(r'^\*\*Version:\*\* ([0-9]+\.[0-9]+\.[0-9]+)$',text,re.M)
    require(len(version)==1,'invalid canonical version')
    if retained==current:
        return dict(status='REUSE',blob=current,version=version[0])
    return dict(status='REFRESH',blob=current,version=version[0])


def main():
    p=argparse.ArgumentParser()
    p.add_argument('action',choices=['resolve','prune','guard-render','git-resolve','git-plan','guard-run','host-observe','guard-select','source-plan','git-event-plan','git-resume','checkpoint-save','resume','context-plan','git-switch-plan'])
    p.add_argument('--root',type=Path)
    p.add_argument('--domain')
    p.add_argument('--mode',choices=['git','local'])
    p.add_argument('--project')
    p.add_argument('--task')
    p.add_argument('--now')
    p.add_argument('--sequence',type=int)
    p.add_argument('--review-pin')
    p.add_argument('--observation-pin')
    p.add_argument('--head')
    p.add_argument('--current-pin')
    p.add_argument('--state-root',type=Path)
    p.add_argument('--attempt')
    p.add_argument('--dispatch-id')
    p.add_argument('--expected-generation',type=int)
    p.add_argument('--delivery',action='store_true',help='export exact reviewed UPDATE or VERIFY entrypoint; not execution approval')
    p.add_argument('--progress',action='store_true',help='emit bounded child progress on stderr; stdout remains terminal JSON')
    a=p.parse_args()
    if a.progress and a.action!='guard-run':
        p.error('--progress requires guard-run')
    if a.delivery and a.action!='guard-render':
        p.error('--delivery requires guard-render')
    def payload():
        return decode(sys.stdin.buffer.read(LIMIT+1))
    def emit(out):
        print(json.dumps(out,ensure_ascii=True,sort_keys=True))
    if a.action=='context-plan':
        out=context_plan(payload());emit(out)
        return 2 if out['status']=='FETCH_REQUIRED' else 0
    if a.action=='source-plan':
        if not a.review_pin or not a.current_pin:
            p.error('independent review and current inventory pins required')
        data=payload()
        require(fields(data,'reviewed current') or fields(data,'reviewed current verification'),'source plan input fields')
        if 'verification' in data:
            require(a.observation_pin,'independent verification inventory pin required')
            out=optimized_source_plan(data['reviewed'],data['current'],a.review_pin,a.current_pin,data['verification'],a.observation_pin)
        else:
            out=source_plan(data['reviewed'],data['current'],a.review_pin,a.current_pin)
        emit(out)
        return 0 if out['status'] in {'PLAN_READY','NO_CHANGE','ISOLATED_REVIEW'} else 2
    if a.action in {'git-resolve','git-plan','git-event-plan','git-resume'}:
        if not a.domain or not a.head or a.root or a.mode or a.state_root:
            p.error('pinned --head and --domain required; no local storage arguments')
        if a.task and not a.project:
            p.error('--task requires --project')
        data=payload()
        if a.action=='git-plan':
            emit(plan_remote(data,a.domain,a.head));return 0
        if a.action=='git-event-plan':
            require(fields(data,'snapshot event operation') or fields(data,'snapshot event operation observation'),'event input fields')
            s=pinned_snapshot(data['snapshot'],a.domain,a.head)
            n=event_plan(s,data['event'],data['operation'],observation=data.get('observation'),observation_pin=a.observation_pin,now=a.now)
            emit(dict(base=a.head,expected_generation=s['generation'],generation=n['generation'],last_sequence=n['last_sequence'],state_digest=digest(n),changed=n!=s,postimages={k:v.decode('ascii') for k,v in git_postimages(n).items()} if n!=s else {}));return 0
        if a.action=='git-resume':
            require(a.now and a.observation_pin and fields(data,'snapshot observation'),'resume observation required')
            s=pinned_snapshot(data['snapshot'],a.domain,a.head)
            out=resume_decision(s,data['observation'],a.observation_pin,a.now,explicit=(a.project,a.task) if a.project else None,sequence=a.sequence)
            emit(out);return 0 if out['status'] in {'READY','COMPLETE','HISTORICAL_REFERENCE'} else 2
        s=pinned_snapshot(data,a.domain,a.head)
        emit(dict(head=a.head,generation=s['generation'],last_sequence=s['last_sequence'],state_digest=digest(s),selection=resolve(s,explicit=(a.project,a.task) if a.project else None,sequence=a.sequence)))
        return 0
    if not a.root:
        p.error('--root required')
    if a.action=='host-observe':
        emit(actual_environment(a.root));return 0
    if a.action=='git-switch-plan':
        require(a.review_pin,'independent switch review pin required')
        try:
            out=git_switch_plan(a.root,payload(),a.review_pin)
        except GitObservationError as exc:
            out=dict(status='UNVERIFIED',reason=exc.reason,stage=exc.stage,exit_code=exc.exit_code,dispatch=False)
        emit(out)
        return 0 if out['status'] in {'PLAN_READY','NO_CHANGE'} else 2
    if a.action=='guard-select':
        if not a.review_pin:
            p.error('independent logical operation binding pin required')
        data=payload();require(fields(data,'candidates binding') and digest(data['binding'])==a.review_pin,'operation binding pin mismatch')
        out=select_command(a.root,data['candidates'],data['binding']);emit(out);return 0 if out['status']=='PASS' else 2
    if a.action in {'guard-render','guard-run'}:
        if not a.review_pin or not a.observation_pin:
            p.error('independent review and observation pins required')
        data=payload()
        require(fields(data,'prepared observation'),'guard input fields')
        if a.action=='guard-render':
            if a.delivery:
                out=delivery_artifact(a.root,data['prepared'],a.review_pin,data['observation'],a.observation_pin)
                emit(out);return 0 if out['status']=='ARTIFACT_READY' else 1 if out['status']=='FAIL' else 2
            out=render(a.root,data['prepared'],a.review_pin,data['observation'],a.observation_pin)
            emit(out);return 0 if out['status']=='PASS' else 1
        if not all((a.domain,a.project,a.task,a.attempt,a.dispatch_id,a.now,a.state_root)) or a.mode!='local' or a.expected_generation is None:
            p.error('guard-run requires local mode, state root, explicit task, attempt, dispatch, time and generation')
        if os.name!='posix':
            emit(dict(status='UNVERIFIED',reason='native host adapter not verified',exit_code=None,**failure_guidance('native host adapter not verified')));return 2
        require(ident(a.attempt) and ident(a.dispatch_id),'attempt or dispatch ID')
        st=LocalStore(a.state_root,a.domain,'local')
        # Log path is owned by this exact dispatch; no overwrite of earlier evidence.
        log_path=checked_dir(a.state_root)/('dispatch-'+a.dispatch_id+'.log')
        with os.fdopen(os.open(log_path,os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600),'wb') as log:
            out=run_python(a.root,data['prepared'],a.review_pin,data['observation'],a.observation_pin,
                store=st,project_id=a.project,task_id=a.task,attempt_id=a.attempt,expected_generation=a.expected_generation,
                dispatch_id=a.dispatch_id,now=a.now,log=log,
                progress=(lambda event: print(json.dumps(event,sort_keys=True),file=sys.stderr,flush=True)) if a.progress else None)
        emit(out)
        return 0 if out['status']=='PASS' else 1 if out['status']=='FAIL' else 2
    if not a.domain or not a.mode:
        p.error('--domain and --mode required')
    if a.task and not a.project:
        p.error('--task requires --project')
    if a.action=='prune' and not a.now:
        p.error('--now required')
    if a.action=='checkpoint-save':
        require(a.mode=='local','native checkpoint-save is local only')
        data=payload();require(fields(data,'event operation') or fields(data,'event operation observation'),'event input fields')
        store=LocalStore(a.root,a.domain,a.mode);s=store.load();op=data['operation'];post=event_plan(s,data['event'],op,observation=data.get('observation'),observation_pin=a.observation_pin,now=a.now)
        if post!=s:
            actual=store.apply(op['expected_generation'],op['operation_id'],'save',expected_record=op['expected_record'],**op['args'])
            require(actual==post,'event postimage mismatch')
        require(store.load()==post,'event readback changed')
        emit(dict(status='PASS',generation=post['generation'],last_sequence=post['last_sequence'],changed=post!=s,state_digest=digest(post)));return 0
    s=LocalStore(a.root,a.domain,a.mode).load()
    if a.action=='resume':
        require(a.now and a.observation_pin,'resume observation required')
        out=resume_decision(s,payload(),a.observation_pin,a.now,explicit=(a.project,a.task) if a.project else None,sequence=a.sequence)
        emit(out);return 0 if out['status'] in {'READY','COMPLETE','HISTORICAL_REFERENCE'} else 2
    result=resolve(s,explicit=(a.project,a.task) if a.project else None,sequence=a.sequence) if a.action=='resolve' else plan_prune(s,a.now)
    emit(result)

if __name__=='__main__':
    try:
        sys.exit(main())
    except (OSError,ValueError,KeyError,TypeError) as exc:
        reason=type(exc).__name__
        guidance=failure_guidance(reason)
        if isinstance(exc,Conflict):
            guidance=dict(reason_code='CONFLICT',next_action='RELOAD_AND_RECONCILE',automatic_retry=False)
        print(json.dumps({'status':'BLOCKED' if isinstance(exc,(Conflict,FileExistsError)) else 'UNVERIFIED','reason':reason,**guidance}),file=sys.stderr)
        sys.exit(2)
