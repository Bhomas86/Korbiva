<?php
declare(strict_types=1);

namespace OCA\Korbiva\Service;

use DateTimeImmutable;
use DomainException;

final class ShoppingActions {
    public static function start(array $records, ?string $storeId, string $requestedId, DateTimeImmutable $startedAt): array {
        $storeName = $storeId === null ? 'Allgemeiner Einkauf'
            : ($records['stores'][$storeId]['name'] ?? throw new DomainException('ENTITY_NOT_FOUND'));
        foreach ($records['trips'] as $trip) {
            if ($trip['store_id'] === $storeId && $trip['state'] === 'active') {
                return ['records' => $records, 'trip_id' => $trip['id']];
            }
        }
        if (isset($records['trips'][$requestedId])) {
            throw new DomainException('ENTITY_EXISTS');
        }
        if (self::openForStore($records, $storeId) === []) {
            throw new DomainException('EMPTY_TRIP');
        }
        $records['trips'][$requestedId] = [
            'id' => $requestedId, 'store_id' => $storeId, 'store_name_fallback' => $storeName,
            'state' => 'active', 'revision' => 1, 'is_final' => false,
            'creation_ordinal' => max([0, ...array_column($records['trips'], 'creation_ordinal')]) + 1,
            'started_at' => $startedAt->format(DATE_ATOM),
            'first_finished_at' => null, 'finished_at' => null,
            'first_completion_ordinal' => null, 'completion_revision' => 0,
        ];
        return ['records' => $records, 'trip_id' => $requestedId];
    }

    public static function restore(array $records, string $tripId, int $revision): array {
        $trip = self::trip($records, $tripId, $revision);
        if ($trip['state'] !== 'closed') {
            throw new DomainException('TRIP_NOT_CLOSED');
        }

        $newerCompletions = 0;
        $activeForStore = false;
        foreach ($records['trips'] as $other) {
            if ($other['store_id'] === $trip['store_id']) {
                if ($other['creation_ordinal'] > $trip['creation_ordinal']) {
                    throw new DomainException('RESTORE_NEWER_STORE_TRIP');
                }
                $activeForStore = $activeForStore || $other['state'] === 'active';
            }
            if ($other['state'] !== 'cancelled' && $other['first_completion_ordinal'] !== null
                && $other['first_completion_ordinal'] > $trip['first_completion_ordinal']) {
                $newerCompletions++;
            }
        }
        if ($newerCompletions >= 3) {
            throw new DomainException('RESTORE_TOO_OLD');
        }
        if ($activeForStore) {
            throw new DomainException('TRIP_ALREADY_ACTIVE');
        }

        $trip['state'] = 'active';
        $trip['is_final'] = false;
        $trip['revision']++;
        $records['trips'][$tripId] = $trip;
        foreach ($records['purchased_entries'] as &$purchase) {
            if ($purchase['trip_id'] === $tripId && $purchase['status'] !== 'cancelled') {
                $purchase['status'] = 'checked';
                $purchase['revision']++;
            }
        }
        unset($purchase);
        return $records;
    }

    public static function checkGroup(
        array $records, string $tripId, int $revision, string $productId,
        array $expectedSources, int $checkOrder, DateTimeImmutable $checkedAt
    ): array {
        $entries = array_intersect_key($records['entries'], $expectedSources);
        $amounts = array_column($entries, 'quantity', 'entry_id');
        return self::buyPartial($records, $tripId, $revision, $productId, $expectedSources, $amounts, $checkOrder, $checkedAt);
    }

    /** Source amounts are already allocated in each source's original unit. */
    public static function buyPartial(
        array $records, string $tripId, int $revision, string $productId,
        array $expectedSources, array $amounts, int $checkOrder, DateTimeImmutable $checkedAt
    ): array {
        $trip = self::trip($records, $tripId, $revision);
        if ($trip['state'] !== 'active') {
            throw new DomainException('TRIP_NOT_ACTIVE');
        }
        $product = $records['products'][$productId] ?? throw new DomainException('ENTITY_NOT_FOUND');
        $sources = self::sourceRevisions($records, $trip['store_id'], $productId);
        ksort($expectedSources);
        if ($sources === [] || $sources !== $expectedSources) {
            throw new DomainException('GROUP_CHANGED');
        }
        if ($amounts === [] || array_diff_key($amounts, $sources) !== []) {
            throw new DomainException('INVALID_OPERATION');
        }

        foreach ($amounts as $sourceId => $amount) {
            $entry = $records['entries'][$sourceId];
            if (($entry['quantity'] === null) !== ($amount === null)) {
                throw new DomainException('INVALID_QUANTITY');
            }
            $bought = $amount === null ? null : self::formatQuantity(...self::quantity($amount));
            $remaining = $bought === null ? null : self::subtract($entry['quantity'], $bought);
            $records['entries'][$sourceId]['quantity'] = $remaining;
            $records['entries'][$sourceId]['removed'] = $remaining === null;
            $records['entries'][$sourceId]['revision']++;
            if ($remaining === null) {
                $records['entry_lifecycle'][$sourceId] = ['id' => $sourceId, 'reason' => 'purchased'];
            }

            $id = bin2hex(random_bytes(16));
            $records['purchased_entries'][$id] = [
                'id' => $id,
                'trip_id' => $tripId,
                'product_id' => $productId,
                'product_name_fallback' => $product['name'],
                'checked_at' => $checkedAt->format(DATE_ATOM),
                'checked_by' => null,
                'check_order' => $checkOrder,
                'source_entry_id' => $sourceId,
                'list_scope' => $entry['list_scope'],
                'store_id' => $entry['store_id'],
                'quantity' => $bought,
                'original_quantity' => $bought,
                'returned_quantity' => '0',
                'unit_snapshot' => $records['units'][$entry['unit_id']] ?? null,
                'revision' => 1,
                'status' => 'checked',
            ];
        }
        $records['trips'][$tripId]['revision']++;
        return $records;
    }

    public static function returnPartial(
        array $records, string $tripId, int $revision, string $purchaseId, int $purchaseRevision,
        array $expectedSources, string $amount
    ): array {
        $trip = self::trip($records, $tripId, $revision);
        if ($trip['state'] !== 'active') {
            throw new DomainException('TRIP_NOT_ACTIVE');
        }
        $purchase = $records['purchased_entries'][$purchaseId] ?? null;
        if ($purchase === null || $purchase['trip_id'] !== $tripId || $purchase['status'] !== 'checked'
            || $purchase['revision'] !== $purchaseRevision) {
            throw new DomainException('PURCHASES_CHANGED');
        }
        $sources = self::sourceRevisions($records, $trip['store_id'], $purchase['product_id']);
        ksort($expectedSources);
        if ($sources !== $expectedSources) {
            throw new DomainException('SOURCE_CHANGED');
        }
        $originId = $purchase['source_entry_id'];
        $origin = $records['entries'][$originId] ?? null;
        if ($origin === null || $origin['product_id'] !== $purchase['product_id']
            || $origin['list_scope'] !== $purchase['list_scope'] || $origin['store_id'] !== $purchase['store_id']
            || $origin['unit_id'] !== $purchase['unit_snapshot']['id']
            || ($origin['removed'] && ($records['entry_lifecycle'][$originId]['reason'] ?? null) !== 'purchased')) {
            throw new DomainException('SOURCE_CHANGED');
        }
        $quantity = $purchase['quantity'];
        if ($quantity === null || ($remaining = self::subtract($quantity, $amount)) === null) {
            throw new DomainException('INVALID_QUANTITY');
        }
        $targets = array_filter(self::openForStore($records, $trip['store_id']), static fn (array $entry): bool =>
            $entry['product_id'] === $origin['product_id'] && $entry['list_scope'] === $origin['list_scope']
            && $entry['store_id'] === $origin['store_id'] && $entry['unit_id'] === $origin['unit_id']);
        if (count($targets) > 1) {
            throw new DomainException('AMBIGUOUS_MERGE');
        }
        if ($targets === []) {
            $id = bin2hex(random_bytes(16));
            $records['entries'][$id] = array_replace($origin, [
                'entry_id' => $id, 'revision' => 1, 'removed' => false, 'quantity' => self::formatQuantity(...self::quantity($amount)),
            ]);
        } else {
            $id = array_key_first($targets);
            $records['entries'][$id]['quantity'] = self::add($targets[$id]['quantity'], $amount);
            $records['entries'][$id]['revision']++;
        }
        $purchase['quantity'] = $remaining;
        $purchase['returned_quantity'] = self::add($purchase['returned_quantity'], $amount);
        $purchase['revision']++;
        $records['purchased_entries'][$purchaseId] = $purchase;
        $records['trips'][$tripId]['revision']++;
        return $records;
    }

    public static function returnGroup(
        array $records, string $tripId, int $revision, string $productId,
        array $expectedSources, array $expectedPurchases
    ): array {
        $trip = self::trip($records, $tripId, $revision);
        if ($trip['state'] !== 'active') {
            throw new DomainException('TRIP_NOT_ACTIVE');
        }
        if (self::sourceRevisions($records, $trip['store_id'], $productId) !== $expectedSources) {
            throw new DomainException('SOURCE_CHANGED');
        }
        $purchases = array_filter($records['purchased_entries'], static fn (array $p): bool =>
            $p['trip_id'] === $tripId && $p['product_id'] === $productId && $p['status'] === 'checked');
        $actualRevisions = array_column($purchases, 'revision', 'id');
        ksort($actualRevisions);
        if ($actualRevisions === [] || $actualRevisions !== $expectedPurchases) {
            throw new DomainException('PURCHASES_CHANGED');
        }
        foreach ($purchases as $id => $purchase) {
            $sourceId = $purchase['source_entry_id'];
            $source = $records['entries'][$sourceId] ?? null;
            $unitId = $purchase['unit_snapshot']['id'] ?? null;
            if ($source === null || $source['product_id'] !== $productId || $source['unit_id'] !== $unitId
                || $source['store_id'] !== $purchase['store_id']
                || ($source['removed'] && ($records['entry_lifecycle'][$sourceId]['reason'] ?? null) !== 'purchased')) {
                throw new DomainException('SOURCE_CHANGED');
            }
            $quantity = $purchase['quantity'];
            if (!$source['removed'] && ($source['quantity'] === null) !== ($quantity === null)) {
                throw new DomainException('SOURCE_CHANGED');
            }
            $source['quantity'] = $source['removed'] || $quantity === null
                ? $quantity : self::add($source['quantity'], $quantity);
            $source['removed'] = false;
            $source['revision']++;
            $records['entries'][$sourceId] = $source;
            $records['purchased_entries'][$id]['status'] = 'cancelled';
            $records['purchased_entries'][$id]['revision']++;
        }
        $records['trips'][$tripId]['revision']++;
        return $records;
    }

    public static function cancel(
        array $records, string $tripId, int $revision, array $expectedSources,
        array $expectedPurchases, DateTimeImmutable $cancelledAt
    ): array {
        $trip = self::trip($records, $tripId, $revision);
        if ($trip['state'] !== 'active') {
            throw new DomainException('TRIP_NOT_ACTIVE');
        }
        self::checkOpenRevisions($records, $trip['store_id'], $expectedSources);
        $purchases = array_filter($records['purchased_entries'],
            static fn (array $purchase): bool => $purchase['trip_id'] === $tripId && $purchase['status'] === 'checked');
        $actualRevisions = array_column($purchases, 'revision', 'id');
        ksort($actualRevisions);
        if ($actualRevisions !== $expectedPurchases) {
            throw new DomainException('PURCHASES_CHANGED');
        }
        $groups = [];
        foreach ($purchases as $purchase) {
            $groups[$purchase['product_id']][$purchase['id']] = $purchase['revision'];
        }
        foreach ($groups as $product => $parts) {
            ksort($parts);
            $sources = self::sourceRevisions($records, $trip['store_id'], $product);
            $records = self::returnGroup($records, $tripId, $revision, $product, $sources, $parts);
            $revision++;
        }
        $trip = $records['trips'][$tripId];
        $trip['state'] = 'cancelled';
        $trip['is_final'] = false;
        $trip['finished_at'] = $cancelledAt->format(DATE_ATOM);
        $trip['revision']++;
        unset($trip['learning'], $trip['product_count']);
        $records['trips'][$tripId] = $trip;
        return $records;
    }

    public static function finish(
        array $records, string $tripId, int $revision, array $expectedSources,
        array $expectedPurchases, DateTimeImmutable $finishedAt
    ): array {
        $trip = self::trip($records, $tripId, $revision);
        if ($trip['state'] !== 'active') {
            throw new DomainException('TRIP_NOT_ACTIVE');
        }
        self::checkOpenRevisions($records, $trip['store_id'], $expectedSources);
        $purchases = array_filter($records['purchased_entries'],
            static fn (array $purchase): bool => $purchase['trip_id'] === $tripId && $purchase['status'] === 'checked');
        if ($purchases === []) {
            throw new DomainException('NO_PURCHASES');
        }
        $purchaseRevisions = array_map(static fn (array $purchase): int => $purchase['revision'], $purchases);
        ksort($purchaseRevisions);
        ksort($expectedPurchases);
        if ($purchaseRevisions !== $expectedPurchases) {
            throw new DomainException('PURCHASES_CHANGED');
        }
        $firstCompletion = $trip['first_completion_ordinal'] === null;
        if ($firstCompletion) {
            $ordinals = array_column($records['trips'], 'first_completion_ordinal');
            $trip['first_completion_ordinal'] = max(0, ...$ordinals) + 1;
            $trip['first_finished_at'] = $finishedAt->format(DATE_ATOM);
        }
        // A test checkout created before this field existed already had a first completion.
        $trip['completion_revision'] = ($trip['completion_revision'] ?? ($firstCompletion ? 0 : 1)) + 1;
        $trip['state'] = 'closed';
        $trip['is_final'] = true;
        $trip['finished_at'] = $finishedAt->format(DATE_ATOM);
        $trip['revision']++;
        $records['trips'][$tripId] = $trip;
        foreach ($purchases as $id => $purchase) {
            $purchase['status'] = 'archived';
            $purchase['revision']++;
            $records['purchased_entries'][$id] = $purchase;
        }
        return $records;
    }

    private static function checkOpenRevisions(array $records, ?string $storeId, array $expected): void {
        $sources = array_map(static fn (array $entry): int => $entry['revision'], self::openForStore($records, $storeId));
        ksort($sources);
        ksort($expected);
        if ($sources !== $expected) {
            throw new DomainException('SOURCE_CHANGED');
        }
    }

    public static function sourceRevisions(array $records, ?string $storeId, string $productId): array {
        $revisions = [];
        foreach (self::openForStore($records, $storeId) as $id => $entry) {
            if ($entry['product_id'] === $productId) {
                $revisions[$id] = $entry['revision'];
            }
        }
        ksort($revisions);
        return $revisions;
    }

    private static function openForStore(array $records, ?string $storeId): array {
        return array_filter($records['entries'], static fn (array $entry): bool => !$entry['removed']
            && ($entry['list_scope'] === 'general' || ($storeId !== null && $entry['store_id'] === $storeId)));
    }

    private static function trip(array $records, string $id, int $revision): array {
        $trip = $records['trips'][$id] ?? throw new DomainException('ENTITY_NOT_FOUND');
        if ($trip['revision'] !== $revision) {
            throw new DomainException('VERSION_CONFLICT');
        }
        return $trip;
    }

    private static function quantity(mixed $value): array {
        if (!is_string($value) || !preg_match('/\A(0|[1-9][0-9]{0,11})(?:\.([0-9]{1,9}))?\z/', $value, $parts)) {
            throw new DomainException('INVALID_QUANTITY');
        }
        $whole = (int)$parts[1];
        $fraction = (int)str_pad($parts[2] ?? '', 9, '0');
        if (($whole === 0 && $fraction === 0) || $whole > 999999999000
            || ($whole === 999999999000 && $fraction !== 0)) {
            throw new DomainException('INVALID_QUANTITY');
        }
        return [$whole, $fraction];
    }

    private static function subtract(string $available, string $bought): ?string {
        $total = self::quantity($available);
        $part = self::quantity($bought);
        if ($part > $total) {
            throw new DomainException('INVALID_QUANTITY');
        }
        if ($part === $total) {
            return null;
        }
        $whole = $total[0] - $part[0];
        $fraction = $total[1] - $part[1];
        if ($fraction < 0) {
            $whole--;
            $fraction += 1000000000;
        }
        return self::formatQuantity($whole, $fraction);
    }

    private static function add(?string $available, string $amount): string {
        $left = $available === '0' ? [0, 0] : self::quantity($available);
        $right = self::quantity($amount);
        $fraction = $left[1] + $right[1];
        $total = self::formatQuantity($left[0] + $right[0] + intdiv($fraction, 1000000000), $fraction % 1000000000);
        self::quantity($total);
        return $total;
    }

    private static function formatQuantity(int $whole, int $fraction): string {
        if ($fraction === 0) {
            return (string)$whole;
        }
        return $whole . '.' . rtrim(str_pad((string)$fraction, 9, '0', STR_PAD_LEFT), '0');
    }
}
