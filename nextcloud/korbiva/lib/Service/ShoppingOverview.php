<?php
declare(strict_types=1);

namespace OCA\Korbiva\Service;

final class ShoppingOverview {
    public const KINDS = ['stores', 'products', 'units', 'entries', 'trips'];
    public const MAX_OPEN = 50;
    public const MAX_RECENT = 5;

    public static function fromRecords(int $version, array $records): array {
        $open = array_filter($records['entries'], static fn (array $entry): bool => !$entry['removed']);
        $closed = array_filter($records['trips'],
            static fn (array $trip): bool => $trip['state'] === 'closed' && $trip['is_final']);
        uasort($closed, static fn (array $a, array $b): int => strcmp($b['finished_at'], $a['finished_at'])
            ?: ($b['first_completion_ordinal'] <=> $a['first_completion_ordinal']));

        $items = [];
        ksort($open);
        foreach (array_slice($open, 0, self::MAX_OPEN) as $entry) {
            $items[] = self::openItem($records, $entry);
        }
        $recent = [];
        foreach (array_slice($closed, 0, self::MAX_RECENT) as $trip) {
            $recent[] = [
                'store' => $trip['store_name_fallback'] ?? $records['stores'][$trip['store_id']]['name'],
                'finished_at' => $trip['finished_at'],
            ];
        }
        return [
            'version' => $version,
            'stores_count' => count($records['stores']),
            'open_count' => count($open),
            'closed_count' => count($closed),
            'open_items' => $items,
            'recent_trips' => $recent,
        ];
    }

    public static function openItem(array $records, array $entry): array {
        return [
            'name' => $records['products'][$entry['product_id']]['name'],
            'quantity' => $entry['quantity'],
            'unit' => $records['units'][$entry['unit_id']]['symbol'],
            'store' => $entry['store_id'] === null ? null : $records['stores'][$entry['store_id']]['name'],
        ];
    }
}
