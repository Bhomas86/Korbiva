<?php
declare(strict_types=1);

namespace OCA\Korbiva\Service;

final class NativeLearning {
    private const PLAN_LIMIT = 1200;
    private const TRIP_LIMIT = 1200;

    public static function record(array $record, array $operation, string $product, int $version): array {
        $id = $operation['planning_session_id'] . ':' . ($operation['store_id'] ?? 'general');
        $plans = $record['plans'] ?? [];
        $plan = $plans[$id] ?? ['id' => $id, 'store' => $operation['store_id'], 'products' => []];
        if (in_array($product, $plan['products'], true)) {
            return $record;
        }
        $plan['products'][] = $product;
        $plan['at'] = gmdate(DATE_ATOM);
        unset($plans[$id]);
        $plans[$id] = $plan;
        return ['revision' => $version, 'plans' => array_slice($plans, -self::PLAN_LIMIT, null, true)];
    }

    public static function trips(array $trips): array {
        $eligible = array_filter($trips, static fn (array $trip): bool =>
            $trip['store_id'] !== null && $trip['state'] === 'closed' && $trip['is_final'] && ($trip['learning'] ?? []) !== []);
        usort($eligible, static fn (array $a, array $b): int => $b['archived_at_version'] <=> $a['archived_at_version']);
        return array_map(static fn (array $trip): array => [
            'id' => $trip['id'], 'store' => $trip['store_id'], 'at' => $trip['finished_at'], 'products' => $trip['learning'],
        ], array_slice($eligible, 0, self::TRIP_LIMIT));
    }
}
