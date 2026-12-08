<?php
declare(strict_types=1);

namespace OCA\Korbiva\Service;

use DomainException;

final class ShoppingDataset {
    public const KINDS = [
        'stores', 'products', 'units', 'entries', 'trips', 'purchased_entries',
        'history', 'metadata', 'entry_lifecycle', 'logo_assets',
    ];

    /** Map verified transfer rows to records addressed by their business IDs. */
    public static function fromTransfer(array $bundle): array {
        $records = array_fill_keys(self::KINDS, []);
        foreach ($bundle['tables']['domain_objects'] as $row) {
            $kind = $row['kind'];
            if ($kind === 'presence') {
                continue;
            }
            $id = $row['id'];
            self::require(preg_match('/\A[0-9a-f]{' . ($kind === 'logo_assets' ? 64 : 32) . '}\z/', $id) === 1,
                'domain-id-invalid');
            $body = json_decode($row['body'], true, 32, JSON_THROW_ON_ERROR);
            if ($kind === 'metadata') {
                unset($body['device_owners'], $body['client_protocol'], $body['capabilities']);
            }
            $records[$kind][$id] = $body;
        }
        foreach ($bundle['tables']['entries'] as $entry) {
            $id = $entry['entry_id'];
            self::require(is_string($id) && preg_match('/\A[0-9a-f]{32}\z/', $id) === 1, 'entry-id-invalid');
            $entry['removed'] = (bool)$entry['removed'];
            $records['entries'][$id] = $entry;
        }
        self::validate($records);
        return $records;
    }

    private static function validate(array $records): void {
        $units = $records['units'];
        $products = $records['products'];
        $stores = $records['stores'];
        foreach ($products as $product) {
            $unitIds = $product['unit_ids'] ?? [];
            self::require(is_array($unitIds) && in_array($product['default_unit_id'] ?? null, $unitIds, true),
                'product-default-unit-invalid');
            foreach ($unitIds as $unitId) {
                self::require(is_string($unitId) && isset($units[$unitId]), 'product-unit-missing');
            }
        }
        foreach ($records['entries'] as $entry) {
            $product = $products[$entry['product_id']] ?? null;
            self::require($product !== null && isset($units[$entry['unit_id']]), 'entry-reference-missing');
            self::validateScope($stores, $entry);
        }
        foreach ($records['entry_lifecycle'] as $id => $lifecycle) {
            self::require(isset($records['entries'][$id]), 'lifecycle-entry-missing');
        }
        foreach ($records['trips'] as $trip) {
            self::require(isset($stores[$trip['store_id']]), 'trip-store-missing');
        }
        foreach ($records['purchased_entries'] as $purchase) {
            $source = $records['entries'][$purchase['source_entry_id']] ?? null;
            self::require(isset($records['trips'][$purchase['trip_id']], $products[$purchase['product_id']],
                $units[$purchase['unit_snapshot']['id']]) && $source !== null
                && $source['product_id'] === $purchase['product_id'], 'purchase-reference-missing');
            self::validateScope($stores, $purchase);
        }
        foreach ($stores as $store) {
            $ref = $store['logo'] ?? null;
            if ($ref === null) {
                continue;
            }
            $sha = $ref['sha256'] ?? '';
            $encoded = $records['logo_assets'][$sha]['png_base64'] ?? '';
            $raw = is_string($encoded) ? base64_decode($encoded, true) : false;
            self::require($raw !== false && strlen($raw) === ($ref['bytes'] ?? null)
                && hash_equals($sha, hash('sha256', $raw)), 'store-logo-invalid');
        }
    }

    private static function validateScope(array $stores, array $row): void {
        self::require(($row['list_scope'] === 'general' && $row['store_id'] === null)
            || ($row['list_scope'] === 'store' && isset($stores[$row['store_id']])), 'list-scope-invalid');
    }

    private static function require(bool $valid, string $reason): void {
        if (!$valid) {
            throw new DomainException($reason);
        }
    }
}
