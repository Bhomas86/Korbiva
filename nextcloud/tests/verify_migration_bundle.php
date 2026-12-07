<?php
declare(strict_types=1);

/** Offline rehearsal reader. This script does not bootstrap Nextcloud. */
const MAX_BYTES = 32 * 1024 * 1024;
const TABLES = [
    'metadata' => ['singleton', 'state_version'],
    'devices' => ['device_id', 'processed_sequence'],
    'operations' => ['operation_id', 'device_id', 'sequence', 'payload_sha', 'status', 'receipt'],
    'entries' => ['entry_id', 'product_id', 'list_scope', 'store_id', 'quantity', 'unit_id', 'revision', 'removed'],
    'domain_objects' => ['kind', 'id', 'body'],
    'device_owners' => ['device_id', 'uid'],
    'domain_settings' => ['id', 'active'],
];
const KINDS = ['stores', 'products', 'units', 'trips', 'purchased_entries', 'history',
    'metadata', 'entry_lifecycle', 'presence', 'logo_assets'];

function requireValid(bool $condition, string $reason): void {
    if (!$condition) {
        throw new UnexpectedValueException($reason);
    }
}

function exactKeys(mixed $value, array $keys): bool {
    return is_array($value) && count($value) === count($keys) && array_diff_key(array_fill_keys($keys, true), $value) === [];
}

function verifyBundle(string $raw): array {
    $outer = json_decode($raw, true, 32, JSON_THROW_ON_ERROR);
    requireValid(exactKeys($outer, ['format', 'sha256', 'payload'])
        && $outer['format'] === 'korbiva-worker-transfer-v1'
        && is_string($outer['payload']) && is_string($outer['sha256']), 'transfer-format-invalid');
    requireValid(hash_equals(hash('sha256', $outer['payload']), $outer['sha256']), 'transfer-checksum-mismatch');
    $payload = json_decode($outer['payload'], true, 32, JSON_THROW_ON_ERROR);
    requireValid(exactKeys($payload, ['source_version', 'counts', 'tables'])
        && is_int($payload['source_version']) && $payload['source_version'] >= 0
        && exactKeys($payload['tables'], array_keys(TABLES)), 'transfer-envelope-invalid');
    $tables = $payload['tables'];
    foreach (TABLES as $table => $columns) {
        requireValid(is_array($tables[$table]) && array_is_list($tables[$table]), 'invalid-table-rows');
        $keys = [];
        foreach ($tables[$table] as $row) {
            requireValid(exactKeys($row, $columns), 'invalid-table-columns');
            $pk = $row[$columns[0]];
            requireValid(is_string($pk) || is_int($pk), 'invalid-row-key');
            if ($table === 'domain_objects') {
                requireValid(is_string($row['id']), 'invalid-object-id');
                $pk = json_encode([$pk, $row['id']], JSON_THROW_ON_ERROR);
            }
            requireValid(!isset($keys[$pk]), 'duplicate-row-key');
            $keys[$pk] = true;
        }
    }
    requireValid($tables['metadata'] === [['singleton' => 1, 'state_version' => $payload['source_version']]]
        && count($tables['domain_settings']) === 1 && $tables['domain_settings'][0]['id'] === 1
        && $tables['domain_settings'][0]['active'] === 1, 'worker-version-or-domain-invalid');

    $counts = array_fill_keys(KINDS, 0);
    $counts['trips_by_state'] = ['active' => 0, 'closed' => 0, 'ended_empty' => 0];
    foreach ($tables['domain_objects'] as $row) {
        $kind = $row['kind'];
        requireValid(is_string($kind) && in_array($kind, KINDS, true) && is_string($row['body']), 'invalid-domain-object');
        $body = json_decode($row['body'], true, 32, JSON_THROW_ON_ERROR);
        requireValid(is_array($body) && ($body['id'] ?? null) === $row['id'], 'domain-object-id-mismatch');
        $counts[$kind]++;
        if ($kind === 'trips') {
            $state = $body['state'] ?? null;
            requireValid(is_string($state) && isset($counts['trips_by_state'][$state]), 'invalid-trip-state');
            $counts['trips_by_state'][$state]++;
        }
    }
    $counts['open_entries'] = $counts['removed_entries'] = 0;
    foreach ($tables['entries'] as $row) {
        requireValid(in_array($row['removed'], [0, 1], true), 'invalid-entry-removal-flag');
        $counts[$row['removed'] ? 'removed_entries' : 'open_entries']++;
    }
    $counts['device_bindings'] = count($tables['device_owners']);
    $counts['journal_entries'] = count($tables['operations']);
    $counts['journal_rejected'] = 0;
    foreach ($tables['operations'] as $row) {
        requireValid(is_string($row['receipt']) && in_array($row['status'], ['applied', 'rejected'], true), 'invalid-receipt');
        $receipt = json_decode($row['receipt'], true, 16, JSON_THROW_ON_ERROR);
        foreach (['operation_id', 'device_id', 'sequence', 'status'] as $field) {
            requireValid(($receipt[$field] ?? null) === $row[$field], 'receipt-row-mismatch');
        }
        $counts['journal_rejected'] += (int)($row['status'] === 'rejected');
    }
    requireValid(exactKeys($payload['counts'], array_keys($counts)), 'count-keys-mismatch');
    foreach ($counts as $kind => $number) {
        $declared = $payload['counts'][$kind];
        if (is_array($number)) {
            requireValid(exactKeys($declared, array_keys($number)), 'trip-count-keys-mismatch');
            ksort($number);
            ksort($declared);
        }
        requireValid($declared === $number, 'transfer-counts-mismatch');
    }
    return ['verified' => true, 'source_version' => $payload['source_version'], 'counts' => $counts, 'cloud_writes' => 0];
}

if (PHP_SAPI !== 'cli') {
    exit(1);
}
try {
    $path = $argv[1] ?? '';
    requireValid($argc === 2 && is_file($path) && !is_link($path)
        && ((fileperms($path) & 077) === 0), 'private-transfer-file-required');
    $raw = @file_get_contents($path, false, null, 0, MAX_BYTES + 1);
    requireValid(is_string($raw) && strlen($raw) <= MAX_BYTES, 'transfer-unreadable-or-too-large');
    echo json_encode(verifyBundle($raw), JSON_THROW_ON_ERROR | JSON_PRETTY_PRINT) . PHP_EOL;
} catch (UnexpectedValueException $error) {
    echo json_encode(['verified' => false, 'reason' => $error->getMessage(), 'cloud_writes' => 0]) . PHP_EOL;
    exit(2);
} catch (Throwable) {
    echo '{"verified":false,"reason":"transfer-could-not-be-read","cloud_writes":0}' . PHP_EOL;
    exit(2);
}
