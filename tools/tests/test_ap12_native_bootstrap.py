import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest


@unittest.skipUnless(os.environ.get('KORBIVA_TEST_PHP'),'Explicit local PHP runtime required')
class NativeBootstrapTests(unittest.TestCase):
    def php(self,code):
        return subprocess.run([os.environ['KORBIVA_TEST_PHP'],'-n','-r',code],capture_output=True)

    def test_unresolvable_script_filename_reproduces_nc34_type_error(self):
        # Actual external bootstrap requirement from NC34 OC::initPaths (lib/base.php).
        code='''declare(strict_types=1);
$_SERVER['SCRIPT_FILENAME']='nonexistent-php-r-entry.php';
try { substr(realpath($_SERVER['SCRIPT_FILENAME'] ?? ''), 1); }
catch(TypeError $e){ echo json_encode(['type'=>get_class($e)]); }
'''
        result=self.php(code)
        self.assertEqual(0,result.returncode,result.stderr)
        self.assertEqual({'type':'TypeError'},json.loads(result.stdout))

    def test_real_adapter_bootstrap_sets_existing_entry_before_require_with_php_r(self):
        root=Path(__file__).resolve().parents[2]
        adapter=(root/'tools/nextcloud_single_device.php').read_text()
        prefix=adapter.split("    define('OC_CONSOLE', true);",1)[1].split("    \\OC_App::loadApps",1)[0]
        with tempfile.TemporaryDirectory() as directory:
            nc=Path(directory);(nc/'lib').mkdir();(nc/'occ').write_text('synthetic entry')
            (nc/'lib/base.php').write_text('''<?php
// Same typed realpath/substr requirement as NC34. No actual Nextcloud installation.
$sub = substr(realpath($_SERVER['SCRIPT_FILENAME'] ?? ''), strlen(dirname(__DIR__)));
if($sub!=='/occ'){throw new RuntimeException('wrong-entry');}
''')
            prefix=prefix.replace('/var/www/nextcloud',directory)
            code='''declare(strict_types=1);
function korbivaRequire(bool $ok,string $error):void{if(!$ok){throw new RuntimeException($error);}}
unset($_SERVER['SCRIPT_FILENAME'],$_SERVER['SCRIPT_NAME'],$_SERVER['PHP_SELF']);
'''+prefix+'''echo json_encode(['entry_exists'=>is_file($_SERVER['SCRIPT_FILENAME']),
'script_name'=>$_SERVER['SCRIPT_NAME'],'php_self'=>$_SERVER['PHP_SELF'],'cwd_matches'=>getcwd()===$root]);'''
            result=self.php(code)
            self.assertEqual(0,result.returncode,result.stdout+result.stderr)
            self.assertEqual({'entry_exists':True,'script_name':'/occ','php_self':'/occ','cwd_matches':True},json.loads(result.stdout))

    def test_missing_occ_refuses_bootstrap_before_requiring_base(self):
        root=Path(__file__).resolve().parents[2]
        adapter=(root/'tools/nextcloud_single_device.php').read_text()
        prefix=adapter.split("    define('OC_CONSOLE', true);",1)[1].split("    \\OC_App::loadApps",1)[0]
        with tempfile.TemporaryDirectory() as directory:
            prefix=prefix.replace('/var/www/nextcloud',directory)
            result=self.php('''declare(strict_types=1);
function korbivaRequire(bool $ok,string $error):void{if(!$ok){throw new RuntimeException($error);}}
try {'''+prefix+'''}catch(RuntimeException $e){echo json_encode(['error'=>$e->getMessage()]);}''')
            self.assertEqual(0,result.returncode,result.stderr)
            self.assertEqual({'error':'verified-nextcloud-cli-entry-required'},json.loads(result.stdout))


if __name__=='__main__':unittest.main()
