<?php
/** Narrow provisioning algorithm; adapters are native Groupfolders storage/ACL APIs. */
declare(strict_types=1);

function korbivaRequire(bool $ok, string $code): void {
    if (!$ok) { throw new RuntimeException($code); }
}
function korbivaCanonical(mixed $value): string {
    $sort = function (mixed $v) use (&$sort): mixed {
        if ($v instanceof stdClass) {
            $a = get_object_vars($v); ksort($a);
            foreach ($a as $k => $x) { $a[$k] = $sort($x); }
            return (object)$a;
        }
        if (is_array($v)) { return array_map($sort, $v); }
        return $v;
    };
    return json_encode($sort($value), JSON_THROW_ON_ERROR | JSON_UNESCAPED_UNICODE | JSON_UNESCAPED_SLASHES);
}
function korbivaProvision(array $input, array $api): array {
    $device = $input['device'];
    korbivaRequire(is_string($device) && preg_match('/^[0-9a-f]{32}$/D', $device) === 1, 'invalid-device');
    $targets = ['inbox' => 'inbox/' . $device, 'receipts' => 'receipts/' . $device];
    $owner = $input['owner']; $worker = $input['worker']; $users = $input['users'];
    korbivaRequire(is_array($users) && count($users) >= 2 && count($users) <= 20
        && count(array_unique($users)) === count($users)
        && in_array($owner, $users, true) && in_array($worker, $users, true) && $owner !== $worker,
        'invalid-account-set');
    foreach ($users as $uid) {
        korbivaRequire(is_string($uid) && $uid !== '' && strlen($uid) <= 512
            && preg_match('/[\x00-\x1f\x7f]/', $uid) !== 1, 'invalid-uid');
    }
    $allRules = [];
    foreach ($targets as $area => $path) {
        $rules = [];
        foreach ($input['groups'] as $mapping) {
            korbivaRequire(in_array($mapping['type'], ['group', 'circle'], true)
                && is_string($mapping['id']) && $mapping['id'] !== '', 'invalid-group-mapping');
            $rules[] = ['type' => $mapping['type'], 'id' => $mapping['id'], 'permissions' => 0];
        }
        foreach ($users as $uid) {
            $permission = $uid === $owner ? ($area === 'inbox' ? 5 : 1)
                : ($uid === $worker ? ($area === 'inbox' ? 9 : 5)
                : ($uid === $input['admin'] ? 1 : 0));
            $rules[] = ['type' => 'user', 'id' => $uid, 'permissions' => $permission];
        }
        $allRules[$path] = $rules;
    }
    foreach (['inbox', 'receipts', 'state'] as $parent) {
        korbivaRequire($api['is_dir']($parent), 'required-parent-missing');
    }
    foreach (['inbox', 'receipts'] as $parent) {
        foreach ($users as $uid) {
            // New children initially inherit read-only/hidden access. No parent ACL change.
            korbivaRequire(($api['permissions']($uid, $parent) & 30) === 0, 'unsafe-parent-permissions');
        }
    }
    $expected = korbivaCanonical($input['expected_projection']);
    $snapshot = function () use ($api): string {
        $value = json_decode($api['read_snapshot'](), false, 512, JSON_THROW_ON_ERROR);
        korbivaRequire($value instanceof stdClass, 'invalid-server-snapshot');
        unset($value->generated_at);
        return korbivaCanonical($value);
    };
    korbivaRequire($snapshot() === $expected, 'native-snapshot-baseline-mismatch');
    $beforeRules = $api['rules_digest'](array_values($targets));
    $beforeMembers = [];
    foreach (['inbox', 'receipts'] as $area) {
        $members = $api['children']($area);
        $members = array_values(array_diff($members, [$device])); sort($members);
        $beforeMembers[$area] = $members;
    }
    $resume = $input['completed_ids'] ?? [];
    foreach ($targets as $area => $path) {
        if ($api['exists']($path)) {
            korbivaRequire(isset($resume[$area]) && $api['is_dir']($path)
                && $api['id']($path) === $resume[$area] && $api['children']($path) === [],
                'existing-target-not-owned-by-completed-plan');
        } else {
            korbivaRequire($resume === [], 'completed-target-missing');
        }
    }
    if (!$input['apply']) {
        return ['passed' => true, 'action' => 'preview', 'new_directories' => 2,
                'parent_acl_changes' => 0, 'rules_digest' => $beforeRules];
    }
    foreach ($targets as $area => $path) {
        if (!$api['exists']($path)) {
            korbivaRequire($api['mkdir']($path), 'native-mkdir-failed');
            $api['scan']($path);
        }
        korbivaRequire($api['is_dir']($path) && $api['children']($path) === [] && $api['id']($path) > 0,
            'new-directory-not-empty-or-uncached');
    }
    // Repeated successful execution verifies rather than overwriting any ACLs.
    if ($resume === []) {
        foreach ($allRules as $path => $rules) { $api['set_rules']($path, $rules); }
    }
    foreach ($allRules as $path => $rules) {
        foreach ($rules as $rule) {
            if ($rule['type'] === 'user') {
                korbivaRequire($api['permissions']($rule['id'], $path) === $rule['permissions'],
                    'new-folder-effective-acl-mismatch');
            }
        }
    }
    korbivaRequire($api['rules_digest'](array_values($targets)) === $beforeRules, 'unrelated-acls-changed');
    foreach (['inbox', 'receipts'] as $area) {
        $members = array_values(array_diff($api['children']($area), [$device])); sort($members);
        korbivaRequire($members === $beforeMembers[$area], 'unrelated-directory-members-changed');
    }
    korbivaRequire($snapshot() === $expected, 'native-snapshot-changed');
    $ids = [];
    foreach ($targets as $area => $path) {
        korbivaRequire($api['children']($path) === [], 'new-directory-not-empty-after-provisioning');
        $ids[$area] = $api['id']($path);
    }
    return ['passed' => true, 'action' => $resume === [] ? 'provisioned' : 'verified-completed',
            'directory_ids' => $ids, 'new_directories' => $resume === [] ? 2 : 0,
            'parent_acl_changes' => 0, 'unrelated_acls_preserved' => true,
            'unrelated_directories_preserved' => true, 'snapshot_preserved' => true];
}
