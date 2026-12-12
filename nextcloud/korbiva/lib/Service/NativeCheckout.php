<?php
declare(strict_types=1);

namespace OCA\Korbiva\Service;

use DateTimeImmutable;
use DomainException;
use InvalidArgumentException;

final class NativeCheckout {
    public const BATCH_LIMIT = 16;
    public const CART_LIMIT = 1000;
    public const ARCHIVE_PAGE = 30;

    public static function validate(array $operation): array {
        $type = $operation['type'];
        if ($type === 'trip.start') {
            if (!array_key_exists('store_id', $operation)) {
                throw new InvalidArgumentException();
            }
            $store = $operation['store_id'];
            return ['type' => $type, 'store_id' => $store === null ? null : self::id($store)];
        }
        $result = ['type' => $type, 'trip_id' => self::id($operation['trip_id'] ?? null),
            'expected_revision' => self::revision($operation['expected_revision'] ?? null)];
        if ($type === 'trip.restore') {
            return $result;
        }
        if ($type === 'trip.check') {
            $groups = $operation['groups'] ?? null;
            if (!is_array($groups) || !array_is_list($groups) || count($groups) < 1 || count($groups) > self::BATCH_LIMIT) {
                throw new InvalidArgumentException();
            }
            $checked = [];
            foreach ($groups as $group) {
                $product = self::id($group['product_id'] ?? null);
                if (isset($checked[$product])) {
                    throw new InvalidArgumentException();
                }
                $checked[$product] = self::revisions($group['expected_sources'] ?? null, 1, 500);
            }
            return $result + ['groups' => $checked];
        }
        if ($type === 'trip.buy_partial') {
            $sources = self::revisions($operation['expected_sources'] ?? null, 1, 500);
            $amounts = $operation['source_amounts'] ?? null;
            if (!is_array($amounts) || $amounts === [] || array_diff_key($amounts, $sources) !== []) {
                throw new InvalidArgumentException();
            }
            $amounts = array_map([NativePlanning::class, 'quantity'], $amounts);
            ksort($amounts);
            return $result + ['product_id' => self::id($operation['product_id'] ?? null),
                'expected_sources' => $sources, 'source_amounts' => $amounts];
        }
        $result['expected_sources'] = self::revisions($operation['expected_sources'] ?? null, 0, 500);
        $result['expected_purchases'] = self::revisions($operation['expected_purchases'] ?? null, $type === 'trip.cancel' ? 0 : 1, self::CART_LIMIT);
        return $type === 'trip.undo' ? $result + ['product_id' => self::id($operation['product_id'] ?? null)] : $result;
    }

    public static function apply(array $records, string $owner, string $id, array $op, int $version): array {
        $now = new DateTimeImmutable();
        $type = $op['type'];
        if ($type === 'trip.start') {
            return ShoppingActions::start($records, $op['store_id'], $id, $now);
        }
        $trip = $op['trip_id'];
        $revision = $op['expected_revision'];
        if ($type === 'trip.check' || $type === 'trip.buy_partial') {
            $partial = $type === 'trip.buy_partial';
            $groups = $partial ? [$op['product_id'] => $op['expected_sources']] : $op['groups'];
            $newParts = $partial ? count($op['source_amounts']) : array_sum(array_map('count', $groups));
            if (count($records['purchased_entries']) + $newParts > self::CART_LIMIT) {
                throw new DomainException('CART_FULL');
            }
            foreach ($groups as $product => $sources) {
                $previous = $records['purchased_entries'];
                $records = $partial
                    ? ShoppingActions::buyPartial($records, $trip, $revision, $product, $sources, $op['source_amounts'], $version, $now)
                    : ShoppingActions::checkGroup($records, $trip, $revision, $product, $sources, $version, $now);
                $revision++;
                foreach (array_diff_key($records['purchased_entries'], $previous) as $key => $purchase) {
                    $records['purchased_entries'][$key]['checked_by'] = $owner;
                    $records['purchased_entries'][$key]['check_batch_index'] = $revision;
                }
            }
        } elseif ($type === 'trip.undo') {
            $records = ShoppingActions::returnGroup($records, $trip, $revision, $op['product_id'],
                $op['expected_sources'], $op['expected_purchases']);
        } elseif ($type === 'trip.cancel') {
            $records = ShoppingActions::cancel($records, $trip, $revision, $op['expected_sources'], $op['expected_purchases'], $now);
            $records['trips'][$trip]['finished_by'] = $owner;
        } elseif ($type === 'trip.finish') {
            $records = ShoppingActions::finish($records, $trip, $revision, $op['expected_sources'], $op['expected_purchases'], $now);
            $records['trips'][$trip]['finished_by'] = $owner;
            $records['trips'][$trip]['archived_at_version'] = $version;
            $records['trips'][$trip]['learning'] = self::purchaseOrder($records['purchased_entries']);
            $records['trips'][$trip]['product_count'] = count(array_unique(array_column(array_filter(
                $records['purchased_entries'], static fn (array $p): bool => $p['status'] === 'archived'), 'product_id')));
        } else {
            $records = ShoppingActions::restore($records, $trip, $revision);
        }
        return ['records' => $records, 'trip_id' => $trip];
    }

    private static function purchaseOrder(array $purchases): array {
        $eligible = array_filter($purchases, static fn (array $p): bool =>
            $p['status'] === 'archived' && ($p['checked_by'] ?? '') !== '');
        usort($eligible, static fn (array $a, array $b): int =>
            [$a['check_order'], $a['check_batch_index'] ?? 0] <=> [$b['check_order'], $b['check_batch_index'] ?? 0]);
        return array_values(array_unique(array_column($eligible, 'product_id')));
    }

    public static function tripSummary(array $trip): array {
        return array_intersect_key($trip, array_flip(['id', 'store_id', 'store_name_fallback', 'state', 'revision',
            'finished_at', 'finished_by', 'product_count']));
    }

    public static function detail(array $trip, array $purchases): array {
        $wanted = $trip['state'] === 'closed' ? 'archived' : 'checked';
        $visible = array_filter($purchases, static fn (array $purchase): bool => $purchase['status'] === $wanted);
        return ['trip' => self::tripSummary($trip), 'purchases' => array_values(array_map(
            static fn (array $purchase): array => array_intersect_key($purchase, array_flip(['id', 'revision',
                'product_id', 'product_name_fallback', 'quantity', 'unit_snapshot'])), $visible))];
    }

    private static function id(mixed $id): string {
        if (!is_string($id) || preg_match('/\A[0-9a-f]{32}\z/', $id) !== 1) {
            throw new InvalidArgumentException();
        }
        return $id;
    }

    private static function revision(mixed $revision): int {
        if (!is_int($revision) || $revision < 1) {
            throw new InvalidArgumentException();
        }
        return $revision;
    }

    private static function revisions(mixed $values, int $min, int $max): array {
        if (!is_array($values) || count($values) < $min || count($values) > $max) {
            throw new InvalidArgumentException();
        }
        foreach ($values as $id => $revision) {
            self::id((string)$id);
            self::revision($revision);
        }
        ksort($values);
        return $values;
    }
}
