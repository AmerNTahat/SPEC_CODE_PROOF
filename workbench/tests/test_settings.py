"""Persistent preferences must not mutate runs, authorize spending or hide precedence."""
import copy
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from inspecta_scp.api import Application
from inspecta_scp.config import PolicyError
from inspecta_scp.controller import Controller
from inspecta_scp.settings import Settings, factory_values

class SettingsTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.root=Path(self.temp.name)
        self.project=self.root/'project';self.project.mkdir();(self.project/'Model.sysml').write_text('package Synthetic {}')
        self.profile=self.root/'example.json';self.profile.write_text(json.dumps({'project':str(self.project),'input_files':['Model.sysml'],'model_file':'Model.sysml','sireum':None,'sireum_sha256':None}))
        self.app=Application(self.root/'state',[self.profile],[])
    def tearDown(self):self.temp.cleanup()
    def get(self):return self.app.call('GET','/api/settings')
    def save(self,values,revision='builtin'):return self.app.call('POST','/api/settings',{'values':values,'expected_revision':revision})
    def cli(self,*args):
        return json.loads(subprocess.check_output([sys.executable,'-m','inspecta_scp.cli','--state-dir',str(self.root/'state'),'--json',*args],env={**os.environ,'PYTHONPATH':str(Path(__file__).resolve().parents[1])},text=True))
    def test_saved_values_survive_new_application_and_cli_process(self):
        value=factory_values();value['learning']['budget']['wall_seconds']=2468;value['user']['assistance']='interactive'
        result=self.save(value)
        self.assertNotEqual(result['revision'],'builtin')
        self.assertEqual(Application(self.root/'state',[],[]).call('GET','/api/settings')['values'],value)
        self.assertEqual(self.cli('settings','show')['values'],value)
    def test_api_cli_precedence_and_existing_run_immutable(self):
        old=self.app.call('POST','/api/runs',{'profile_id':'example','overrides':{}})
        values=factory_values();values['user']['budget']['wall_seconds']=723;values['user']['budget']['aggregate_model_tokens']=765432;values['user']['assistance']='interactive';self.save(values)
        data=json.loads(self.profile.read_text());data['budget']={'wall_seconds':411};self.profile.write_text(json.dumps(data))
        resolved=self.app.call('POST','/api/resolve',{'profile_id':'example','overrides':{}})
        cli=self.cli('resolve','--config',str(self.profile));self.assertEqual(cli,resolved)
        self.assertEqual(resolved['config']['budget']['wall_seconds'],411);self.assertEqual(resolved['config']['budget']['aggregate_model_tokens'],765432);self.assertEqual(resolved['config']['assistance'],'interactive');self.assertFalse(resolved['config']['paid_runs_authorized'])
        explicit=self.app.call('POST','/api/resolve',{'profile_id':'example','overrides':{'budget':{'wall_seconds':123}}})
        self.assertEqual(explicit['config']['budget']['wall_seconds'],123)
        c=Controller(self.root/'state')
        try:self.assertEqual(c.status(old['id'])['config'],old['config']);self.assertEqual(len(c.store.records('campaign_authorization')),0)
        finally:c.close()
    def test_stale_settings_save_and_preparation_rejected(self):
        values=factory_values();values['user']['budget']['wall_seconds']=811;self.save(values)
        with self.assertRaisesRegex(PolicyError,'another client'):self.save(factory_values())
        with self.assertRaisesRegex(PolicyError,'Settings changed'):self.app.call('POST','/api/runs',{'profile_id':'example','settings_revision':'builtin'})
    def test_cli_save_and_reset(self):
        value=factory_values();value['learning']['assistance']='interactive';path=self.root/'settings.json';path.write_text(json.dumps(value))
        saved=self.cli('settings','save','--input',str(path),'--expected-revision','builtin');self.assertEqual(self.get()['values'],value)
        reset=self.cli('settings','reset','--expected-revision',saved['revision']);self.assertEqual(reset['values'],factory_values())
    def test_invalid_and_authorization_fields_rejected(self):
        for number in [0,-1,True,1.5,'10',float('nan'),float('inf'),9007199254740992]:
            values=factory_values();values['user']['budget']['wall_seconds']=number
            with self.subTest(number=number),self.assertRaises(PolicyError):self.save(values)
        for field in ['paid_runs_authorized','required_gates','repairs_per_run']:
            values=factory_values();values['learning'][field]=True
            with self.assertRaises(PolicyError):self.save(values)
        self.assertEqual(self.get()['revision'],'builtin')
    def test_learning_inspection_uses_saved_defaults_and_explicit_profile(self):
        values=factory_values();values['learning']['budget']['wall_seconds']=1500;values['learning']['assistance']='interactive';saved=self.save(values)
        books=self.root/'books';books.mkdir();(books/'rules.md').write_text('# Existing rule')
        app=Application(self.root/'state',[self.profile],[books])
        app.call('POST','/api/learning/inspect',{'profile_id':'example','library_root_id':'0','settings_revision':saved['revision']})
        c=Controller(self.root/'state')
        try:
            rows=c.store.db.execute('SELECT id FROM runs').fetchall();run=c.status(rows[0][0]);self.assertEqual(run['config']['budget']['wall_seconds'],1500);self.assertEqual(run['config']['assistance'],'interactive')
        finally:c.close()
    def test_noop_save_does_not_create_revision(self):
        self.assertEqual(self.save(factory_values())['revision'],'builtin')
