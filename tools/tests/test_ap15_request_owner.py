import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
PHP=os.environ.get('AP15_PHP_BIN') or shutil.which('php')

@unittest.skipUnless(PHP,'PHP runtime unavailable')
class NativeRequestOwnerTests(unittest.TestCase):
    def test_personal_request_is_accepted_but_external_or_shared_origin_is_rejected(self):
        source=Path('tools/ap15_native.php').read_text().removeprefix('<?php')
        cases = ((version, folders, unsafe, code)
                 for version, folders in (([34,0,5,1], '22.0.6'), ([35,0,3,2], '23.0.2'))
                 for unsafe, code in ((0,None),(1,'unsafe-registration-storage'),(2,'registration-area-is-shared')))
        for version, folders, unsafe, code in cases:
            with self.subTest(version=version, unsafe=unsafe), tempfile.TemporaryDirectory() as d:
                root=Path(d);(root/'lib').mkdir();(root/'occ').touch()
                (root/'lib/base.php').write_text('''<?php
namespace {define('UNSAFE',UNSAFE_VALUE);class OC_App {static function loadApps($a){}}}
namespace OCP {
class Util {static function getVersion(){return [34,0,5,1];} static function needUpgrade(){return false;}}
class Server {static function get($c){return match($c){'OCP\\\\IUserManager'=>new Users(),'OCP\\\\IGroupManager'=>new Groups(),'OCP\\\\Files\\\\IRootFolder'=>new Root(),'OCP\\\\IDBConnection'=>new Query(),default=>new Config()};}}
class Config {function getSystemValueBool($key,$default=false){return false;} function getAppValue($a,$b){return '22.0.6';}}
class User {function __construct(public $uid){} function getUID(){return $this->uid;} function isEnabled(){return true;}}
class Users {function get($uid){return new User($uid);}}
class Group {function getUsers(){return [new User('member')];}}
class Groups {function get($uid){return new Group();}function isAdmin($u){return $u==='operator';}}
class Root {function getUserFolder($uid){return new \\OCP\\Files\\Folder('files');}}
class Storage {function getId(){return 'home-member';}}
class Query {function getQueryBuilder(){return $this;}function select($x){return $this;}function from($x){return $this;}function where($x){return $this;}function expr(){return $this;}function in($x,$y){return $this;}function createNamedParameter($x,$y){return $x;}function setMaxResults($x){return $this;}function executeQuery(){return $this;}function fetchOne(){return UNSAFE===2 ? 1 : false;}}
}
namespace OCP\\DB\\QueryBuilder {interface IQueryBuilder {const PARAM_INT_ARRAY=101;}}
namespace OCP\\Files {
class Folder {
function __construct(public $path){}
function nodeExists($p){return true;}
function get($p){return new self($this->path.'/'.$p);}
function getDirectoryListing(){return [new File($this->path.'/'.str_repeat('a',32).'.json')];}
function getOwner(){return new \\OCP\\User('member');}
function getStorage(){if(UNSAFE===1 && $this->path!=='files') return new class {function getId(){return 'foreign';}};return new \\OCP\\Storage();}
function getInternalPath(){return $this->path;}
function getId(){return strlen($this->path);}
}
class File extends Folder {
function getName(){return str_repeat('a',32).'.json';}
function getContent(){return json_encode(['schema'=>1,'device_id'=>str_repeat('a',32),'request_id'=>str_repeat('a',32),'mount'=>'Synthetic']);}
function getSize(){return strlen($this->getContent());}
}
}
'''.replace('UNSAFE_VALUE',str(unsafe)).replace('[34,0,5,1]',json.dumps(version)).replace('22.0.6',folders))
                request=dict(root=d,action='requests',value=dict(group='members',worker='writer',admin='operator',mount='Synthetic'))
                r=subprocess.run([PHP,'-n','-r',source],input=json.dumps(request),text=True,capture_output=True)
                result=json.loads(r.stdout)
                if code:self.assertEqual(result,{'error':code})
                else:
                    self.assertEqual(r.returncode,0,r.stderr)
                    self.assertEqual(result['result'][0]['uid'],'member')
                    self.assertEqual(result['result'][0]['device'],'a'*32)
