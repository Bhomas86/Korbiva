<?php
/** Groupfolders 22.0.6 adapter. Input only on stdin; no credential values. */
declare(strict_types=1);
use OCA\GroupFolders\ACL\ACLManagerFactory;
use OCA\GroupFolders\ACL\Rule;
use OCA\GroupFolders\ACL\RuleManager;
use OCA\GroupFolders\ACL\UserMapping\UserMapping;
use OCA\GroupFolders\Folder\FolderDefinitionWithPermissions;
use OCA\GroupFolders\Folder\FolderManager;
use OCA\GroupFolders\Mount\MountProvider;
use OCP\Constants;
use OCP\IConfig;
use OCP\IDBConnection;
use OCP\IUserManager;
use OCP\Server;

// This file is supplied with php -r, followed by the core source. Python wraps errors.
function korbivaNative(array $input): array {
    define('OC_CONSOLE', true);
    // php -r has no file entry point; NC34 initPaths calls realpath/ substr on it.
    $root = realpath('/var/www/nextcloud');
    $entryPoint = realpath('/var/www/nextcloud/occ');
    korbivaRequire(is_string($root) && is_string($entryPoint) && is_file($entryPoint)
        && dirname($entryPoint) === $root, 'verified-nextcloud-cli-entry-required');
    $_SERVER['SCRIPT_FILENAME'] = $entryPoint;
    $_SERVER['SCRIPT_NAME'] = '/occ';
    $_SERVER['PHP_SELF'] = '/occ';
    korbivaRequire(chdir($root), 'nextcloud-working-directory-unavailable');
    require_once '/var/www/nextcloud/lib/base.php';
    \OC_App::loadApps(['filesystem']);
    korbivaRequire(Server::get(IConfig::class)->getAppValue('groupfolders', 'installed_version') === '22.0.6',
        'unsupported-installed-groupfolders-version');
    korbivaRequire(is_int($input['folder_id']) && $input['folder_id'] > 0, 'invalid-folder-id');
    $manager = Server::get(FolderManager::class);
    $folder = $manager->getFolder($input['folder_id']);
    korbivaRequire($folder !== null && $folder->acl && $folder->mountPoint === $input['mount'],
        'verified-groupfolder-mount-mismatch');
    $users = Server::get(IUserManager::class);
    foreach ($input['users'] as $uid) {
        korbivaRequire($users->get($uid) !== null, 'known-account-no-longer-exists');
    }
    // Same full-permission operator mount used by the official ACL command.
    $mount = Server::get(MountProvider::class)->getMount(
        FolderDefinitionWithPermissions::fromFolder($folder, $folder->rootCacheEntry, Constants::PERMISSION_ALL),
        '/korbiva-operator/files/' . $folder->mountPoint
    );
    $storage = $mount->getStorage();
    korbivaRequire($storage !== null, 'native-groupfolder-storage-unavailable');
    $ruleManager = Server::get(RuleManager::class);
    $aclFactory = Server::get(ACLManagerFactory::class);
    $input['groups'] = [];
    foreach ($folder->groups as $id => $definition) {
        korbivaRequire(in_array($definition['type'], ['group', 'circle'], true), 'unknown-folder-membership-type');
        $input['groups'][] = ['type' => $definition['type'], 'id' => (string)$id];
    }
    $rootPath = $folder->rootCacheEntry->getPath();
    $api = [
        'exists' => fn(string $p): bool => $storage->file_exists($p),
        'is_dir' => fn(string $p): bool => $storage->is_dir($p),
        'id' => fn(string $p): int => (int)$storage->getCache()->getId($p),
        'mkdir' => fn(string $p): bool => $storage->mkdir($p),
        'scan' => function (string $p) use ($storage): void { $storage->getScanner()->scan($p, false); },
        'children' => function (string $p) use ($storage): array {
            $handle = $storage->opendir($p);
            korbivaRequire(is_resource($handle), 'native-directory-list-failed');
            $names = [];
            try { while (($name = readdir($handle)) !== false) {
                if ($name !== '.' && $name !== '..') { $names[] = $name; }
            }} finally { closedir($handle); }
            sort($names); return $names;
        },
        'read_snapshot' => function () use ($storage): string {
            $value = $storage->file_get_contents('state/current.json');
            korbivaRequire(is_string($value) && strlen($value) <= 16777216, 'native-snapshot-read-failed');
            return $value;
        },
        'permissions' => function (string $uid, string $p) use ($manager, $folder, $users, $aclFactory, $rootPath): int {
            $user = $users->get($uid);
            if ($manager->getFolderPermissionsForUser($user, $folder->id) === 0) { return 0; }
            return $aclFactory->getACLManager($user)->getACLPermissionsForPath(
                $folder->id, $folder->storageId, rtrim($rootPath . '/' . $p, '/')
            );
        },
        'rules_digest' => function (array $excluded) use ($ruleManager, $folder, $rootPath): string {
            $all = $ruleManager->getAllRulesForPrefix($folder->storageId, $rootPath);
            $result = [];
            foreach ($all as $path => $rules) {
                if (in_array($path, array_map(fn($p) => $rootPath . '/' . $p, $excluded), true)) { continue; }
                foreach ($rules as $r) {
                    $result[] = [$path, $r->getUserMapping()->getType(), $r->getUserMapping()->getId(),
                                 $r->getMask(), $r->getPermissions()];
                }
            }
            sort($result); return hash('sha256', json_encode($result, JSON_THROW_ON_ERROR));
        },
        'set_rules' => function (string $p, array $rules) use ($storage, $ruleManager): void {
            $id = (int)$storage->getCache()->getId($p);
            korbivaRequire($id > 0, 'new-folder-id-missing');
            $db = Server::get(IDBConnection::class);
            $db->beginTransaction();
            try {
                foreach ($rules as $r) {
                    $ruleManager->saveRule(new Rule(new UserMapping($r['type'], $r['id']), $id,
                                                   Constants::PERMISSION_ALL, $r['permissions']));
                }
                $db->commit();
            } catch (Throwable $error) { $db->rollBack(); throw $error; }
        },
    ];
    return korbivaProvision($input, $api);
}
