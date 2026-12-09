<?php
declare(strict_types=1);

namespace OCA\Korbiva\Service;

use DomainException;
use OCP\IDBConnection;

final class QuantityTestStore {
    public const TABLE = 'korbiva_quantity_test';
    private RehearsalStateStore $storage;

    public function __construct(IDBConnection $database) {
        $this->storage = new RehearsalStateStore($database, self::TABLE);
    }

    public function prepare(array $source): bool {
        $created = $this->storage->prepare($source + ['receipts' => []]);
        $state = $this->storage->load()['state'] ?? null;
        if ($state === null || $state['source_version'] !== $source['source_version']
            || $state['source_sha256'] !== $source['source_sha256'] || $state['entry']['id'] !== $source['entry']['id']) {
            throw new DomainException('quantity_test_source_mismatch');
        }
        return $created;
    }

    public function snapshot(): ?array {
        $row = $this->storage->load();
        return $row === null ? null : [
            'source_version' => $row['state']['source_version'],
            'entry' => $row['state']['entry'],
        ];
    }

    public function prepareBatch(array $source): bool {
        $this->prepare($source);
        $result = $this->storage->mutate(static function (array $state): array {
            if (isset($state['batch_entries'])) {
                return ['state' => $state, 'result' => ['created' => false], 'changed' => false];
            }
            $state['batch_entries'] = QuantityTest::seedBatch();
            return ['state' => $state, 'result' => ['created' => true], 'changed' => true];
        });
        if ($result === null) {
            throw new DomainException('quantity_batch_preparation_retry');
        }
        return $result['created'];
    }

    public function batchSnapshot(): ?array {
        $row = $this->storage->load();
        return isset($row['state']['batch_entries']) ? [
            'source_version' => $row['state']['source_version'],
            'entries' => array_values($row['state']['batch_entries']),
        ] : null;
    }

    public function apply(string $owner, array $operation): ?array {
        return $this->storage->mutate(static fn (array $state): array => QuantityTest::apply($state, $owner, $operation));
    }

    public function applyBatch(string $owner, array $operations): ?array {
        return $this->storage->mutate(static function (array $state) use ($owner, $operations): ?array {
            if (!isset($state['batch_entries'])) {
                return null;
            }
            $next = QuantityTest::applyBatch($state, $owner, $operations);
            $next['result'] = ['results' => $next['results']];
            return $next;
        });
    }
}
