<?php
declare(strict_types=1);

namespace OCA\Korbiva\Service;

use InvalidArgumentException;
use OverflowException;

/** Bounded test dataset. An operation ID and its result belong to one account and payload. */
final class QuantityTest {
    private const MAX_RECEIPTS = 512;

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

    public static function apply(array $state, string $owner, array $operation): array {
        $id = $operation['id'];
        $key = 'op_' . $id;
        $fingerprint = hash('sha256', json_encode([$owner, $operation], JSON_THROW_ON_ERROR));
        $saved = $state['receipts'][$key] ?? null;
        if ($saved !== null) {
            $result = hash_equals($saved['fingerprint'], $fingerprint)
                ? $saved['result']
                : ['id' => $id, 'status' => 'operation_id_conflict'];
            return ['state' => $state, 'result' => $result, 'changed' => false];
        }
        if ($operation['entry_id'] !== $state['entry']['id']) {
            return ['state' => $state, 'result' => ['id' => $id, 'status' => 'entry_not_found'], 'changed' => false];
        }
        if (count($state['receipts']) >= self::MAX_RECEIPTS) {
            throw new OverflowException('quantity_test_capacity_reached');
        }

        $entry = $state['entry'];
        $status = 'revision_conflict';
        if ($operation['expected_revision'] === $entry['revision']) {
            $status = 'confirmed';
            $quantity = $operation['quantity'];
            $entry['quantity'] = $quantity !== null && str_contains($quantity, '.') ? rtrim(rtrim($quantity, '0'), '.') : $quantity;
            $entry['revision']++;
            $state['entry'] = $entry;
        }
        $result = ['id' => $id, 'status' => $status, 'entry' => $entry];
        $state['receipts'][$key] = ['fingerprint' => $fingerprint, 'result' => $result];
        return ['state' => $state, 'result' => $result, 'changed' => true];
    }
}
