<?php
/** Administrative inspection only; never changes shares, ACLs or files. */
declare(strict_types=1);
$level = ob_get_level(); ob_start();
try {
    $input = json_decode(stream_get_contents(STDIN, 65537), true, 32, JSON_THROW_ON_ERROR);
    if (!preg_match('/^Tempo-Test-[a-f0-9]{32}$/D', $input['folder']) || count($input['devices']) !== 2) {
        throw new InvalidArgumentException();
    }
    define('OC_CONSOLE', true);
    $root = realpath('/var/www/nextcloud');
    $entry = realpath('/var/www/nextcloud/occ');
    if (!is_string($root) || !is_string($entry) || dirname($entry) !== $root) { throw new RuntimeException(); }
    $_SERVER['SCRIPT_FILENAME'] = $entry;
    $_SERVER['SCRIPT_NAME'] = '/occ'; $_SERVER['PHP_SELF'] = '/occ';
    chdir($root); require_once $root . '/lib/base.php';
    \OC_App::loadApps(['filesystem']);
    $users = \OCP\Server::get(\OCP\IUserManager::class);
    foreach ([$input['worker'], $input['phone']] as $uid) {
        if ($users->get($uid) === null) { throw new RuntimeException(); }
    }
    $fs = \OCP\Server::get(\OCP\Files\IRootFolder::class);
    $workerHome = $fs->getUserFolder($input['worker']);
    $source = $workerHome->get($input['folder']);
    $shares = \OCP\Server::get(\OCP\Share\IManager::class)->getSharesBy(
        $input['worker'], 0, $source, false, 100
    );
    $matching = [];
    foreach ($shares as $share) {
        if ($share->getNodeId() === $source->getId() && $share->getSharedWith() === $input['phone']) { $matching[] = $share; }
    }
    $shareOK = count($matching) === 1 && $matching[0]->getPermissions() === 15;
    $rows = [];
    if ($shareOK) {
        $target = ltrim($matching[0]->getTarget(), '/');
        // Require the exact mount used by the app; an auto-renamed share is not equivalent.
        $mountOK = $target === $input['folder'];
        $phoneHome = $fs->getUserFolder($input['phone']);
        $paths = ['root' => '', 'state' => 'state', 'inbox' => 'inbox', 'receipts' => 'receipts'];
        foreach ($input['devices'] as $i => $device) {
            if (!preg_match('/^[a-f0-9]{32}$/D', $device)) { throw new InvalidArgumentException(); }
            $paths['inbox_' . $i] = 'inbox/' . $device;
            $paths['receipts_' . $i] = 'receipts/' . $device;
        }
        foreach ($paths as $label => $path) {
            try {
                $ownerNode = $path === '' ? $source : $source->get($path);
                $recipientNode = $phoneHome->get($target . ($path === '' ? '' : '/' . $path));
                $p = $recipientNode->getPermissions();
                $owner = $ownerNode->getOwner();
                $ok = $mountOK && $ownerNode instanceof \OCP\Files\Folder && $recipientNode instanceof \OCP\Files\Folder
                    && $owner !== null && $owner->getUID() === $input['worker']
                    && $ownerNode->getId() === $recipientNode->getId()
                    && ($ownerNode->getPermissions() & 31) === 31 && ($p & 15) === 15 && ($p & 16) === 0;
                $rows[] = ['resource' => $label, 'passed' => $ok, 'recipient_permissions' => $p];
            } catch (Throwable $e) { $rows[] = ['resource' => $label, 'passed' => false, 'error_class' => get_class($e)]; }
        }
    }
    $files = [];
    if ($shareOK) {
        foreach (['snapshot' => 'state/current.json', 'manifest' => 'benchmark.json',
                  'owner_marker' => 'benchmark-owner.json', 'control' => 'benchmark-control.json',
                  'stats' => 'benchmark-stats.json'] as $label => $path) {
            try {
                $exists = $source->nodeExists($path);
                if (!$exists && in_array($label, ['control', 'stats'], true)) {
                    $files[] = ['resource' => $label, 'exists' => false, 'passed' => true, 'scope' => 'optional-not-created'];
                    continue;
                }
                $a = $source->get($path); $b = $phoneHome->get($target . '/' . $path);
                $p = $b->getPermissions();
                $ok = $mountOK && $a instanceof \OCP\Files\File && $b instanceof \OCP\Files\File
                    && $a->getId() === $b->getId() && ($a->getPermissions() & 11) === 11
                    && ($p & 11) === 11 && ($p & 16) === 0;
                $files[] = ['resource' => $label, 'exists' => true, 'passed' => $ok, 'recipient_permissions' => $p];
            } catch (Throwable $e) { $files[] = ['resource' => $label, 'passed' => false, 'error_class' => get_class($e)]; }
        }
    }
    $config = \OCP\Server::get(\OCP\IConfig::class);
    $locking = ['enabled' => $config->getSystemValue('filelocking.enabled', true) === true,
        'redis_locking_configured' => $config->getSystemValue('memcache.locking', '') === '\\OC\\Memcache\\Redis'];
    try {
        $cache = \OCP\Server::get(\OC\Memcache\Factory::class)->createLocking('korbiva-readonly-audit');
        $locking['effective_backend_redis'] = $cache instanceof \OC\Memcache\Redis;
        $cache->get('connection-probe'); // GET only, no SET/DEL, no lock acquisition.
        $locking['backend_read_succeeded'] = true;
    } catch (Throwable $e) { $locking['backend_read_succeeded'] = false; $locking['error_class'] = get_class($e); }
    $out = ['inspection_completed' => true, 'share_permissions_15' => $shareOK,
        'directories' => $rows, 'file_resources' => $files, 'locking' => $locking];
} catch (Throwable $e) { $out = ['inspection_completed' => false, 'error_class' => get_class($e)]; }
while (ob_get_level() > $level) { ob_end_clean(); }
echo json_encode($out, JSON_THROW_ON_ERROR);
