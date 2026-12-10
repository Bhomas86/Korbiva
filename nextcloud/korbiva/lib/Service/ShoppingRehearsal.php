<?php
declare(strict_types=1);

namespace OCA\Korbiva\Service;

use DateTimeImmutable;
use DomainException;
use InvalidArgumentException;
use OverflowException;

final class ShoppingRehearsal {
    private const MAX_RECEIPTS = 128;

    public static function seed(bool $forStart = false): array {
        [$trip, $store, $product, $unit, $general, $specific, $previous, $purchase] =
            array_map(static fn (): string => bin2hex(random_bytes(16)), range(1, 8));
        $unitSnapshot = ['id' => $unit, 'name' => 'Stück', 'symbol' => 'Stk'];
        $entry = static fn (string $id, string $scope, ?string $storeId, ?string $quantity): array => [
            'entry_id' => $id, 'product_id' => $product, 'unit_id' => $unit,
            'list_scope' => $scope, 'store_id' => $storeId, 'quantity' => $quantity,
            'removed' => $quantity === null, 'revision' => 1,
        ];
        $state = [
            'trip_id' => $trip,
            'receipts' => [],
            'records' => [
                'stores' => [$store => ['id' => $store, 'name' => 'Testgeschäft']],
                'products' => [$product => ['id' => $product, 'name' => 'Testartikel']],
                'units' => [$unit => $unitSnapshot],
                'entries' => [
                    $general => $entry($general, 'general', null, '2.1'),
                    $specific => $entry($specific, 'store', $store, '1'),
                    $previous => $entry($previous, 'general', null, null),
                ],
                'entry_lifecycle' => [$previous => ['id' => $previous, 'reason' => 'purchased']],
                'trips' => [$trip => [
                    'id' => $trip, 'store_id' => $store, 'state' => 'closed', 'is_final' => true,
                    'revision' => 1, 'creation_ordinal' => 1, 'first_completion_ordinal' => 1,
                ]],
                'purchased_entries' => [$purchase => [
                    'id' => $purchase, 'trip_id' => $trip, 'product_id' => $product,
                    'product_name_fallback' => 'Testartikel', 'checked_at' => (new DateTimeImmutable())->format(DATE_ATOM),
                    'checked_by' => null, 'check_order' => 1, 'source_entry_id' => $previous,
                    'list_scope' => 'general', 'store_id' => null, 'quantity' => '1',
                    'original_quantity' => '1', 'returned_quantity' => '0',
                    'unit_snapshot' => $unitSnapshot, 'status' => 'archived', 'revision' => 1,
                ]],
            ],
        ];
        if ($forStart) {
            $state['start_store_id'] = $store;
            $state['trip_id'] = null;
            unset($state['records']['entries'][$previous]);
            foreach (['entry_lifecycle', 'trips', 'purchased_entries'] as $kind) {
                $state['records'][$kind] = [];
            }
        }
        return $state;
    }

    public static function snapshot(array $state): array {
        $records = $state['records'];
        $tripId = $state['trip_id'];
        $snapshot = [
            'trip' => $tripId === null ? null : $records['trips'][$tripId],
            'open_entries' => array_values(array_filter($records['entries'], static fn (array $entry): bool => !$entry['removed'])),
            'cart' => array_values(array_filter($records['purchased_entries'],
                static fn (array $purchase): bool => $purchase['trip_id'] === $tripId)),
        ];
        if (isset($state['start_store_id'])) {
            $snapshot['store'] = $records['stores'][$state['start_store_id']];
            $snapshot['trip_count'] = count($records['trips']);
        }
        return $snapshot;
    }

    public static function validate(mixed $body): array {
        if (!is_array($body) || !self::id($body['id'] ?? null) || !self::id($body['trip_id'] ?? null)) {
            throw new InvalidArgumentException('INVALID_OPERATION');
        }
        $action = $body['action'] ?? null;
        if ($action === 'start' && count($body) === 4 && self::id($body['store_id'] ?? null)) {
            return ['id' => $body['id'], 'action' => $action, 'trip_id' => $body['trip_id'], 'store_id' => $body['store_id']];
        }
        if (!is_int($body['expected_revision'] ?? null) || $body['expected_revision'] < 1) {
            throw new InvalidArgumentException('INVALID_OPERATION');
        }
        $operation = [
            'id' => $body['id'],
            'action' => $action,
            'trip_id' => $body['trip_id'],
            'expected_revision' => $body['expected_revision'],
        ];
        if ($action === 'restore' && count($body) === 4) {
            return $operation;
        }
        if ($action === 'finish' && count($body) === 6) {
            return $operation + [
                'expected_sources' => self::revisions($body['expected_sources'] ?? null, 0, 2),
                'expected_purchases' => self::revisions($body['expected_purchases'] ?? null, 1, 257),
            ];
        }
        if ($action === 'return_partial' && count($body) === 8 && self::id($body['purchase_id'] ?? null)
            && is_int($body['expected_purchase_revision'] ?? null) && $body['expected_purchase_revision'] >= 1
            && is_string($body['quantity'] ?? null) && strlen($body['quantity']) <= 22) {
            return $operation + [
                'purchase_id' => $body['purchase_id'], 'expected_purchase_revision' => $body['expected_purchase_revision'],
                'expected_sources' => self::revisions($body['expected_sources'] ?? null, 0, 2),
                'quantity' => $body['quantity'],
            ];
        }
        if ($action === 'check_group' && count($body) === 6 && self::id($body['product_id'] ?? null)) {
            return $operation + [
                'product_id' => $body['product_id'],
                'expected_sources' => self::revisions($body['expected_sources'] ?? null, 1, 2),
            ];
        }
        if ($action !== 'partial_purchase' || count($body) !== 7 || !self::id($body['product_id'] ?? null)) {
            throw new InvalidArgumentException('INVALID_OPERATION');
        }
        $sources = self::revisions($body['expected_sources'] ?? null, 1, 2);
        $amounts = $body['amounts'] ?? null;
        if (!is_array($amounts) || count($amounts) < 1 || array_diff_key($amounts, $sources) !== []) {
            throw new InvalidArgumentException('INVALID_OPERATION');
        }
        foreach ($amounts as $quantity) {
            if ($quantity !== null && (!is_string($quantity) || strlen($quantity) > 22)) {
                throw new InvalidArgumentException('INVALID_QUANTITY');
            }
        }
        ksort($amounts);
        return $operation + ['product_id' => $body['product_id'], 'expected_sources' => $sources, 'amounts' => $amounts];
    }

    public static function apply(array $state, string $owner, array $op): array {
        $key = 'op_' . $op['id'];
        $fingerprint = hash('sha256', json_encode([$owner, $op], JSON_THROW_ON_ERROR));
        if (isset($state['receipts'][$key])) {
            $saved = $state['receipts'][$key];
            $result = hash_equals($saved['fingerprint'], $fingerprint)
                ? $saved['result'] : ['id' => $op['id'], 'status' => 'rejected', 'code' => 'OPERATION_ID_CONFLICT'];
            return ['state' => $state, 'result' => $result, 'changed' => false];
        }
        if (count($state['receipts']) >= self::MAX_RECEIPTS) {
            throw new OverflowException('shopping_test_capacity_reached');
        }
        $result = ['id' => $op['id'], 'status' => 'confirmed'];
        try {
            $records = $state['records'];
            if ($op['action'] === 'start') {
                if (($state['start_store_id'] ?? null) !== $op['store_id']) {
                    throw new DomainException('ENTITY_NOT_FOUND');
                }
                $state = array_replace($state, ShoppingActions::start($records, $op['store_id'], $op['trip_id'], new DateTimeImmutable()));
            } else {
                if ($op['trip_id'] !== $state['trip_id']) {
                    throw new DomainException('ENTITY_NOT_FOUND');
                }
                $state['records'] = match ($op['action']) {
                    'restore' => ShoppingActions::restore($records, $op['trip_id'], $op['expected_revision']),
                    'finish' => ShoppingActions::finish($records, $op['trip_id'], $op['expected_revision'],
                        $op['expected_sources'], $op['expected_purchases'], new DateTimeImmutable()),
                    'return_partial' => ShoppingActions::returnPartial($records, $op['trip_id'], $op['expected_revision'],
                        $op['purchase_id'], $op['expected_purchase_revision'], $op['expected_sources'], $op['quantity']),
                    'check_group' => ShoppingActions::checkGroup(
                        $records, $op['trip_id'], $op['expected_revision'], $op['product_id'],
                        $op['expected_sources'], count($records['purchased_entries']) + 1, new DateTimeImmutable()
                    ),
                    'partial_purchase' => ShoppingActions::buyPartial(
                        $records, $op['trip_id'], $op['expected_revision'], $op['product_id'],
                        $op['expected_sources'], $op['amounts'], count($records['purchased_entries']) + 1,
                        new DateTimeImmutable()
                    ),
                };
            }
            $result['snapshot'] = self::snapshot($state);
        } catch (DomainException $error) {
            $result['status'] = 'rejected';
            $result['code'] = $error->getMessage();
        }
        $state['receipts'][$key] = ['fingerprint' => $fingerprint, 'result' => $result];
        return ['state' => $state, 'result' => $result, 'changed' => true];
    }

    private static function id(mixed $value): bool {
        return is_string($value) && preg_match('/\A[0-9a-f]{32}\z/', $value) === 1;
    }

    private static function revisions(mixed $values, int $min, int $max): array {
        if (!is_array($values) || count($values) < $min || count($values) > $max) {
            throw new InvalidArgumentException('INVALID_OPERATION');
        }
        foreach ($values as $id => $revision) {
            if (!self::id($id) || !is_int($revision) || $revision < 1) {
                throw new InvalidArgumentException('INVALID_OPERATION');
            }
        }
        ksort($values);
        return $values;
    }
}
