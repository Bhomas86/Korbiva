<?php
declare(strict_types=1);

namespace OCA\KorbivaPilot\Service;

use InvalidArgumentException;
use OverflowException;

/** Bounded pilot dataset and an immutable receipt for each accepted operation ID. */
final class PilotList {
    public const MAX_BATCH = 32;
    public const MAX_RECEIPTS = 512;

    public static function seed(): array {
        $items = [];
        for ($i = 1; $i <= 8; $i++) {
            $items[$i] = ['id' => $i, 'name' => "Testartikel $i", 'checked' => false, 'revision' => 0];
        }
        return ['items' => $items, 'receipts' => []];
    }

    /** Validate the entire envelope before evaluating mutations. */
    public static function validateBatch(mixed $batch): array {
        if (!is_array($batch) || !array_is_list($batch) || count($batch) < 1 || count($batch) > self::MAX_BATCH) {
            throw new InvalidArgumentException('invalid_batch');
        }
        $normalized = [];
        $seen = [];
        foreach ($batch as $operation) {
            if (!is_array($operation) || count($operation) !== 4
                || !is_string($operation['id'] ?? null)
                || !preg_match('/\A[0-9a-f]{32}\z/', $operation['id'])
                || isset($seen[$operation['id']])
                || !is_int($operation['item'] ?? null)
                || $operation['item'] < 1 || $operation['item'] > 8
                || !is_int($operation['expected_revision'] ?? null)
                || $operation['expected_revision'] < 0 || $operation['expected_revision'] > self::MAX_RECEIPTS
                || !is_bool($operation['checked'] ?? null)) {
                throw new InvalidArgumentException('invalid_operation');
            }
            $seen[$operation['id']] = true;
            $normalized[] = [
                'id' => $operation['id'],
                'item' => $operation['item'],
                'expected_revision' => $operation['expected_revision'],
                'checked' => $operation['checked'],
            ];
        }
        return $normalized;
    }

    public static function apply(array $data, int $version, string $owner, array $operations): array {
        $results = [];
        $changed = false;
        foreach ($operations as $operation) {
            $id = $operation['id'];
            $key = 'op_' . $id;
            $fingerprint = hash('sha256', json_encode([$owner, $operation], JSON_THROW_ON_ERROR));
            $saved = $data['receipts'][$key] ?? null;
            if ($saved !== null) {
                $results[] = hash_equals($saved['fingerprint'], $fingerprint)
                    ? $saved['result']
                    : ['id' => $id, 'status' => 'operation_id_conflict'];
                continue;
            }
            if (count($data['receipts']) >= self::MAX_RECEIPTS) {
                throw new OverflowException('pilot_capacity_reached');
            }
            $item = $data['items'][$operation['item']];
            $status = 'revision_conflict';
            if ($item['revision'] === $operation['expected_revision']) {
                $status = 'confirmed';
                if ($item['checked'] !== $operation['checked']) {
                    $item['checked'] = $operation['checked'];
                    $item['revision']++;
                    $version++;
                    $data['items'][$item['id']] = $item;
                }
            }
            $result = ['id' => $id, 'status' => $status, 'item' => $item];
            $data['receipts'][$key] = ['fingerprint' => $fingerprint, 'result' => $result];
            $results[] = $result;
            $changed = true;
        }
        return ['version' => $version, 'results' => $results, 'data' => $data, 'changed' => $changed];
    }
}
