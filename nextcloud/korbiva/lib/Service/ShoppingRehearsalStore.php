<?php
declare(strict_types=1);

namespace OCA\Korbiva\Service;

use OCP\IDBConnection;

final class ShoppingRehearsalStore {
    public const TABLE = 'korbiva_shopping_test';

    public function __construct(private IDBConnection $database) {
    }

    public function prepare(bool $android = false): bool {
        return $this->storage($android)->prepare(ShoppingRehearsal::seed());
    }

    public function snapshot(bool $android = false): ?array {
        $row = $this->storage($android)->load();
        return $row === null ? null : ShoppingRehearsal::snapshot($row['state']);
    }

    public function apply(string $owner, array $operation, bool $android = false): ?array {
        return $this->storage($android)->mutate(static fn (array $state): array => ShoppingRehearsal::apply($state, $owner, $operation));
    }

    private function storage(bool $android): RehearsalStateStore {
        return new RehearsalStateStore($this->database, self::TABLE, $android ? 2 : 1);
    }
}
