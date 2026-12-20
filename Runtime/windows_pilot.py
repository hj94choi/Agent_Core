"""Explicit Windows synthetic-only adapter; no generic Windows dispatch or ACL changes."""
from __future__ import annotations

import hashlib
import os
import re
import stat
from pathlib import Path

from . import checkpoint as cp

DOMAIN = 'windows-pilot'
PROJECT = 'windows-fixture'
TASK = 'verify'
ATTEMPT = 'fixture-attempt'
AUTHORITY = 'rev289-synthetic-only'
SCOPE = {'allowed': ['synthetic-marker'], 'excluded': ['project-data', 'network', 'installation', 'privilege-change']}
FIXTURE = b'import os\nfrom pathlib import Path\nwith Path("effect.txt").open("xb") as f:\n    f.write(b"fixture\\n")\n    f.flush()\n    os.fsync(f.fileno())\n'
SOURCE = hashlib.sha256(FIXTURE).hexdigest()
CHECKS = ['authority', 'source', 'host', 'scope', 'recovery']
SYSTEM = 'S-1-5-18'
ADMINS = 'S-1-5-32-544'
OWNER_RIGHTS = 'S-1-3-4'
# Includes file/directory write/delete, discretionary security changes and generic writes.
WRITE_MASK = 0x50000000 | 0x02000000 | 0x000D0000 | 0x00000156


def fixture_contract():
    return dict(schema=1, command_id='synthetic-verify', version='1', operation='VERIFY',
                project_id=PROJECT, source_identity=SOURCE, scope_digest=cp.digest(SCOPE),
                authority_ref=AUTHORITY, entrypoint='fixture.py', inputs={'fixture.py': SOURCE},
                runtime='python', hosts=['win32', 'linux'], privilege='NORMAL', parameter_schema=[],
                required_checks=CHECKS.copy(), regression_refs=['windows-pilot-synthetic'])


def check_record(record):
    cp.require(record['objective']=='synthetic Windows adapter verification' and record['scope']==SCOPE
               and record['authority_ref']==AUTHORITY and record['source']=={'mode':'local','identity':SOURCE,'standards_digest':'b'*64}
               and record['protected'] is False and record['accepted'] is None, 'non-pilot record')
    a = record['attempt']
    cp.require(isinstance(a,dict) and a['id']==ATTEMPT and a['operation_digest']==cp.digest({'contract':fixture_contract(),'parameters':[]})
               and a['expected_effect']=='one synthetic marker', 'non-pilot attempt')


def check_acl(owner, entries, user, token, *, private_file=False, profile_ancestor=False):
    """Conservative ACL policy over observed ordinary allow/deny ACEs; no ACL writes."""
    cp.require(token in {'elevated','non_elevated'} and isinstance(user,str) and user.startswith('S-1-'), 'token identity unknown')
    cp.require(not (profile_ancestor and private_file), 'profile exception is directory-only')
    owners={user} | ({ADMINS} if token=='elevated' else set())
    if profile_ancestor:
        owners.add(SYSTEM)
    cp.require(owner in owners, 'pilot ownership not verified')
    trusted={user,SYSTEM,ADMINS}
    cp.require(bool(entries), 'empty or absent DACL')
    for kind, flags, mask, sid in entries:
        cp.require(kind in (0,1), 'unsupported ACL entry')
        # INHERIT_ONLY ACEs do not apply to this object. Each created descendant is checked.
        # OWNER RIGHTS represents this object's actual owner, not an additional group.
        # Resolve only after the existing owner-eligibility check above.
        effective_sid=owner if sid==OWNER_RIGHTS else sid
        if kind==1 or flags & 0x08 or effective_sid in trusted:
            continue
        cp.require(not private_file and not mask & WRITE_MASK, 'untrusted ACL grant')


class WindowsSecurity:
    """Read actual token SID and owner/DACL using documented Win32 APIs."""
    def __init__(self, root):
        cp.require(os.name=='nt' and re.fullmatch(r'[A-Za-z]:',root.drive) is not None, 'local Windows drive required')
        import ctypes as C
        from ctypes import wintypes as W
        from .command_guard import actual_environment
        self.C=C; self.W=W
        k=C.WinDLL('kernel32',use_last_error=True); a=C.WinDLL('advapi32',use_last_error=True)
        self.k=k; self.a=a
        def bind(lib,name,types,result):
            fn=getattr(lib,name); fn.argtypes=types; fn.restype=result
        V=C.c_void_p; P=C.POINTER
        bind(k,'GetDriveTypeW',[W.LPCWSTR],W.UINT)
        bind(k,'GetVolumeInformationW',[W.LPCWSTR,W.LPWSTR,W.DWORD,P(W.DWORD),P(W.DWORD),P(W.DWORD),W.LPWSTR,W.DWORD],W.BOOL)
        bind(k,'GetCurrentProcess',[],W.HANDLE)
        bind(k,'CloseHandle',[W.HANDLE],W.BOOL)
        bind(k,'LocalFree',[V],V)
        bind(a,'OpenProcessToken',[W.HANDLE,W.DWORD,P(W.HANDLE)],W.BOOL)
        bind(a,'GetTokenInformation',[W.HANDLE,C.c_int,V,W.DWORD,P(W.DWORD)],W.BOOL)
        bind(a,'ConvertSidToStringSidW',[V,P(V)],W.BOOL)
        bind(a,'IsValidSid',[V],W.BOOL)
        bind(a,'GetLengthSid',[V],W.DWORD)
        bind(a,'GetNamedSecurityInfoW',[W.LPWSTR,C.c_int,W.DWORD,P(V),P(V),P(V),P(V),P(V)],W.DWORD)
        bind(a,'GetAclInformation',[V,V,W.DWORD,C.c_int],W.BOOL)
        bind(a,'IsValidAcl',[V],W.BOOL)
        bind(a,'GetAce',[V,W.DWORD,P(V)],W.BOOL)
        flags=W.DWORD()
        cp.require(k.GetDriveTypeW(root.anchor)==3 and k.GetVolumeInformationW(root.anchor,None,0,None,None,C.byref(flags),None,0)
                   and flags.value & 0x8, 'fixed ACL-capable volume required')
        self.token=actual_environment(root)['token']
        cp.require(self.token in {'elevated','non_elevated'}, 'token unknown')
        handle=W.HANDLE(); length=W.DWORD()
        if not a.OpenProcessToken(k.GetCurrentProcess(),8,C.byref(handle)):
            raise OSError('TOKEN_QUERY_FAILED')
        try:
            a.GetTokenInformation(handle,1,None,0,C.byref(length))
            cp.require(0<length.value<=65536,'invalid token user length')
            buf=C.create_string_buffer(length.value)
            if not a.GetTokenInformation(handle,1,buf,length.value,C.byref(length)):
                raise OSError('TOKEN_QUERY_FAILED')
            self.user=self.sid(C.cast(buf,P(V))[0])  # TOKEN_USER starts with SID_AND_ATTRIBUTES.Sid
        finally:
            k.CloseHandle(handle)

    def sid(self, address):
        C=self.C; a=self.a; out=C.c_void_p()
        cp.require(bool(address) and a.IsValidSid(address), 'invalid SID')
        if not a.ConvertSidToStringSidW(address,C.byref(out)):
            raise OSError('SID_QUERY_FAILED')
        try:
            return C.wstring_at(out)
        finally:
            self.k.LocalFree(out)

    def verify(self, path, *, private_file=False, profile_ancestor=False):
        if profile_ancestor:
            cp.require(not private_file and path==cp.checked_dir(Path(os.environ['USERPROFILE'])), 'profile exception outside exact ancestor')
        C=self.C; W=self.W; a=self.a
        owner=C.c_void_p(); dacl=C.c_void_p(); sd=C.c_void_p()
        rc=a.GetNamedSecurityInfoW(str(path),1,5,C.byref(owner),None,C.byref(dacl),None,C.byref(sd))
        if rc:
            raise OSError('ACL_QUERY_FAILED')
        try:
            cp.require(bool(owner.value) and bool(dacl.value) and a.IsValidAcl(dacl), 'null or invalid DACL')
            info=(W.DWORD*3)()  # ACL_SIZE_INFORMATION
            cp.require(a.GetAclInformation(dacl,info,C.sizeof(info),2) and info[0]<=4096, 'ACL inspection failed')
            entries=[]
            for i in range(info[0]):
                ace=C.c_void_p()
                cp.require(a.GetAce(dacl,i,C.byref(ace)) and bool(ace.value), 'ACE inspection failed')
                header=C.string_at(ace,4); kind,flags=header[:2]; size=int.from_bytes(header[2:4],'little')
                cp.require(kind in (0,1) and 16<=size<=65535, 'unsupported ACL entry')
                mask=int.from_bytes(C.string_at(ace.value+4,4),'little')
                sid=ace.value+8
                cp.require(a.IsValidSid(sid) and 8+a.GetLengthSid(sid)<=size, 'invalid ACE SID')
                entries.append((kind,flags,mask,self.sid(sid)))
            check_acl(self.sid(owner),entries,self.user,self.token,private_file=private_file,profile_ancestor=profile_ancestor)
        finally:
            if sd.value:
                self.k.LocalFree(sd)


def pilot_parent():
    cp.require(os.name=='nt', 'Windows host required')
    home=cp.checked_dir(Path(os.environ['USERPROFILE']))
    security=WindowsSecurity(home)
    security.verify(home,profile_ancestor=True)
    current=home
    for name in ('Projects','Verification','Agent_Core','Rev290_Windows_Pilot'):
        parent=current; current=current/name
        if not current.exists():
            cp.require(name!='Projects', 'approved Projects root missing')
            security.verify(parent,profile_ancestor=(parent==home))
            current.mkdir()
        cp.checked_dir(current); security.verify(current)
    return current


class WindowsPilotStore(cp.LocalStore):
    """Only fresh, synthetic verification workspaces; no production state or dispatch."""
    def __init__(self, root):
        cp.require(os.name=='nt', 'Windows host required')
        root=cp.checked_dir(root)
        home=cp.checked_dir(Path(os.environ['USERPROFILE']))
        parent=home/'Projects'/'Verification'/'Agent_Core'/'Rev290_Windows_Pilot'
        cp.require(root.parent==parent and re.fullmatch(r'run-[a-f0-9]{32}',root.name) is not None,'outside synthetic pilot workspace')
        super().__init__(root,DOMAIN,'local')
        self.home=home
        self.identity=self.root.stat()
        self._write_preflight()

    def _write_preflight(self):
        cp.checked_dir(self.root)
        now=self.root.stat()
        cp.require(now.st_ino!=0 and (now.st_dev,now.st_ino)==(self.identity.st_dev,self.identity.st_ino), 'root identity changed')
        security=WindowsSecurity(self.root)
        security.verify(self.home,profile_ancestor=True)
        for path in reversed((self.root,*[p for p in self.root.parents if p!=self.home and self.home in p.parents])):
            security.verify(path)
        return security

    def _verify_state_file(self,path,info):
        current=path.lstat()
        cp.require(path.parent==self.root and path.resolve()==path and stat.S_ISREG(current.st_mode)
                   and current.st_nlink==1 and current.st_ino!=0 and not getattr(current,'st_file_attributes',0)&0x400
                   and (current.st_dev,current.st_ino)==(info.st_dev,info.st_ino), 'unsafe pilot file')
        WindowsSecurity(self.root).verify(path,private_file=True)

    def _retain_uncertain_lock(self):
        return True

    def load(self):
        self._write_preflight()
        state=super().load()
        cp.require(set(state['projects']) <= {PROJECT},'non-pilot state')
        if PROJECT in state['projects']:
            project=state['projects'][PROJECT]
            cp.require(set(project['tasks'])=={TASK} and all(h['task_id']==TASK for h in project['history'].values()),'non-pilot state')
            for record in [project['tasks'][TASK],*[h['record'] for h in project['history'].values()]]:
                check_record(record)
        return state

    def apply(self,expected_generation,operation_id,action,*,fresh=False,**args):
        cp.require(action=='save' and args.get('project_id')==PROJECT and args.get('task_id')==TASK,'non-pilot operation')
        check_record(args['record'])
        return super().apply(expected_generation,operation_id,action,fresh=fresh,**args)

    def verify_dispatch(self,root,prepared,project_id,task_id,attempt_id,dispatch_id,log):
        cp.require(cp.checked_dir(root)==self.root and prepared=={'contract':fixture_contract(),'parameters':[]}
                   and (project_id,task_id,attempt_id)==(PROJECT,TASK,ATTEMPT) and cp.ident(dispatch_id),'non-pilot command')
        security=self._write_preflight()
        fixture=self.root/'fixture.py'
        self._verify_state_file(fixture,fixture.lstat())
        cp.require(fixture.read_bytes()==FIXTURE,'fixture changed')
        path=self.root/('dispatch-'+dispatch_id+'.log')
        self._verify_state_file(path,os.fstat(log.fileno()))
        cp.require(Path(log.name)==path,'log identity changed')
        return security.token
