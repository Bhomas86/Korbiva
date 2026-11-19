"""Execute the actual PHP accounts action against a synthetic NC34 bootstrap."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

PHP=os.environ.get('AP15_PHP_BIN') or shutil.which('php')

@unittest.skipUnless(PHP,'PHP runtime unavailable')
class NativeAccountRegressionTests(unittest.TestCase):
    def test_public_version_api_and_exact_account_errors(self):
        source=Path('tools/ap15_native.php').read_text().removeprefix('<?php')
        for bad,code in ((None,None),('members','group-not-found'),('writer','worker-not-found'),('operator','admin-not-found')):
            with self.subTest(bad=bad),tempfile.TemporaryDirectory() as d:
                root=Path(d);(root/'lib').mkdir();(root/'occ').touch()
                # Legacy OC_Util deliberately lacks getVersion, as in NC34.
                (root/'lib/base.php').write_text('''<?php
namespace {class OC_Util {} class OC_App {static function loadApps($v) {}}}
namespace OCP {
class Util {static function getVersion(){return [34,0,5,1];}}
class Server {static function get($c){return new Manager();}}
class Manager {
function getAppValue($a,$b){return '22.0.6';}
function getSystemValue($key){return dirname(__DIR__);}
function get($uid){return $uid===BAD ? null : new self();}
function isEnabled(){return true;}
function isAdmin($uid){return $uid==='operator';}
}
}
'''.replace('BAD',json.dumps(bad)))
                value=dict(group='members',worker='writer',admin='operator',mount='Synthetic')
                r=subprocess.run([PHP,'-n','-r',source],input=json.dumps(dict(root=d,action='accounts',value=value)),text=True,capture_output=True)
                obj=json.loads(r.stdout)
                if code:
                    self.assertEqual(r.returncode,1);self.assertEqual(obj,{'error':code})
                else:
                    self.assertEqual(r.returncode,0,r.stderr)
                    self.assertEqual(obj['result'],dict(nextcloud='34.0.5',groupfolders='22.0.6',authorized=True))
                    info=subprocess.run([PHP,'-n','-r',source],input=json.dumps(dict(root=d,action='installation_info',value=value)),text=True,capture_output=True)
                    self.assertEqual(info.returncode,0,info.stderr)
                    self.assertEqual(json.loads(info.stdout)['result'],{'data_directory':d})
