<?php
declare(strict_types=1);

namespace OCA\Korbiva\Service;

use InvalidArgumentException;

final class NativePlanning {
    public const KINDS = ['entries', 'products', 'stores', 'units'];

    public static function units(array $units): array {
        foreach (['Stk' => 'Stück', 'g' => 'Gramm', 'kg' => 'Kilogramm', 'ml' => 'Milliliter', 'l' => 'Liter'] as $symbol => $name) {
            $id = self::key('unit', $symbol);
            $units[$id] = ['id' => $id, 'name' => $name, 'symbol' => $symbol, 'revision' => 1];
        }
        return $units;
    }

    public static function validName(mixed $name, int $max = 120): bool {
        return is_string($name) && trim($name) === $name && preg_match('/\S/u', $name) === 1
            && preg_match('/\A[^\p{Cc}]{1,' . $max . '}\z/u', $name) === 1;
    }

    public static function key(string $kind, string $name): string {
        return substr(hash('sha256', $kind . "\0" . $name), 0, 32);
    }

    public static function validate(mixed $operation): array {
        if (!is_array($operation)) {
            throw new InvalidArgumentException();
        }
        $type = $operation['type'] ?? null;
        $validated = match ($type) {
            'entry.add' => [
                'type' => $type, 'name' => self::name($operation['name'] ?? null),
                'store_id' => self::id($operation['store_id'] ?? null, true),
                'quantity' => self::quantity($operation['quantity'] ?? null),
                'unit_id' => self::id($operation['unit_id'] ?? null, true),
                'planning_session_id' => self::id($operation['planning_session_id'] ?? null, true),
            ],
            'entry.quantity.set' => [
                'type' => $type, 'entry_id' => self::id($operation['entry_id'] ?? null),
                'expected_revision' => self::revision($operation['expected_revision'] ?? null),
                'quantity' => self::quantity($operation['quantity'] ?? null),
                'unit_id' => self::id($operation['unit_id'] ?? null, true),
            ],
            'entry.remove' => [
                'type' => $type, 'entry_id' => self::id($operation['entry_id'] ?? null),
                'expected_revision' => self::revision($operation['expected_revision'] ?? null),
            ],
            'store.logo.set' => [
                'type' => $type, 'store_id' => self::id($operation['store_id'] ?? null),
                'expected_revision' => self::revision($operation['expected_revision'] ?? null),
                'website' => NativeStoreLogo::website($operation['website'] ?? null),
                'png_base64' => self::logo($operation),
            ],
            'store.rename' => [
                'type' => $type, 'store_id' => self::id($operation['store_id'] ?? null),
                'expected_revision' => self::revision($operation['expected_revision'] ?? null),
                'name' => self::name($operation['name'] ?? null),
            ],
            'product.update' => [
                'type' => $type, 'product_id' => self::id($operation['product_id'] ?? null),
                'expected_revision' => self::revision($operation['expected_revision'] ?? null),
                'name' => self::name($operation['name'] ?? null),
                'default_unit_id' => self::id($operation['default_unit_id'] ?? null, true),
            ],
            'product.create', 'store.create' => ['type' => $type, 'name' => self::name($operation['name'] ?? null)],
            'unit.create' => [
                'type' => $type, 'name' => self::name($operation['name'] ?? null),
                'symbol' => self::name($operation['symbol'] ?? null, 16),
            ],
            'trip.start', 'trip.check', 'trip.buy_partial', 'trip.undo', 'trip.finish', 'trip.cancel', 'trip.restore' => NativeCheckout::validate($operation),
            default => throw new InvalidArgumentException(),
        };
        if (($validated['planning_session_id'] ?? null) === null) {
            unset($validated['planning_session_id']);
        }
        if ($type === 'entry.add' && isset($operation['product_id'])) {
            $validated['product_id'] = self::id($operation['product_id']);
        }
        if ($type === 'product.create' && isset($operation['default_unit_id'])) {
            $validated['default_unit_id'] = self::id($operation['default_unit_id']);
        }
        return $validated;
    }

    private static function logo(array $operation): ?string {
        if (!array_key_exists('png_base64', $operation)) {
            throw new InvalidArgumentException();
        }
        $value = $operation['png_base64'];
        return $value === null ? null : base64_encode(NativeStoreLogo::decode($value));
    }

    private static function name(mixed $name, int $max = 120): string {
        if (!self::validName($name, $max)) {
            throw new InvalidArgumentException();
        }
        return $name;
    }

    private static function id(mixed $id, bool $nullable = false): ?string {
        if ($id === null && $nullable) {
            return null;
        }
        if (!is_string($id) || preg_match('/\A[0-9a-f]{32}\z/', $id) !== 1) {
            throw new InvalidArgumentException();
        }
        return $id;
    }

    public static function quantity(mixed $quantity): ?string {
        if ($quantity === null) {
            return null;
        }
        if (!is_string($quantity) || preg_match('/\A(?:0|[1-9][0-9]{0,8})(?:\.[0-9]{0,5}[1-9])?\z/', $quantity) !== 1
            || $quantity === '0' || (str_starts_with($quantity, '999999999.'))) {
            throw new InvalidArgumentException();
        }
        return $quantity;
    }

    private static function revision(mixed $revision): int {
        if (!is_int($revision) || $revision < 1) {
            throw new InvalidArgumentException();
        }
        return $revision;
    }
}
