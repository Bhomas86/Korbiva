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
        cases = (
            ([34,0,5,1], '22.0.6', None, None),
            ([35,0,3,2], '23.0.2', None, None),
            ([35,0,3,2], '22.0.6', None, 'unsupported-groupfolders-version'),
            ([35,0,4,0], '23.0.2', None, 'unsupported-nextcloud-version'),
            ([34,0,5,1], '22.0.6', 'members', 'group-not-found'),
            ([34,0,5,1], '22.0.6', 'writer', 'worker-not-found'),
            ([34,0,5,1], '22.0.6', 'operator', 'admin-not-found'),
        )
        for version, folders, bad, code in cases:
            with self.subTest(version=version, folders=folders, bad=bad), tempfile.TemporaryDirectory() as d:
                root=Path(d);(root/'lib').mkdir();(root/'occ').touch()
                # Legacy OC_Util deliberately lacks getVersion, as in NC34.
                (root/'lib/base.php').write_text('''<?php
namespace {class OC_Util {} class OC_App {static function loadApps($v) {}}}
namespace OCP {
class Util {static function getVersion(){return [34,0,5,1];} static function needUpgrade(){return false;}}
class Server {static function get($c){return new Manager();}}
class Manager {
function getSystemValueBool($key,$default=false){return false;}
function getAppValue($a,$b){return '22.0.6';}
function getSystemValue($key){return dirname(__DIR__);}
function get($uid){return $uid===BAD ? null : new self();}
function isEnabled(){return true;}
function isAdmin($uid){return $uid==='operator';}
}
}
'''.replace('BAD',json.dumps(bad)).replace('[34,0,5,1]',json.dumps(version)).replace('22.0.6',folders))
                value=dict(group='members',worker='writer',admin='operator',mount='Synthetic')
                r=subprocess.run([PHP,'-n','-r',source],input=json.dumps(dict(root=d,action='accounts',value=value)),text=True,capture_output=True)
                obj=json.loads(r.stdout)
                if code:
                    self.assertEqual(r.returncode,1);self.assertEqual(obj,{'error':code})
                else:
                    self.assertEqual(r.returncode,0,r.stderr)
                    self.assertEqual(obj['result'],dict(nextcloud='.'.join(map(str, version[:3])),groupfolders=folders,authorized=True))
                    info=subprocess.run([PHP,'-n','-r',source],input=json.dumps(dict(root=d,action='installation_info',value=value)),text=True,capture_output=True)
                    self.assertEqual(info.returncode,0,info.stderr)
                    self.assertEqual(json.loads(info.stdout)['result'],{'data_directory':d})

    def test_readonly_bootstrap_merges_real_config_without_changing_or_copying_secrets(self):
        source=Path('tools/ap15_native.php').read_text().removeprefix('<?php')
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);(root/'lib').mkdir();(root/'config').mkdir();(root/'occ').touch();(root/'private-tmp').mkdir()
            main=root/'config/config.php';extra=root/'config/90-local.config.php'
            main.write_text('<?php $CONFIG=["secret"=>"PRIVATE-SENTINEL","version"=>"34.0.5","overridden"=>"main"];')
            extra.write_text('<?php $CONFIG=["overridden"=>"extra","relative"=>__DIR__,"config_is_read_only"=>false];')
            for file in (main,extra):file.chmod(0o400)
            original={f:f.read_bytes() for f in (main,extra)}
            (root/'lib/base.php').write_text('''<?php
namespace {
$view=getenv('NEXTCLOUD_CONFIG_DIR') ?: dirname(__DIR__).'/config';
$loaded=[];$extra=glob($view.'/*.config.php');natsort($extra);
foreach(array_merge([$view.'/config.php'],$extra) as $path) {$CONFIG=[];include $path;$loaded=array_merge($loaded,$CONFIG);}
$CONFIG=$loaded;
if (!is_writable($view.'/config.php') && !$CONFIG['config_is_read_only']) {echo 'config_is_read_only';exit;}
if ($CONFIG['secret']!=='PRIVATE-SENTINEL' || $CONFIG['overridden']!=='extra' || $CONFIG['relative']!==__DIR__.'/../config' && realpath($CONFIG['relative'])!==realpath(__DIR__.'/../config')) throw new \\RuntimeException('wrong merge');
if (str_contains(file_get_contents($view.'/config.php'),'PRIVATE-SENTINEL')) throw new \\RuntimeException('copied secret');
class OC_App {static function loadApps($v) {}}
}
namespace OCP {
class Util {static function getVersion(){return [34,0,5,1];} static function needUpgrade(){return false;}}
class Server {static function get($c){return new Manager();}}
class Manager {
function getSystemValueBool($key,$default=false){return false;}
function getAppValue($a,$b){return '22.0.6';}
function get($id){return new self();}
function isEnabled(){return true;}
function isAdmin($uid){return $uid==='operator';}
}
}
''')
            env=dict(os.environ,TMPDIR=str(root/'private-tmp'));env.pop('NEXTCLOUD_CONFIG_DIR',None)
            request=dict(root=d,action='accounts',value=dict(group='members',worker='writer',admin='operator',mount='Synthetic'))
            before=subprocess.run([PHP,'-n','-r','require '+json.dumps(str(root/'lib/base.php'))+';'],text=True,capture_output=True,env=env)
            self.assertEqual(before.returncode,0)
            self.assertEqual(before.stdout,'config_is_read_only')
            result=subprocess.run([PHP,'-n','-r',source],input=json.dumps(request),text=True,capture_output=True,env=env)
            self.assertEqual(result.returncode,0,result.stderr)
            self.assertTrue(json.loads(result.stdout)['result']['authorized'])
            self.assertNotIn('PRIVATE-SENTINEL',result.stdout+result.stderr)
            self.assertEqual(list((root/'private-tmp').iterdir()),[])
            self.assertEqual({f:f.read_bytes() for f in original},original)
