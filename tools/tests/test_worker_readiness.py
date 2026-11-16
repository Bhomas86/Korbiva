import contextlib
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import urllib.error

from tools import nextcloud_worker_readiness as check
from worker.engine import sqlite_db,state


class ReadinessTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.root=Path(self.tmp.name)
        self.dbfile=self.root/'worker.sqlite3';db=sqlite_db(self.dbfile);db.close()
        self.cfg=self.root/'worker.toml'
        self.cfg.write_text('[nextcloud]\nurl="https://example.invalid"\nusername="worker"\nmount="Korbiva-Sync-Test"\n[worker]\ndatabase="'+str(self.dbfile)+'"\n[safety]\ntest_only=true\nallow_writes=true\n')
    def tearDown(self):self.tmp.cleanup()
    def test_existing_sqlite_is_inspected_without_mutating_logical_state(self):
        before=self.dbfile.read_bytes();projection,summary=check.local_state(self.dbfile)
        self.assertEqual(summary['integrity'],'ok');self.assertEqual(projection['state_version'],0)
        self.assertEqual(self.dbfile.read_bytes(),before)
    def test_missing_database_is_not_created(self):
        missing=self.root/'missing.sqlite3'
        with self.assertRaises(ValueError):check.local_state(missing)
        self.assertFalse(missing.exists())
    def test_config_rejects_production_downgrade_and_escaping_mount(self):
        original=self.cfg.read_text()
        for text in [original.replace('test_only=true','test_only=false'),original.replace('https://','http://'),original.replace('Korbiva-Sync-Test','../private')]:
            self.cfg.write_text(text)
            with self.assertRaises(ValueError):check.config(self.cfg)
    def test_account_access_uses_ocs_uid_get_only_and_compares_snapshot(self):
        cfg=check.config(self.cfg);local,_=check.local_state(self.dbfile);urls=[]
        def get(url,user,pw):
            urls.append(url)
            return {'ocs':{'meta':{'status':'ok','statuscode':100},'data':{'id':'stable-uid'}}} if '/ocs/' in url else dict(local,generated_at='2026-11-14T00:00:00Z')
        with patch.object(check,'request',side_effect=get):uid,result=check.account(cfg,'login-alias','private-test-secret')
        self.assertEqual(uid,'stable-uid');self.assertEqual(result['comparison'],'identical')
        self.assertIn('/files/stable-uid/Korbiva-Sync-Test/state/current.json',urls[-1]);self.assertEqual(len(urls),3)
    def test_main_never_echoes_secret_or_server_from_http_error(self):
        output=io.StringIO()
        with patch.object(check,'service_status',return_value={}),patch.object(check,'password_file',return_value='PRIVATE-SECRET'),patch.object(check,'request',side_effect=urllib.error.HTTPError('https://private-host/',403,'PRIVATE-SECRET',{},None)),contextlib.redirect_stdout(output):
            code=check.main(['--config',str(self.cfg),'--accounts'])
        self.assertEqual(code,3);self.assertNotIn('PRIVATE-SECRET',output.getvalue());self.assertNotIn('private-host',output.getvalue())
        report=json.loads(output.getvalue());self.assertFalse(report['writes_performed']);self.assertEqual(report['account_checks'][0]['http_status'],403)
    def test_no_redirect_handler_never_forwards_authorization(self):
        self.assertIsNone(check.NoRedirect().redirect_request(None,None,302,'',{},'https://other.invalid'))
    def test_duplicate_keys_and_nonfinite_json_are_not_accepted(self):
        for raw in ['{"id":1,"id":2}','{"q":NaN}']:
            with self.assertRaises(ValueError):check.strict(raw)
    def test_password_file_requires_private_regular_file(self):
        p=self.root/'secret';p.write_text('test-password\n');p.chmod(0o644)
        with self.assertRaises(ValueError):check.password_file(p,'unused')
        p.chmod(0o600);self.assertEqual(check.password_file(p,'unused'),'test-password')
