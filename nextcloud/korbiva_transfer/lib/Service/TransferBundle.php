<?php
declare(strict_types=1);

namespace OCA\KorbivaTransfer\Service;

use UnexpectedValueException;

final class TransferBundle {
    public const MAX_BYTES = 32 * 1024 * 1024;
    private const TABLES = [
        'metadata' => ['singleton', 'state_version'],
        'devices' => ['device_id', 'processed_sequence'],
        'operations' => ['operation_id', 'device_id', 'sequence', 'payload_sha', 'status', 'receipt'],
        'entries' => ['entry_id', 'product_id', 'list_scope', 'store_id', 'quantity', 'unit_id', 'revision', 'removed'],
        'domain_objects' => ['kind', 'id', 'body'],
        'device_owners' => ['device_id', 'uid'],
        'domain_settings' => ['id', 'active'],
    ];
    private const KINDS = ['stores', 'products', 'units', 'trips', 'purchased_entries', 'history',
        'metadata', 'entry_lifecycle', 'presence', 'logo_assets'];

    private static function requireValid(bool $condition, string $reason): void {
        if (!$condition) {
            throw new UnexpectedValueException($reason);
        }
    }

    private static function exactKeys(mixed $value, array $keys): bool {
        return is_array($value) && count($value) === count($keys) && array_diff_key(array_fill_keys($keys, true), $value) === [];
    }

    public static function read(string $raw): array {
        self::requireValid(strlen($raw) <= self::MAX_BYTES, 'transfer-unreadable-or-too-large');
        $outer = json_decode($raw, true, 32, JSON_THROW_ON_ERROR);
        self::requireValid(self::exactKeys($outer, ['format', 'sha256', 'payload'])
            && $outer['format'] === 'korbiva-worker-transfer-v1'
            && is_string($outer['payload']) && is_string($outer['sha256']), 'transfer-format-invalid');
        self::requireValid(hash_equals(hash('sha256', $outer['payload']), $outer['sha256']), 'transfer-checksum-mismatch');
        $payload = json_decode($outer['payload'], true, 32, JSON_THROW_ON_ERROR);
        self::requireValid(self::exactKeys($payload, ['source_version', 'counts', 'tables'])
            && is_int($payload['source_version']) && $payload['source_version'] >= 0
            && self::exactKeys($payload['tables'], array_keys(self::TABLES)), 'transfer-envelope-invalid');
        $tables = $payload['tables'];
        foreach (self::TABLES as $table => $columns) {
            self::requireValid(is_array($tables[$table]) && array_is_list($tables[$table]), 'invalid-table-rows');
            $keys = [];
            foreach ($tables[$table] as $row) {
                self::requireValid(self::exactKeys($row, $columns), 'invalid-table-columns');
                $pk = $row[$columns[0]];
                self::requireValid(is_string($pk) || is_int($pk), 'invalid-row-key');
                if ($table === 'domain_objects') {
                    self::requireValid(is_string($row['id']), 'invalid-object-id');
                    $pk = json_encode([$pk, $row['id']], JSON_THROW_ON_ERROR);
                }
                self::requireValid(!isset($keys[$pk]), 'duplicate-row-key');
                $keys[$pk] = true;
            }
        }
        self::requireValid($tables['metadata'] === [['singleton' => 1, 'state_version' => $payload['source_version']]]
            && count($tables['domain_settings']) === 1 && $tables['domain_settings'][0]['id'] === 1
            && $tables['domain_settings'][0]['active'] === 1, 'worker-version-or-domain-invalid');

        $counts = array_fill_keys(self::KINDS, 0);
        $counts['trips_by_state'] = ['active' => 0, 'closed' => 0, 'ended_empty' => 0];
        foreach ($tables['domain_objects'] as $row) {
            $kind = $row['kind'];
            self::requireValid(is_string($kind) && in_array($kind, self::KINDS, true) && is_string($row['body']), 'invalid-domain-object');
            $body = json_decode($row['body'], true, 32, JSON_THROW_ON_ERROR);
            self::requireValid(is_array($body) && ($body['id'] ?? null) === $row['id'], 'domain-object-id-mismatch');
            $counts[$kind]++;
            if ($kind === 'trips') {
                $state = $body['state'] ?? null;
                self::requireValid(is_string($state) && isset($counts['trips_by_state'][$state]), 'invalid-trip-state');
                $counts['trips_by_state'][$state]++;
            }
        }
        $counts['open_entries'] = $counts['removed_entries'] = 0;
        foreach ($tables['entries'] as $row) {
            self::requireValid(in_array($row['removed'], [0, 1], true), 'invalid-entry-removal-flag');
            $counts[$row['removed'] ? 'removed_entries' : 'open_entries']++;
        }
        $counts['device_bindings'] = count($tables['device_owners']);
        $counts['journal_entries'] = count($tables['operations']);
        $counts['journal_rejected'] = 0;
        foreach ($tables['operations'] as $row) {
            self::requireValid(is_string($row['receipt']) && in_array($row['status'], ['applied', 'rejected'], true), 'invalid-receipt');
            $receipt = json_decode($row['receipt'], true, 16, JSON_THROW_ON_ERROR);
            foreach (['operation_id', 'device_id', 'sequence', 'status'] as $field) {
                self::requireValid(($receipt[$field] ?? null) === $row[$field], 'receipt-row-mismatch');
            }
            $counts['journal_rejected'] += (int)($row['status'] === 'rejected');
        }
        self::requireValid(self::exactKeys($payload['counts'], array_keys($counts)), 'count-keys-mismatch');
        foreach ($counts as $kind => $number) {
            $declared = $payload['counts'][$kind];
            if (is_array($number)) {
                self::requireValid(self::exactKeys($declared, array_keys($number)), 'trip-count-keys-mismatch');
                ksort($number);
                ksort($declared);
            }
            self::requireValid($declared === $number, 'transfer-counts-mismatch');
        }
        return [
            'source_version' => $payload['source_version'],
            'counts' => $counts,
            'tables' => $tables,
            'sha256' => $outer['sha256'],
        ];
    }
}
