<?php
/** Local administrative RPC; stdin only. Nextcloud34.0.5 / Groupfolders22.0.6. */
declare(strict_types=1);
use OCP\Server;
use OCA\GroupFolders\Folder\FolderManager;
use OCA\GroupFolders\Folder\FolderDefinitionWithPermissions;
use OCA\GroupFolders\Mount\MountProvider;
use OCA\GroupFolders\ACL\ACLManagerFactory;
use OCA\GroupFolders\ACL\RuleManager;
use OCA\GroupFolders\ACL\Rule;
use OCA\GroupFolders\ACL\UserMapping\UserMapping;

class Ap15NativeError extends RuntimeException {}
function ap15Require(bool $ok, string $code): void { if (!$ok) throw new Ap15NativeError($code); }
function ap15Native(array $request): mixed {
    $root = realpath($request['root']);
    ap15Require(is_string($root) && is_file($root.'/occ') && is_file($root.'/lib/base.php'), 'nextcloud-root-invalid');
    define('OC_CONSOLE',true);
    $_SERVER['SCRIPT_FILENAME']=$root.'/occ'; $_SERVER['SCRIPT_NAME']='/occ'; $_SERVER['PHP_SELF']='/occ';
    chdir($root); require_once $root.'/lib/base.php';
    \OC_App::loadApps(['filesystem']);
    ap15Require(implode('.',array_slice(\OCP\Util::getVersion(),0,3))==='34.0.5', 'unsupported-nextcloud-version');
    ap15Require(Server::get(\OCP\IConfig::class)->getAppValue('groupfolders','installed_version')==='22.0.6', 'unsupported-groupfolders-version');
    $v=$request['value']; $action=$request['action'];
    foreach (['group','worker','admin','mount'] as $key) {
        ap15Require(isset($v[$key]) && is_string($v[$key]) && strlen($v[$key])>0 && strlen($v[$key])<=128 && !preg_match('/[\x00-\x1f\x7f]/',$v[$key]), 'invalid-binding');
    }
    ap15Require(!str_contains($v['mount'],'/') && !in_array($v['mount'],['.','..'],true) && $v['worker']!==$v['admin'], 'invalid-binding');
    $users=Server::get(\OCP\IUserManager::class); $groups=Server::get(\OCP\IGroupManager::class);
    $worker=$users->get($v['worker']); $admin=$users->get($v['admin']); $group=$groups->get($v['group']);
    ap15Require($group!==null,'group-not-found');
    ap15Require($worker!==null,'worker-not-found');
    ap15Require($worker->isEnabled(),'worker-disabled');
    ap15Require($admin!==null,'admin-not-found');
    ap15Require($admin->isEnabled(),'admin-disabled');
    ap15Require($groups->isAdmin($v['admin']),'admin-not-authorized');
    if ($action==='accounts') return ['nextcloud'=>'34.0.5','groupfolders'=>'22.0.6','authorized'=>true];
    $manager=Server::get(FolderManager::class);
    $find=function(string $name) use ($manager): array {return array_values(array_filter($manager->getAllFolders(),fn($f)=>$f->mountPoint===$name));};
    if ($action==='lookup') return count($find($v['mount']))>0;
    ap15Require(isset($v['staging']) && preg_match('/^korbiva-setup-[0-9a-f]{32}$/D',$v['staging'])===1,'invalid-staging');
    if ($action==='create_private') {
        ap15Require(count($find($v['mount']))===0,'target-already-exists');
        $found=$find($v['staging']); ap15Require(count($found)<=1,'ambiguous-staging');
        $id=$found ? $found[0]->id : $manager->createFolder($v['staging'],[],true);
        $manager->setFolderACL($id,true);
        $f=$manager->getFolder($id);
        ap15Require($f!==null && $f->aclDefaultNoPermission && $f->groups===[], 'staging-not-private');
        return $id;
    }
    ap15Require(isset($v['folder_id']) && is_int($v['folder_id']) && $v['folder_id']>0,'invalid-folder-id');
    $folder=$manager->getFolder($v['folder_id']);
    ap15Require($folder!==null && $folder->acl && $folder->aclDefaultNoPermission && in_array($folder->mountPoint,[$v['mount'],$v['staging']],true),'folder-binding-mismatch');
    $serviceGroup='korbiva-service-'.substr(hash('sha256',$v['staging']),0,20);
    foreach ($folder->groups as $gid=>$definition) {
        ap15Require($definition['type']==='group' && in_array((string)$gid,[$v['group'],$serviceGroup],true),'unexpected-folder-group');
    }
    if ($action==='bind_groups') {
        if (($v['completed'] ?? null)!==null) {
            foreach([$v['group'],$serviceGroup] as $gid) ap15Require(isset($folder->groups[$gid]) && $folder->groups[$gid]['permissions']===31,'completed-group-binding-changed');
            $sg=$groups->get($serviceGroup);
            ap15Require($sg!==null && $sg->inGroup($worker),'completed-worker-binding-changed');
            foreach($sg->getUsers() as $u) ap15Require($u->getUID()===$v['worker'],'service-group-not-owned');
            return true;
        }
        $sg=$groups->get($serviceGroup) ?? $groups->createGroup($serviceGroup);
        ap15Require($sg!==null,'service-group-create-failed');
        foreach($sg->getUsers() as $u) ap15Require($u->getUID()===$v['worker'],'service-group-not-owned');
        if (!$sg->inGroup($worker)) $sg->addUser($worker);
        foreach([$v['group'],$serviceGroup] as $gid) {
            if (!isset($folder->groups[$gid])) $manager->addApplicableGroup($folder->id,$gid);
            $manager->setGroupPermissions($folder->id,$gid,31);
        }
        return true;
    }
    ap15Require(isset($folder->groups[$v['group']],$folder->groups[$serviceGroup]),'required-group-binding-missing');
    $mount=Server::get(MountProvider::class)->getMount(FolderDefinitionWithPermissions::fromFolder($folder,$folder->rootCacheEntry,31),'/korbiva-setup/files/'.$folder->mountPoint);
    $storage=$mount->getStorage(); ap15Require($storage!==null,'storage-unavailable');
    $rules=Server::get(RuleManager::class);
    $permissions=function(string $uid,string $path) use($manager,$folder,$users): int {
        $user=$users->get($uid);
        if ($user===null || $manager->getFolderPermissionsForUser($user,$folder->id)===0) return 0;
        return Server::get(ACLManagerFactory::class)->getACLManager($user)->getACLPermissionsForPath($folder->id,$folder->storageId,rtrim($folder->rootCacheEntry->getPath().'/'.$path,'/'));
    };
    if (in_array($action,['device_reserve','device_create','device_verify'],true)) {
        ap15Require(isset($v['owner'],$v['device']) && is_string($v['owner']) && is_string($v['device']) && preg_match('/^[0-9a-f]{32}$/D',$v['device'])===1,'invalid-device-binding');
        $owner=$users->get($v['owner']);
        ap15Require($owner!==null && $owner->isEnabled() && $group->inGroup($owner) && $v['owner']!==$v['worker'],'owner-not-authorized');
        $ids=[];
        foreach(['inbox','receipts'] as $area) {
            $path=$area.'/'.$v['device'];
            ap15Require($storage->is_dir($area),'required-parent-missing');
            $expected=$v['completed'][$area] ?? null;
            if ($storage->file_exists($path)) {
                ap15Require($storage->is_dir($path),'device-target-not-directory');
                if ($expected===null) {
                    ap15Require($action==='device_reserve' && ($permissions($v['owner'],$path)&30)===0 && ($permissions($v['worker'],$path)&30)===0,'device-directory-not-owned');
                    $h=$storage->opendir($path);ap15Require(is_resource($h),'device-read-failed');
                    try {while(($n=readdir($h))!==false) ap15Require($n==='.' || $n==='..','unregistered-device-not-empty');} finally {closedir($h);}
                } else ap15Require($storage->getCache()->getId($path)===$expected,'device-id-mismatch');
            } else {
                ap15Require($action==='device_reserve' && $expected===null,'device-directory-missing');
                ap15Require($storage->mkdir($path),'device-mkdir-failed');$storage->getScanner()->scan($path,false);
            }
            $id=$storage->getCache()->getId($path);ap15Require(is_int($id) && $id>0,'device-cache-id-missing');$ids[$area]=$id;
            $own=$area==='inbox' ? 5 : 1; $writer=$area==='inbox' ? 9 : 5;
            if ($action==='device_create') {
                ap15Require($expected!==null,'device-reservation-required');
                foreach([['group',$v['group'],0],['group',$serviceGroup,0],['user',$v['owner'],$own],['user',$v['worker'],$writer]] as [$type,$uid,$permission]) {
                    $rules->saveRule(new Rule(new UserMapping($type,$uid),$id,31,$permission));
                }
            }
            if ($action==='device_verify') {
                ap15Require($permissions($v['owner'],$path)===$own && $permissions($v['worker'],$path)===$writer,'device-permissions-not-confirmed');
                foreach($group->getUsers() as $u) if(!in_array($u->getUID(),[$v['owner'],$v['worker']],true)) ap15Require($permissions($u->getUID(),$path)===0,'foreign-device-access');
            }
        }
        return $ids;
    }
    if ($action==='root_acl' || in_array($action,['state','catalog','archive','inbox','receipts'],true)) {
        $path=$action==='root_acl' ? '' : $action;
        if ($path!=='' && !$storage->file_exists($path)) {
            ap15Require($storage->mkdir($path),'mkdir-failed'); $storage->getScanner()->scan($path,false);
        }
        ap15Require($storage->is_dir($path),'target-not-directory');
        $id=$path==='' ? $folder->rootCacheEntry->getId() : $storage->getCache()->getId($path);
        ap15Require(is_int($id) && $id>0,'folder-cache-id-missing');
        if ($v['completed']!==null) ap15Require($v['completed']===$id,'completed-folder-id-changed');
        $workerPermission=in_array($path,['state','catalog','archive'],true) ? 7 : 1;
        if ($v['completed']!==null) {
            ap15Require($permissions($v['worker'],$path)===$workerPermission,'completed-worker-permissions-changed');
            foreach($group->getUsers() as $user) if($user->getUID()!==$v['worker']) ap15Require($permissions($user->getUID(),$path)===1,'completed-member-permissions-changed');
            return $id;
        }
        $newRules=[['group',$v['group'],1],['group',$serviceGroup,1],['user',$v['worker'],$workerPermission]];
        $db=Server::get(\OCP\IDBConnection::class); $db->beginTransaction();
        try {
            foreach($newRules as [$type,$uid,$permission]) $rules->saveRule(new Rule(new UserMapping($type,$uid),$id,31,$permission));
            $db->commit();
        } catch(Throwable $e) {$db->rollBack();throw $e;}
        return $id;
    }
    if ($action==='publish_mount') {
        foreach($find($v['mount']) as $other) ap15Require($other->id===$folder->id,'target-name-conflict');
        if ($folder->mountPoint!==$v['mount']) $manager->renameFolder($folder->id,$v['mount']);
        return true;
    }
    if ($action==='verify') {
        ap15Require($folder->mountPoint===$v['mount'],'mount-not-published');
        foreach(['','state','catalog','archive','inbox','receipts'] as $path) {
            ap15Require($storage->is_dir($path),'required-folder-missing');
            $wanted=in_array($path,['state','catalog','archive'],true) ? 7 : 1;
            ap15Require($permissions($v['worker'],$path)===$wanted,'worker-permissions-not-confirmed');
            foreach($group->getUsers() as $user) {
                if ($user->getUID()!==$v['worker']) ap15Require($permissions($user->getUID(),$path)===1,'member-permissions-not-confirmed');
            }
        }
        return true;
    }
    throw new Ap15NativeError('unknown-action');
}
try {
    $input=json_decode(stream_get_contents(STDIN,16385),true,32,JSON_THROW_ON_ERROR);
    ap15Require(is_array($input),'invalid-request');
    echo json_encode(['result'=>ap15Native($input)],JSON_THROW_ON_ERROR);
} catch(Throwable $error) {
    // Do not leak arbitrary Nextcloud exception text, user values or credentials.
    echo json_encode(['error'=>$error instanceof Ap15NativeError ? $error->getMessage() : 'native-provisioning-failed']);exit(1);
}
