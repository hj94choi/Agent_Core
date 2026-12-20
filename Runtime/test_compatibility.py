"""Focused regressions for path and named unittest compatibility; no host rollout."""
import copy
import hashlib
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from . import checkpoint as cp, command_guard as cg

CASE='_project.tests.test_ui.StateTest.test_identity'
ENTRY='_project/tests/test_ui.py'
NOW='2026-12-08T00:00:00Z'
SCRIPT=b'import unittest\nclass StateTest(unittest.TestCase):\n    def test_identity(self):\n        self.assertEqual(2+2,4)\n    def test_not_selected(self):\n        self.fail("unexpected test")\n'


class CompatibilityTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name).resolve()/'source'
        self.root.mkdir()
        self.state=Path(self.temp.name).resolve()/'state'
        self.state.mkdir(mode=0o700)
        self.file(ENTRY,SCRIPT)
        self.scope={'allowed':['named read-only fixture test'],'excluded':['production']}
        self.contract=dict(schema=1,command_id='native-test',version='1',operation='VERIFY',project_id='fixture',source_identity='a'*40,scope_digest=cp.digest(self.scope),authority_ref='fixture-review',entrypoint=ENTRY,inputs={ENTRY:hashlib.sha256(SCRIPT).hexdigest()},runtime='python-unittest',hosts=[sys.platform],privilege='NORMAL',parameter_schema=['unittest_case'],required_checks=['authority','source','host','scope','recovery','imports'],regression_refs=['compatibility'])

    def file(self,path,data):
        p=self.root/path
        p.parent.mkdir(parents=True,exist_ok=True)
        p.write_bytes(data)
        return p

    def prepared(self,contract=None,case=CASE):
        c=contract or self.contract
        p=cg.prepare(c,[case]);pin=cp.digest(p);env=cg.actual_environment(self.root)
        obs=dict(review_digest=pin,source_identity=c['source_identity'],root_digest=env['root_digest'],host=env['host'],token=env['token'],checks={k:'PASS' for k in c['required_checks']},inputs=c['inputs'].copy())
        return p,pin,obs,cp.digest(obs)

    def check(self,contract=None):
        return cg.render(self.root,*self.prepared(contract))

    def test_path_component_and_id_boundary(self):
        self.assertEqual(cg.file_hash(self.root,ENTRY),hashlib.sha256(SCRIPT).hexdigest())
        self.file('_project/__init__.py',b'')
        self.assertEqual(cg.file_hash(self.root,'_project/__init__.py'),hashlib.sha256(b'').hexdigest())
        self.assertFalse(cp.ident('_project'))
        for name in ('/x','../x','_project/../x','_project//x','C:/x','_project\\x','./x','_project/x:ads','_project/CON.py','_project/name.','_project/x '):
            with self.subTest(name=name),self.assertRaises(ValueError):cg.file_hash(self.root,name)

    @unittest.skipUnless(os.name=='posix','POSIX link fixture')
    def test_link_and_hardlink_refused(self):
        target=self.root/ENTRY
        (self.root/'_link').symlink_to(target)
        (self.root/'_dir').symlink_to(target.parent,target_is_directory=True)
        for name in ('_link','_dir/test_ui.py'):
            with self.subTest(name=name),self.assertRaises(ValueError):cg.file_hash(self.root,name)
        os.link(target,self.root/'_hard')
        with self.assertRaises(ValueError):cg.file_hash(self.root,ENTRY)

    def test_only_named_pinned_case(self):
        self.assertEqual(self.check()['status'],'PASS')
        for case in ('-m','-v','unittest','_project.tests.test_ui','_project.tests.test_ui.StateTest','_project.tests.test_other.StateTest.test_identity',CASE+' --help',CASE+';x',CASE+'.more'):
            with self.subTest(case=case),self.assertRaises(ValueError):cg.prepare(self.contract,[case])
        for changes in ({'operation':'BUILD'},{'parameter_schema':['token']},{'runtime':'python'},{'required_checks':['authority','source','host','scope','recovery']}):
            with self.subTest(changes=changes),self.assertRaises(ValueError):cg.prepare(dict(self.contract,**changes),[CASE])

    def test_import_layout_and_pins(self):
        init=self.file('_project/__init__.py',b'')
        self.assertNotEqual(self.check()['status'],'PASS')
        self.contract['inputs']['_project/__init__.py']=hashlib.sha256(b'').hexdigest()
        self.assertEqual(self.check()['status'],'PASS')
        init.write_bytes(b'# changed')
        self.assertEqual(self.check()['status'],'FAIL')
        init.write_bytes(b'')
        for path in ('unittest.py','argparse.py','_project.py','_project/tests.py','_project/tests/test_ui/__init__.py','_project/tests/test_ui.pyc','_project/__init__.so','_project/tests/__pycache__/test_ui.pyc'):
            with self.subTest(path=path):
                item=self.file(path,b'')
                self.assertNotEqual(self.check()['status'],'PASS')
                item.unlink()
                parent=item.parent
                while parent!=self.root and not any(parent.iterdir()):
                    parent.rmdir();parent=parent.parent
        p,pin,obs,_=self.prepared();obs['checks'].pop('imports')
        self.assertEqual(cg.render(self.root,p,pin,obs,cp.digest(obs))['status'],'UNVERIFIED')

    def test_selection_binding_and_old_contract(self):
        p,pin,obs,op=self.prepared()
        binding={k:self.contract[k] for k in 'command_id operation project_id source_identity scope_digest authority_ref privilege required_checks parameter_schema'.split()}
        binding['parameters']=[CASE]
        variant=dict(prepared=p,review_pin=pin,observation=obs,observation_pin=op)
        out=cg.select_command(self.root,[variant],binding)
        if os.name == 'posix':
            self.assertEqual((out['status'],out['review_pin'],out['dispatch']),('PASS',pin,False))
        else:
            self.assertEqual((out['status'], out['dispatch']), ('UNVERIFIED', False))
            self.assertEqual(out['rejected'][0]['reason_code'], 'ADAPTER_UNVERIFIED')
        win=dict(self.contract,hosts=['win32'])
        wp,wr,wo,_=self.prepared(win);wo.update(host='win32',token='elevated')
        wv=dict(prepared=wp,review_pin=wr,observation=wo,observation_pin=cp.digest(wo))
        with patch.object(cg,'actual_environment',return_value=dict(host='win32',token='elevated',root_digest=obs['root_digest'],native_adapter='UNVERIFIED')):
            refused=cg.select_command(self.root,[wv],binding)
            self.assertEqual(refused['rejected'][0]['reason_code'],'ADAPTER_UNVERIFIED')
        # Model only the platform gate; no Windows host execution is claimed.
        with patch.object(cg,'render',return_value={'status':'PASS','runtime':'python-unittest'}),patch.object(cg.os,'name','nt'),patch.object(cg.subprocess,'Popen') as launch:
            refused=cg.run_python(self.root,wp,wr,wo,cp.digest(wo),store=None,project_id='fixture',task_id='test',attempt_id='attempt',expected_generation=0,dispatch_id='win',now=NOW,log=None)
            self.assertEqual(refused['reason_code'],'ADAPTER_UNVERIFIED');launch.assert_not_called()
        old=dict(self.contract,runtime='python',parameter_schema=['token'],required_checks=['authority','source','host','scope','recovery'])
        with self.assertRaises(ValueError):cg.prepare(old,['-m'])
        oldp,oldpin,oldobs,oldop=self.prepared(old,'hello')
        self.assertEqual(cg.render(self.root,oldp,oldpin,oldobs,oldop)['runtime'],'python')
        with self.assertRaises(ValueError):cg.select_command(self.root,[dict(prepared=oldp,review_pin=oldpin,observation=oldobs,observation_pin=oldop)],binding)

    @unittest.skipUnless(os.name=='posix','POSIX-only guarded execution')
    def test_actual_named_case_claim_and_replay(self):
        p,pin,obs,op=self.prepared()
        st=cp.LocalStore(self.state,'compat','local')
        r=dict(objective='module compatibility',scope=self.scope,authority_ref=self.contract['authority_ref'],source=dict(mode='local',identity=self.contract['source_identity'],standards_digest='b'*64),host_requirements=['NORMAL'],status='IN_PROGRESS',completed=[],pending=['verify'],evidence_refs=[],attempt=dict(id='attempt',state='PENDING',operation_digest=pin,expected_effect='one selected test',observed_effect_ref=None),next_action='verify',command_refs=[pin],updated_at=NOW,accepted=None,protected=False,retained=True,revision=0,sequence=0,previous_digest=None)
        s=st.apply(0,'start','save',project_id='fixture',task_id='test',record=r)
        params=dict(store=st,project_id='fixture',task_id='test',attempt_id='attempt',now=NOW)
        # Verify current host token mismatch and missing import check block before claim.
        bad=copy.deepcopy(obs);bad['token']='non_elevated' if obs['token']=='elevated' else 'elevated'
        with tempfile.TemporaryFile() as log:
            refusal=cg.run_python(self.root,p,pin,bad,cp.digest(bad),expected_generation=s['generation'],dispatch_id='wrong-token',log=log,**params)
        self.assertEqual(refusal['status'],'UNVERIFIED');self.assertEqual(st.load(),s)
        actual=[];popen=cg.subprocess.Popen
        def observed(args,**kw):
            self.assertEqual(cp.get_task(st.load(),'fixture','test')['attempt']['state'],'UNKNOWN')
            self.assertEqual(args,[sys.executable,'-E','-S','-B','-m','unittest','-v',CASE])
            self.assertIs(kw['shell'],False)
            actual.append(args);return popen(args,**kw)
        with patch.object(cg.subprocess,'Popen',side_effect=observed),tempfile.TemporaryFile() as log:
            result=cg.run_python(self.root,p,pin,obs,op,expected_generation=s['generation'],dispatch_id='dispatch',log=log,**params)
            log.seek(0);output=log.read().decode()
            self.assertEqual(result['exit_code'],0,output)
            self.assertIn('Ran 1 test',output);self.assertIn('OK',output)
            self.assertEqual(result['status'],'UNVERIFIED')
            self.assertEqual(result['effect'],'UNVERIFIED')
            after=st.load();self.assertEqual(cp.get_task(after,'fixture','test')['attempt']['state'],'UNKNOWN')
            replay=cg.run_python(self.root,p,pin,obs,op,expected_generation=after['generation'],dispatch_id='replay',log=log,**params)
            self.assertEqual(replay['reason_code'],'ATTEMPT_NOT_PENDING')
            self.assertEqual(st.load(),after)
        self.assertEqual(len(actual),1)
        self.assertEqual((self.root/ENTRY).read_bytes(),SCRIPT)
        self.assertFalse(st.lock.exists())


if __name__=='__main__':
    unittest.main()
