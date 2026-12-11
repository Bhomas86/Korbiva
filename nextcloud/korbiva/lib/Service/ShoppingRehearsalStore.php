<?php
declare(strict_types=1);

namespace OCA\Korbiva\Service;

use OCP\IDBConnection;

final class ShoppingRehearsalStore {
    public const TABLE = 'korbiva_shopping_test';
    public const SAMPLE_IDS = ['terminal' => 1, 'android' => 2, 'start' => 3, 'android-start' => 4];

    public function __construct(private IDBConnection $database) {
    }

    public function prepare(string $sample = 'terminal'): bool {
        return $this->storage($sample)->prepare(ShoppingRehearsal::seed(in_array($sample, ['start', 'android-start'], true)));
    }

    public function snapshot(string $sample = 'terminal'): ?array {
        $row = $this->storage($sample)->load();
        return $row === null ? null : ShoppingRehearsal::snapshot($row['state']);
    }

    public function apply(string $owner, array $operation, string $sample = 'terminal'): ?array {
        return $this->storage($sample)->mutate(static fn (array $state): array => ShoppingRehearsal::apply($state, $owner, $operation));
    }

    private function storage(string $sample): RehearsalStateStore {
        return new RehearsalStateStore($this->database, self::TABLE, self::SAMPLE_IDS[$sample]);
    }
}
