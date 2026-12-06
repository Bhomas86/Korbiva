<?php
declare(strict_types=1);

namespace OCA\KorbivaPilot\Service;

use OCP\DB\QueryBuilder\IQueryBuilder;
use OCP\IDBConnection;
use RuntimeException;

final class PilotStore {
    public const TABLE = 'korbiva_pilot_list';
    public const LIST_ID = 1;

    public function __construct(private IDBConnection $database) {
    }

    public function version(): int {
        return (int)$this->load(false)['version'];
    }

    public function snapshot(): array {
        $row = $this->load(true);
        $data = json_decode($row['payload'], true, 16, JSON_THROW_ON_ERROR);
        return ['version' => (int)$row['version'], 'items' => array_values($data['items'])];
    }

    public function apply(string $owner, array $operations): ?array {
        for ($attempt = 0; $attempt < 4; $attempt++) {
            $row = $this->load(true);
            $data = json_decode($row['payload'], true, 16, JSON_THROW_ON_ERROR);
            $next = PilotList::apply($data, (int)$row['version'], $owner, $operations);
            if (!$next['changed'] || $this->commit((int)$row['generation'], $next)) {
                return ['version' => $next['version'], 'results' => $next['results']];
            }
        }
        return null;
    }

    private function load(bool $includePayload): array {
        $query = $this->database->getQueryBuilder();
        $query->select('version')->from(self::TABLE);
        if ($includePayload) {
            $query->addSelect('generation', 'payload');
        }
        $query->where($query->expr()->eq('id', $query->createNamedParameter(self::LIST_ID, IQueryBuilder::PARAM_INT)));
        $result = $query->executeQuery();
        try {
            $row = $result->fetchAssociative();
        } finally {
            $result->closeCursor();
        }
        if ($row === false) {
            throw new RuntimeException('pilot_list_unavailable');
        }
        return $row;
    }

    /** State and receipts move together via one database compare-and-swap. */
    private function commit(int $generation, array $next): bool {
        $query = $this->database->getQueryBuilder();
        $query->update(self::TABLE)
            ->set('generation', $query->createNamedParameter($generation + 1, IQueryBuilder::PARAM_INT))
            ->set('version', $query->createNamedParameter($next['version'], IQueryBuilder::PARAM_INT))
            ->set('payload', $query->createNamedParameter(json_encode($next['data'], JSON_THROW_ON_ERROR)))
            ->where($query->expr()->eq('id', $query->createNamedParameter(self::LIST_ID, IQueryBuilder::PARAM_INT)))
            ->andWhere($query->expr()->eq('generation', $query->createNamedParameter($generation, IQueryBuilder::PARAM_INT)));
        return $query->executeStatement() === 1;
    }
}
