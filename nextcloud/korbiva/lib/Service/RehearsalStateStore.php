<?php
declare(strict_types=1);

namespace OCA\Korbiva\Service;

use OCP\DB\QueryBuilder\IQueryBuilder;
use OCP\IDBConnection;

final class RehearsalStateStore {
    private const TEST_ID = 1;

    public function __construct(private IDBConnection $database, private string $table) {
    }

    public function prepare(array $state): bool {
        return $this->database->insertIgnoreConflict($this->table, [
            'id' => self::TEST_ID,
            'generation' => 0,
            'payload' => json_encode($state, JSON_THROW_ON_ERROR),
        ]) === 1;
    }

    public function mutate(callable $change): ?array {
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

    public function load(): ?array {
        $query = $this->database->getQueryBuilder();
        $result = $query->select('generation', 'payload')->from($this->table)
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
        return $query->update($this->table)
            ->set('generation', $query->createNamedParameter($generation + 1, IQueryBuilder::PARAM_INT))
            ->set('payload', $query->createNamedParameter(json_encode($state, JSON_THROW_ON_ERROR)))
            ->where($query->expr()->eq('id', $query->createNamedParameter(self::TEST_ID, IQueryBuilder::PARAM_INT)))
            ->andWhere($query->expr()->eq('generation', $query->createNamedParameter($generation, IQueryBuilder::PARAM_INT)))
            ->executeStatement() === 1;
    }
}
