"""Actual CLI tests for exact context reuse; no network or persistent cache."""
import hashlib
import json
import subprocess
import sys
import unittest
from . import checkpoint as cp


class ContextPlanTests(unittest.TestCase):
    def setUp(self):
        self.text='# Agent Operations Specification\n**Version:** 0.10.1\n\n'+('### GOV-010 — preserve scope\nKeep authorized scope.\n'*140)
        b=self.text.encode('utf-8')
        self.sha=hashlib.sha1(b'blob '+str(len(b)).encode()+b'\0'+b).hexdigest()
    def call(self,retained=None,text=None,blob=None):
        data=dict(current_blob=blob or self.sha,retained_blob=retained,text=text)
        return subprocess.run([sys.executable,'-B','-m','Runtime','context-plan'],input=cp.raw(data),capture_output=True,check=False)
    def test_first_fetch_and_exact_refresh(self):
        p=self.call();self.assertEqual((p.returncode,json.loads(p.stdout)['status']),(2,'FETCH_REQUIRED'))
        p=self.call(text=self.text);self.assertEqual(p.returncode,0)
        self.assertEqual(json.loads(p.stdout),dict(status='REFRESH',blob=self.sha,version='0.10.1'))
    def test_same_blob_retained_is_compact(self):
        full=self.call(text=self.text);delta=self.call(retained=self.sha)
        self.assertEqual(json.loads(delta.stdout),dict(status='REUSE',blob=self.sha))
        self.assertLess(len(full.stdout),128)
        self.assertLess(len(delta.stdout),128)
        self.assertNotIn('text',json.loads(full.stdout))
        print(f'Fixture output: {len(full.stdout)} -> {len(delta.stdout)} bytes',flush=True)
    def test_changed_or_unretained_requires_fetch(self):
        for retained in (None,'a'*40):
            p=self.call(retained=retained);self.assertEqual((p.returncode,json.loads(p.stdout)['status']),(2,'FETCH_REQUIRED'))
    def test_mismatch_not_masked_by_cache(self):
        p=self.call(retained=self.sha,text=self.text+'changed');self.assertEqual(p.returncode,2);self.assertFalse(p.stdout)
    def test_exact_reuse_with_bytes(self):
        p=self.call(retained=self.sha,text=self.text);self.assertEqual(json.loads(p.stdout),dict(status='REUSE',blob=self.sha,version='0.10.1'))

if __name__=='__main__':unittest.main()
