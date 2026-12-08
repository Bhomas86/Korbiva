<?php
declare(strict_types=1);

namespace OCA\Korbiva\Service;

use DateTimeImmutable;
use DomainException;

final class ShoppingChecks {
    public static function run(array $records): array {
        return [
            'restore' => self::checkRestore($records),
            'partial_purchase' => self::checkPartialPurchase($records),
            'changes_saved' => false,
        ];
    }

    private static function checkRestore(array $records): string {
        $candidates = array_filter($records['trips'], static fn (array $trip): bool => $trip['state'] === 'closed');
        uasort($candidates, static fn (array $a, array $b): int => $b['first_completion_ordinal'] <=> $a['first_completion_ordinal']);
        foreach ($candidates as $id => $trip) {
            try {
                $restored = ShoppingActions::restore($records, $id, $trip['revision']);
            } catch (DomainException $error) {
                if (in_array($error->getMessage(), ['RESTORE_NEWER_STORE_TRIP', 'RESTORE_TOO_OLD', 'TRIP_ALREADY_ACTIVE'], true)) {
                    continue;
                }
                throw $error;
            }
            $session = $restored['trips'][$id];
            self::check($session['id'] === $id && $session['state'] === 'active' && !$session['is_final']
                && $session['first_completion_ordinal'] === $trip['first_completion_ordinal']
                && $session['revision'] === $trip['revision'] + 1
                && $restored['entries'] === $records['entries'], 'native-restore-check-failed');
            $cart = 0;
            foreach ($records['purchased_entries'] as $purchaseId => $purchase) {
                if ($purchase['trip_id'] === $id && $purchase['status'] !== 'cancelled') {
                    $purchase['status'] = 'checked';
                    $purchase['revision']++;
                    $cart++;
                }
                self::check($restored['purchased_entries'][$purchaseId] === $purchase, 'native-restore-cart-check-failed');
            }
            self::check($cart > 0, 'native-restore-cart-empty');
            return 'passed';
        }
        return 'no_eligible_purchase';
    }

    private static function checkPartialPurchase(array $records): string {
        if ($records['products'] === [] || $records['stores'] === []) {
            return 'no_catalog';
        }
        $product = reset($records['products']);
        $store = reset($records['stores']);
        $tripId = bin2hex(random_bytes(16));
        $generalId = bin2hex(random_bytes(16));
        $storeEntryId = bin2hex(random_bytes(16));
        $records['trips'][$tripId] = [
            'id' => $tripId, 'store_id' => $store['id'], 'revision' => 1, 'state' => 'active',
        ];
        $entry = [
            'product_id' => $product['id'], 'unit_id' => $product['default_unit_id'],
            'revision' => 1, 'removed' => false,
        ];
        $records['entries'][$generalId] = $entry + [
            'entry_id' => $generalId, 'list_scope' => 'general', 'store_id' => null, 'quantity' => '2.1',
        ];
        $records['entries'][$storeEntryId] = $entry + [
            'entry_id' => $storeEntryId, 'list_scope' => 'store', 'store_id' => $store['id'], 'quantity' => '1',
        ];
        $sources = ShoppingActions::sourceRevisions($records, $store['id'], $product['id']);
        $after = ShoppingActions::buyPartial($records, $tripId, 1, $product['id'], $sources,
            [$generalId => '1.2', $storeEntryId => '1'], 1, new DateTimeImmutable());

        $general = $after['entries'][$generalId];
        $specific = $after['entries'][$storeEntryId];
        self::check($general['list_scope'] === 'general' && $general['store_id'] === null
            && $general['quantity'] === '0.9' && !$general['removed'] && $specific['removed']
            && $specific['store_id'] === $store['id'], 'native-partial-purchase-check-failed');
        $cart = [];
        foreach ($after['purchased_entries'] as $purchase) {
            if ($purchase['trip_id'] === $tripId && $purchase['status'] === 'checked') {
                $cart[$purchase['source_entry_id']] = [$purchase['quantity'], $purchase['store_id']];
            }
        }
        self::check($cart === [$generalId => ['1.2', null], $storeEntryId => ['1', $store['id']]],
            'native-partial-purchase-cart-check-failed');
        return 'passed';
    }

    private static function check(bool $valid, string $reason): void {
        if (!$valid) {
            throw new DomainException($reason);
        }
    }
}
