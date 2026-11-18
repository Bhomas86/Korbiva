<?php
/** Read-only installer identity inspection; no passwords accepted. */
declare(strict_types=1);
try {
    $request = json_decode(stream_get_contents(STDIN, 8193), true, 16, JSON_THROW_ON_ERROR);
    if (!is_array($request) || array_keys($request) !== ['root','group','worker','admin']) throw new RuntimeException();
    $root = realpath($request['root']);
    if (!$root || !is_file($root.'/occ') || !is_file($root.'/lib/base.php')) throw new RuntimeException();
    define('OC_CONSOLE', true);
    $_SERVER['SCRIPT_FILENAME'] = $root.'/occ';
    $_SERVER['SCRIPT_NAME'] = '/occ'; $_SERVER['PHP_SELF'] = '/occ';
    chdir($root); require_once $root.'/lib/base.php';
    $users = \OCP\Server::get(\OCP\IUserManager::class);
    $groups = \OCP\Server::get(\OCP\IGroupManager::class);
    $worker = $users->get($request['worker']); $admin = $users->get($request['admin']);
    echo json_encode(['group_exists'=>$groups->get($request['group']) !== null,
        'worker_exists'=>$worker !== null, 'worker_enabled'=>$worker !== null && $worker->isEnabled(),
        'admin_exists'=>$admin !== null, 'admin_enabled'=>$admin !== null && $admin->isEnabled(),
        'admin_authorized'=>$admin !== null && $groups->isAdmin($admin->getUID())], JSON_THROW_ON_ERROR);
} catch (Throwable $error) {
    fwrite(STDERR, "Kontoprüfung konnte nicht ausgeführt werden.\n"); exit(1);
}
