<?php
declare(strict_types=1);

namespace OCA\Korbiva\Service;

use InvalidArgumentException;
use OverflowException;

/** Bounded test dataset. An operation ID and its result belong to one account and payload. */
final class QuantityTest {
    private const MAX_RECEIPTS = 512;
    private const MAX_BATCH = 32;

    public static function seedBatch(): array {
        $entries = [];
        for ($number = 1; $number <= 8; $number++) {
            $id = bin2hex(random_bytes(16));
            $entries[$id] = [
                'id' => $id,
                'revision' => 1,
                'name' => 'Stapel-Testposten ' . $number,
                'quantity' => '1',
                'unit' => 'Stk',
                'store' => null,
            ];
        }
        return $entries;
    }

    public static function validateBatch(mixed $operations): array {
        if (!is_array($operations) || !array_is_list($operations)
            || count($operations) < 1 || count($operations) > self::MAX_BATCH) {
            throw new InvalidArgumentException('invalid_batch');
        }
        $validated = [];
        $seen = [];
        foreach ($operations as $operation) {
            $operation = self::validate($operation);
            if (isset($seen[$operation['id']])) {
                throw new InvalidArgumentException('duplicate_operation_id');
            }
            $seen[$operation['id']] = true;
            $validated[] = $operation;
        }
        return $validated;
    }

    public static function validate(mixed $operation): array {
        if (!is_array($operation) || count($operation) !== 4
            || !self::validId($operation['id'] ?? null)
            || !self::validId($operation['entry_id'] ?? null)
            || !is_int($operation['expected_revision'] ?? null) || $operation['expected_revision'] < 1
            || !array_key_exists('quantity', $operation)) {
            throw new InvalidArgumentException('invalid_operation');
        }
        $quantity = $operation['quantity'];
        if ($quantity !== null && (!is_string($quantity)
            || preg_match('/\A(?:0|[1-9][0-9]{0,8})(?:\.[0-9]{1,6})?\z/', $quantity) !== 1
            || strpbrk($quantity, '123456789') === false
            || preg_match('/\A999999999\.[0-9]*[1-9]/', $quantity) === 1)) {
            throw new InvalidArgumentException('invalid_quantity');
        }
        return [
            'id' => $operation['id'],
            'entry_id' => $operation['entry_id'],
            'expected_revision' => $operation['expected_revision'],
            'quantity' => $quantity,
        ];
    }

    private static function validId(mixed $id): bool {
        return is_string($id) && preg_match('/\A[0-9a-f]{32}\z/', $id) === 1;
    }

    public static function applyBatch(array $state, string $owner, array $operations): array {
        $results = [];
        $changed = false;
        foreach ($operations as $operation) {
            $next = self::apply($state, $owner, $operation, true);
            $state = $next['state'];
            $results[] = $next['result'];
            $changed = $changed || $next['changed'];
        }
        return ['state' => $state, 'results' => $results, 'changed' => $changed];
    }

    public static function apply(array $state, string $owner, array $operation, bool $batch = false): array {
        $id = $operation['id'];
        $key = 'op_' . $id;
        // Preserve the fingerprint of receipts from earlier single-entry runs.
        $identity = $batch ? [$owner, 'batch', $operation] : [$owner, $operation];
        $fingerprint = hash('sha256', json_encode($identity, JSON_THROW_ON_ERROR));
        $saved = $state['receipts'][$key] ?? null;
        if ($saved !== null) {
            $result = hash_equals($saved['fingerprint'], $fingerprint)
                ? $saved['result']
                : ['id' => $id, 'status' => 'operation_id_conflict'];
            return ['state' => $state, 'result' => $result, 'changed' => false];
        }
        $entryId = $operation['entry_id'];
        $entry = $batch ? ($state['batch_entries'][$entryId] ?? null)
            : ($entryId === $state['entry']['id'] ? $state['entry'] : null);
        if ($entry === null) {
            return ['state' => $state, 'result' => ['id' => $id, 'status' => 'entry_not_found'], 'changed' => false];
        }
        if (count($state['receipts']) >= self::MAX_RECEIPTS) {
            throw new OverflowException('quantity_test_capacity_reached');
        }

        $status = 'revision_conflict';
        if ($operation['expected_revision'] === $entry['revision']) {
            $status = 'confirmed';
            $quantity = $operation['quantity'];
            $entry['quantity'] = $quantity !== null && str_contains($quantity, '.') ? rtrim(rtrim($quantity, '0'), '.') : $quantity;
            $entry['revision']++;
            if ($batch) {
                $state['batch_entries'][$entryId] = $entry;
            } else {
                $state['entry'] = $entry;
            }
        }
        $result = ['id' => $id, 'status' => $status, 'entry' => $entry];
        $state['receipts'][$key] = ['fingerprint' => $fingerprint, 'result' => $result];
        return ['state' => $state, 'result' => $result, 'changed' => true];
    }
}
