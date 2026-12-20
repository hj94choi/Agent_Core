"""Focused plan tests using synthetic complete input inventories; no dispatch."""
import copy
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from . import command_guard as cg, checkpoint as cp


class OptimizationTests(unittest.TestCase):
    def setUp(self):
        def f(c):return dict(blob=c*40,mode='100644')
        self.f=f
        self.base={'app.py':f('a'),'ui.py':f('b'),'test_app.py':f('c'),'test_ui.py':f('d'),'settings.json':f('e')}
        self.review=dict(repository_id=1,base_head='1'*40,kind='BUG_FIX',objective='repair app',allowed_paths=['app.py'],cause_paths=['app.py'],evidence_refs=['repro'],base=self.base,proposed=dict(self.base,**{'app.py':f('f')}))
        self.current=dict(repository_id=1,head='1'*40,files=copy.deepcopy(self.base))
        self.checks={
            'release':dict(**{'class':'mandatory'},check_digest='1'*64,inputs=['app.py','ui.py','settings.json'],reuse='exact',prior=None),
            'app':dict(**{'class':'affected'},check_digest='2'*64,inputs=['app.py','test_app.py'],reuse='inputs',prior=None),
            'ui':dict(**{'class':'remaining'},check_digest='3'*64,inputs=['ui.py','test_ui.py','settings.json'],reuse='inputs',prior=None),
            'docs':dict(**{'class':'remaining'},check_digest='4'*64,inputs=['settings.json'],reuse='inputs',prior=None)}
        self.context='a'*64
        for c in self.checks.values():
            c['prior']=self.receipt(c,self.base)
        self.checks['docs']['prior']=None
    def receipt(self,c,files):
        return dict(status='PASS',evidence_ref='fixture:'+c['check_digest'][0],check_digest=c['check_digest'],context_digest=self.context,input_digest=cp.digest({p:files[p] for p in c['inputs']}),candidate_digest=cp.digest(files),candidate_head=self.current['head'])
    def envelope(self,risk='routine'):
        rp,ip=cp.digest(self.review),cp.digest(self.current)
        expected=dict(self.current['files']);expected['app.py']=self.review['proposed']['app.py']
        return dict(review_pin=rp,current_pin=ip,candidate_digest=cp.digest(expected),context_digest=self.context,risk=risk,checks=self.checks)
    def plan(self,risk='routine',v=None):
        v=self.envelope(risk) if v is None else v
        return cg.optimized_source_plan(self.review,self.current,cp.digest(self.review),cp.digest(self.current),v,cp.digest(v))
    def actions(self,out):return {k:v['action'] for k,v in out['verification']['checks'].items()}
    def test_affected_and_reuse_and_remaining(self):
        out=self.plan();self.assertEqual(self.actions(out),{'app':'RUN','docs':'NOT_SELECTED','release':'RUN','ui':'REUSE'})
        self.assertEqual(out['verification']['counts'],{'RUN':2,'REUSE':1,'NOT_SELECTED':1});self.assertFalse(out['dispatch']);self.assertEqual(out['verification']['acceptance'],'UNVERIFIED')
    def test_elevated_all_run(self):
        self.assertEqual(set(self.actions(self.plan('elevated')).values()),{'RUN'})
    def test_host_or_check_change_no_reuse(self):
        self.context='b'*64;self.assertEqual(self.actions(self.plan())['ui'],'RUN')
        self.context='a'*64;self.checks['ui']['check_digest']='9'*64;self.assertEqual(self.actions(self.plan())['ui'],'RUN')
    def test_unknown_and_failed_evidence(self):
        self.checks['ui']['inputs']=None;self.assertEqual(self.actions(self.plan())['ui'],'RUN')
        self.checks['docs']['prior']=self.receipt(self.checks['docs'],self.base);self.checks['docs']['prior']['status']='FAIL'
        self.assertEqual(self.actions(self.plan())['docs'],'RUN')
        self.context=None;self.assertEqual(set(self.actions(self.plan()).values()),{'RUN'})
    def test_actual_concurrent_input_drift(self):
        self.current['head']='2'*40;self.current['files']['settings.json']=self.f('9')
        self.assertEqual(self.actions(self.plan())['ui'],'RUN');self.assertEqual(self.actions(self.plan())['docs'],'RUN')
        self.current['files']['app.py']=self.f('8');out=self.plan();self.assertEqual(out['status'],'CONFLICT');self.assertNotIn('verification',out)
    def test_exact_source_and_never(self):
        post=self.review['proposed'];self.checks['release']['prior']=self.receipt(self.checks['release'],post)
        self.assertEqual(self.actions(self.plan())['release'],'RUN')
        self.current=dict(repository_id=1,head='2'*40,files=post)
        self.assertEqual(self.actions(self.plan())['release'],'RUN')
        self.checks['release']['prior']=self.receipt(self.checks['release'],post)
        self.assertEqual(self.actions(self.plan())['release'],'REUSE')
        self.checks['release']['reuse']='never';self.assertEqual(self.actions(self.plan())['release'],'RUN')
    def test_independent_pin_and_candidate_and_required_inventory(self):
        v=self.envelope();pin=cp.digest(v);v['risk']='elevated'
        with self.assertRaisesRegex(ValueError,'pin mismatch'):cg.optimized_source_plan(self.review,self.current,cp.digest(self.review),cp.digest(self.current),v,pin)
        v=self.envelope();v['candidate_digest']='0'*64
        with self.assertRaisesRegex(ValueError,'candidate mismatch'):self.plan(v=v)
        self.checks.pop('release')
        with self.assertRaisesRegex(ValueError,'mandatory'):self.plan()
    def test_new_discovery_inputs_and_case_ambiguity(self):
        self.review['allowed_paths'].append('UI.py');self.review['proposed']['UI.py']=self.f('8')
        v=self.envelope();v['candidate_digest']=cp.digest(self.review['proposed'])
        self.assertEqual(set(self.actions(self.plan(v=v)).values()),{'RUN'})

    def test_disposable_git_project_runs_only_new_check(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            def git(*args):
                return subprocess.check_output(['git','-C',d,*args],text=True).strip()
            git('init','-q');git('config','user.name','Fixture');git('config','user.email','fixture@example.invalid')
            for name,value in {'a.py':'VALUE = 1\n','b.py':'VALUE = 2\n',
                'test_a.py':'from a import VALUE\nassert VALUE > 0\n',
                'test_b.py':'from b import VALUE\nassert VALUE == 2\n'}.items():
                (root/name).write_text(value,encoding='ascii')
            git('add','.');git('commit','-qm','base');head=git('rev-parse','HEAD')
            def inventory(commit):
                rows={}
                for line in git('ls-tree','-r',commit).splitlines():
                    meta,name=line.split('\t');mode,_,blob=meta.split();rows[name]=dict(blob=blob,mode=mode)
                return rows
            base=inventory(head)
            context=cp.digest({'runtime':sys.version,'executable':sys.executable,'host':sys.platform,'fixture':str(root),'args':['-B','-I']})
            checks={}
            executions=[]
            def run(name):
                executions.append(name)
                # Isolated fixture only: -I excludes the script directory, so
                # use an explicit fixture cwd insertion with fixed test names.
                code='import sys,runpy; sys.path.insert(0,sys.argv[1]); runpy.run_path(sys.argv[2],run_name="__main__")'
                return subprocess.run([sys.executable,'-B','-I','-c',code,d,str(root/name)],cwd=d,capture_output=True,check=False)
            for name in ('a','b'):
                test='test_'+name+'.py';paths=[name+'.py',test];result=run(test)
                self.assertEqual(result.returncode,0)
                identity=cp.digest({'test':test,'fixture':'isolated-python'})
                checks[name]=dict(**{'class':'mandatory' if name=='a' else 'remaining'},check_digest=identity,inputs=paths,reuse='inputs',prior=dict(status='PASS',evidence_ref='fixture:'+test,check_digest=identity,context_digest=context,input_digest=cp.digest({p:base[p] for p in paths}),candidate_digest=cp.digest(base),candidate_head=head))
            (root/'a.py').write_text('VALUE = 3\n',encoding='ascii');git('add','a.py');git('commit','-qm','change a');target=git('rev-parse','HEAD');post=inventory(target)
            review=dict(repository_id=1,base_head=head,kind='BUG_FIX',objective='change a',allowed_paths=['a.py'],cause_paths=['a.py'],evidence_refs=['fixture'],base=base,proposed=post)
            current=dict(repository_id=1,head=target,files=post)
            rp,ip=cp.digest(review),cp.digest(current)
            v=dict(review_pin=rp,current_pin=ip,candidate_digest=cp.digest(post),context_digest=context,risk='routine',checks=checks)
            out=cg.optimized_source_plan(review,current,rp,ip,v,cp.digest(v))
            self.assertEqual(out['status'],'NO_CHANGE');self.assertEqual(self.actions(out),{'a':'RUN','b':'REUSE'})
            for name,row in out['verification']['checks'].items():
                if row['action']=='RUN':self.assertEqual(run('test_'+name+'.py').returncode,0)
            self.assertEqual(executions,['test_a.py','test_b.py','test_a.py'])

if __name__=='__main__':unittest.main()
