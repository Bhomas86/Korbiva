<?php
declare(strict_types=1);

namespace OCA\Korbiva\Service;

use OCP\IDBConnection;

final class ShoppingRehearsalStore {
    public const TABLE = 'korbiva_shopping_test';
    private RehearsalStateStore $storage;

    public function __construct(IDBConnection $database) {
        $this->storage = new RehearsalStateStore($database, self::TABLE);
    }

    public function prepare(): bool {
        return $this->storage->prepare(ShoppingRehearsal::seed());
    }

    public function snapshot(): ?array {
        $row = $this->storage->load();
        return $row === null ? null : ShoppingRehearsal::snapshot($row['state']);
    }

    public function apply(string $owner, array $operation): ?array {
        return $this->storage->mutate(static fn (array $state): array => ShoppingRehearsal::apply($state, $owner, $operation));
    }
}
