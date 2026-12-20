"""Actual CLI process and exact file transport; no native PowerShell execution."""
import base64
import copy
import hashlib
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from . import checkpoint as cp, command_guard as cg


class DeliveryTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name).resolve()
        self.script=self.root/'update.ps1'
        self.data=b'\xef\xbb\xbf& {\r\n    try { "fixture" }\r\n    finally { "cleanup" }\r\n}'
        self.script.write_bytes(self.data)
        self.env=cg.actual_environment(self.root)
        self.contract=dict(schema=1,command_id='update',version='1',operation='UPDATE',
            project_id='fixture',source_identity='a'*40,scope_digest='b'*64,
            authority_ref='synthetic-only',entrypoint='update.ps1',
            inputs={'update.ps1':hashlib.sha256(self.data).hexdigest()},runtime='powershell',
            hosts=[self.env['host']],privilege='NORMAL',parameter_schema=['token','integer'],
            required_checks=['authority','source','host','scope','recovery']+sorted(cg.UPDATE_REVIEW_CHECKS),
            regression_refs=['synthetic-review-not-native-evidence'])

    def envelope(self,contract=None):
        c=copy.deepcopy(self.contract if contract is None else contract)
        prepared=cg.prepare(c,['fixture',3]); pin=cp.digest(prepared)
        obs=dict(review_digest=pin,source_identity=c['source_identity'],
            root_digest=self.env['root_digest'],host=self.env['host'],token=self.env['token'],
            checks={k:'PASS' for k in c['required_checks']},inputs=c['inputs'].copy())
        return dict(prepared=prepared,observation=obs),pin,cp.digest(obs)

    def cli(self,body,pin,obs_pin,*,delivery=True):
        args=[sys.executable,'-B','-m','Runtime','guard-render','--root',str(self.root),
              '--review-pin',pin,'--observation-pin',obs_pin]
        if delivery:args.append('--delivery')
        proc=subprocess.run(args,input=cp.raw(body),capture_output=True,check=False)
        self.assertTrue(proc.stdout,proc.stderr.decode())
        return proc.returncode,json.loads(proc.stdout)

    def test_exact_file_handoff_and_legacy_render_compatibility(self):
        body,pin,obs_pin=self.envelope()
        code,out=self.cli(body,pin,obs_pin)
        self.assertEqual((code,out['status'],out['review_status'],out['dispatch'],out['native_acceptance']),
                         (0,'ARTIFACT_READY','PASS',False,'UNVERIFIED'))
        transferred=base64.b64decode(out['content_base64'],validate=True)
        self.assertEqual(transferred,self.data)
        self.assertEqual(out['sha256'],hashlib.sha256(transferred).hexdigest())
        self.assertEqual((out['review_digest'],out['observation_digest']),(pin,obs_pin))
        self.assertEqual(out['parameters'],['fixture',3])
        self.assertEqual(out['inputs'],self.contract['inputs'])
        dest=self.root/'transport.ps1';dest.write_bytes(transferred)
        self.assertEqual(dest.read_bytes(),self.script.read_bytes());dest.unlink()
        self.assertEqual(list(self.root.iterdir()),[self.script])
        code,old=self.cli(body,pin,obs_pin,delivery=False)
        self.assertEqual((code,old['status']),(0,'PASS'))
        self.assertNotIn('content_base64',old)

    def test_unverified_legacy_or_entrypoint_withholds_bytes(self):
        for check in ('update_legacy','update_entrypoint'):
            body,pin,_=self.envelope();body['observation']['checks'][check]='UNVERIFIED'
            code,out=self.cli(body,pin,cp.digest(body['observation']))
            self.assertEqual((code,out['status'],out['dispatch']),(2,'UNVERIFIED',False))
            self.assertNotIn('content_base64',out)

    def test_drift_and_wrong_pins_withhold_bytes(self):
        body,pin,obs_pin=self.envelope()
        body['prepared']['parameters'][1]=4
        code,out=self.cli(body,pin,obs_pin)
        self.assertEqual((code,out['reason']),(2,'review pin mismatch'))
        self.assertNotIn('content_base64',out)
        body,pin,obs_pin=self.envelope();self.script.write_bytes(self.data+b'\n')
        code,out=self.cli(body,pin,obs_pin)
        self.assertEqual((code,out['status'],out['reason']),(1,'FAIL','input changed'))
        self.assertNotIn('content_base64',out)
        self.script.unlink()
        code,out=self.cli(body,pin,obs_pin)
        self.assertEqual((code,out['reason']),(1,'required input missing'))
        self.assertNotIn('content_base64',out)

    def test_non_update_cannot_export(self):
        body,pin,obs_pin=self.envelope(dict(self.contract,operation='BUILD'))
        code,out=self.cli(body,pin,obs_pin)
        self.assertEqual((code,out['status']),(2,'UNVERIFIED'))
        self.assertNotIn('content_base64',out)

    def test_no_pins_no_delivery(self):
        proc=subprocess.run([sys.executable,'-B','-m','Runtime','guard-render','--root',str(self.root),'--delivery'],
                            input=b'',capture_output=True,check=False)
        self.assertEqual(proc.returncode,2);self.assertEqual(proc.stdout,b'')
        self.assertIn(b'independent review and observation pins required',proc.stderr)


    def test_reviewed_native_entrypoints_exact_transport(self):
        for runtime,name,data in (('cmd','build.cmd',b'@echo off\r\nrem fixture\r\n'),
                                  ('python','check.py',b'# fixture\n')):
            with self.subTest(runtime=runtime):
                (self.root/name).write_bytes(data)
                c=dict(self.contract,runtime=runtime,entrypoint=name,inputs={name:hashlib.sha256(data).hexdigest()})
                body,pin,obs_pin=self.envelope(c)
                code,out=self.cli(body,pin,obs_pin)
                self.assertEqual((code,out['status'],out['runtime'],out['dispatch'],out['native_acceptance']),
                                 (0,'ARTIFACT_READY',runtime,False,'UNVERIFIED'))
                self.assertEqual(base64.b64decode(out['content_base64'],validate=True),data)
                body,pin,obs_pin=self.envelope(dict(c,runtime='powershell'))
                code,out=self.cli(body,pin,obs_pin)
                self.assertEqual((code,out['status']),(2,'UNVERIFIED'))
                self.assertNotIn('content_base64',out)


if __name__=='__main__':
    unittest.main()
