<?php
declare(strict_types=1);

namespace OCA\Korbiva\Service;

use DomainException;
use OCP\DB\QueryBuilder\IQueryBuilder;
use OCP\IDBConnection;

final class QuantityTestStore {
    public const TABLE = 'korbiva_quantity_test';
    private const TEST_ID = 1;

    public function __construct(private IDBConnection $database) {
    }

    public function prepare(array $source): bool {
        $created = $this->database->insertIgnoreConflict(self::TABLE, [
            'id' => self::TEST_ID,
            'generation' => 0,
            'payload' => json_encode($source + ['receipts' => []], JSON_THROW_ON_ERROR),
        ]) === 1;
        $state = $this->load()['state'] ?? null;
        if ($state === null || $state['source_version'] !== $source['source_version']
            || $state['source_sha256'] !== $source['source_sha256'] || $state['entry']['id'] !== $source['entry']['id']) {
            throw new DomainException('quantity_test_source_mismatch');
        }
        return $created;
    }

    public function snapshot(): ?array {
        $row = $this->load();
        return $row === null ? null : [
            'source_version' => $row['state']['source_version'],
            'entry' => $row['state']['entry'],
        ];
    }

    public function prepareBatch(array $source): bool {
        $this->prepare($source);
        $result = $this->mutate(static function (array $state): array {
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
        $row = $this->load();
        return isset($row['state']['batch_entries']) ? [
            'source_version' => $row['state']['source_version'],
            'entries' => array_values($row['state']['batch_entries']),
        ] : null;
    }

    public function apply(string $owner, array $operation): ?array {
        return $this->mutate(static fn (array $state): array => QuantityTest::apply($state, $owner, $operation));
    }

    public function applyBatch(string $owner, array $operations): ?array {
        return $this->mutate(static function (array $state) use ($owner, $operations): ?array {
            if (!isset($state['batch_entries'])) {
                return null;
            }
            $next = QuantityTest::applyBatch($state, $owner, $operations);
            $next['result'] = ['results' => $next['results']];
            return $next;
        });
    }

    private function mutate(callable $change): ?array {
        for ($attempt = 0; $attempt < 4; $attempt++) {
            $row = $this->load();
            if ($row === null) {
                return null;
            }
            $next = $change($row['state']);
            if ($next === null) {
                return null;
            }
            if (!$next['changed'] || $this->commit($row['generation'], $next['state'])) {
                return $next['result'];
            }
        }
        return null;
    }

    private function load(): ?array {
        $query = $this->database->getQueryBuilder();
        $result = $query->select('generation', 'payload')->from(self::TABLE)
            ->where($query->expr()->eq('id', $query->createNamedParameter(self::TEST_ID, IQueryBuilder::PARAM_INT)))
            ->executeQuery();
        try {
            $row = $result->fetchAssociative();
        } finally {
            $result->closeCursor();
        }
        return $row === false ? null : [
            'generation' => (int)$row['generation'],
            'state' => json_decode($row['payload'], true, 16, JSON_THROW_ON_ERROR),
        ];
    }

    private function commit(int $generation, array $state): bool {
        // A single atomic update saves the new revision and the receipt together.
        $query = $this->database->getQueryBuilder();
        return $query->update(self::TABLE)
            ->set('generation', $query->createNamedParameter($generation + 1, IQueryBuilder::PARAM_INT))
            ->set('payload', $query->createNamedParameter(json_encode($state, JSON_THROW_ON_ERROR)))
            ->where($query->expr()->eq('id', $query->createNamedParameter(self::TEST_ID, IQueryBuilder::PARAM_INT)))
            ->andWhere($query->expr()->eq('generation', $query->createNamedParameter($generation, IQueryBuilder::PARAM_INT)))
            ->executeStatement() === 1;
    }
}
