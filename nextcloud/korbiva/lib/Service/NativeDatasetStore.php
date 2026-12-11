<?php
declare(strict_types=1);

namespace OCA\Korbiva\Service;

use DomainException;
use OCP\DB\QueryBuilder\IQueryBuilder;
use OCP\IDBConnection;
use Throwable;

final class NativeDatasetStore {
    public const DATASET = 'korbiva_dataset';
    public const RECORDS = 'korbiva_records';
    private const REHEARSAL_ID = 1;
    private const LIVE_ID = 2;
    private const MAX_LIST_ITEMS = 500;

    public function __construct(private IDBConnection $database) {
    }

    public function prepareList(): void {
        $this->database->insertIgnoreConflict(self::DATASET, [
            'id' => self::LIVE_ID,
            'source_version' => 0,
            'source_sha256' => bin2hex(random_bytes(32)),
        ]);
    }

    public function listPrepared(): bool {
        return $this->binding(self::LIVE_ID) !== false;
    }

    public function generalList(): ?array {
        for ($attempt = 0; $attempt < 4; $attempt++) {
            $binding = $this->binding(self::LIVE_ID);
            if ($binding === false) {
                return null;
            }
            $records = $this->readRecords(['entries', 'products'], self::LIVE_ID);
            if ($this->binding(self::LIVE_ID) === $binding) {
                $items = [];
                foreach ($records['entries'] as $entry) {
                    if ($entry['removed'] || $entry['store_id'] !== null) {
                        continue;
                    }
                    $items[] = [
                        'id' => $entry['entry_id'],
                        'name' => $records['products'][$entry['product_id']]['name'],
                    ];
                }
                usort($items, static fn (array $a, array $b): int => strnatcasecmp($a['name'], $b['name']) ?: strcmp($a['id'], $b['id']));
                return ['dataset' => $binding['source_sha256'], 'version' => (int)$binding['source_version'], 'items' => $items];
            }
        }
        return null;
    }

    public function addToGeneralList(string $owner, string $dataset, string $id, string $name): ?array {
        $fingerprint = hash('sha256', $owner . "\0" . $name);
        $this->database->beginTransaction();
        try {
            $binding = $this->binding(self::LIVE_ID);
            if ($binding === false || $binding['source_sha256'] !== $dataset) {
                $this->database->rollBack();
                return ['status' => 'dataset_changed', 'id' => $id];
            }
            $version = (int)$binding['source_version'];
            $query = $this->database->getQueryBuilder();
            $advanced = $query->update(self::DATASET)
                ->set('source_version', $query->createNamedParameter($version + 1, IQueryBuilder::PARAM_INT))
                ->where($query->expr()->eq('id', $query->createNamedParameter(self::LIVE_ID, IQueryBuilder::PARAM_INT)))
                ->andWhere($query->expr()->eq('source_version', $query->createNamedParameter($version, IQueryBuilder::PARAM_INT)))
                ->andWhere($query->expr()->eq('source_sha256', $query->createNamedParameter($dataset)))
                ->executeStatement();
            if ($advanced !== 1) {
                $this->database->rollBack();
                return null;
            }
            $records = $this->readRecords(['entries', 'products', 'list_operations'], self::LIVE_ID);
            $previous = $records['list_operations'][$id] ?? null;
            if ($previous !== null) {
                $this->database->rollBack();
                return $previous['fingerprint'] === $fingerprint
                    ? $previous['receipt'] : ['status' => 'operation_conflict', 'id' => $id];
            }
            if (count($records['entries']) >= self::MAX_LIST_ITEMS) {
                $this->database->rollBack();
                return ['status' => 'list_full', 'id' => $id];
            }

            $productId = substr(hash('sha256', $name), 0, 32);
            if (!isset($records['products'][$productId])) {
                $this->insertListRecord('products', $productId, ['id' => $productId, 'revision' => 1, 'name' => $name]);
            }
            $this->insertListRecord('entries', $id, [
                'entry_id' => $id, 'product_id' => $productId, 'store_id' => null,
                'quantity' => null, 'unit_id' => null, 'revision' => 1, 'removed' => false,
            ]);
            $receipt = ['status' => 'confirmed', 'id' => $id, 'version' => $version + 1];
            $this->insertListRecord('list_operations', $id, ['fingerprint' => $fingerprint, 'receipt' => $receipt]);
            $this->database->commit();
            return $receipt;
        } catch (Throwable $error) {
            $this->database->rollBack();
            throw $error;
        }
    }

    private function insertListRecord(string $kind, string $id, array $record): void {
        $this->insert(self::RECORDS, [
            'dataset_id' => self::LIVE_ID, 'kind' => $kind, 'record_id' => $id,
            'payload' => json_encode($record, JSON_THROW_ON_ERROR | JSON_UNESCAPED_UNICODE),
        ]);
    }

    public function overview(): ?array {
        $binding = $this->binding();
        if ($binding === false) {
            return null;
        }
        return ShoppingOverview::fromRecords((int)$binding['source_version'], $this->readRecords(ShoppingOverview::KINDS));
    }

    public function quantityTestSource(int $version): array {
        $binding = $this->binding();
        if ($binding === false || (int)$binding['source_version'] !== $version) {
            throw new DomainException('quantity_test_source_version_mismatch');
        }
        $records = $this->readRecords(['stores', 'products', 'units', 'entries']);
        $entries = array_filter($records['entries'], static fn (array $entry): bool => !$entry['removed']);
        ksort($entries);
        $entry = reset($entries);
        if ($entry === false) {
            throw new DomainException('quantity_test_needs_open_entry');
        }
        return [
            'source_version' => $version,
            'source_sha256' => $binding['source_sha256'],
            'entry' => ['id' => $entry['entry_id'], 'revision' => $entry['revision']] + ShoppingOverview::openItem($records, $entry),
        ];
    }

    public function import(array $records, int $version, string $sha256, bool $write): array {
        $this->database->beginTransaction();
        try {
            $existing = $this->binding();
            if ($existing === false) {
                if (!$write) {
                    throw new DomainException('native-dataset-not-found');
                }
                $this->insert(self::DATASET, [
                    'id' => self::REHEARSAL_ID,
                    'source_version' => $version,
                    'source_sha256' => $sha256,
                ]);
                foreach ($records as $kind => $group) {
                    foreach ($group as $id => $record) {
                        $this->insert(self::RECORDS, [
                            'dataset_id' => self::REHEARSAL_ID, 'kind' => $kind, 'record_id' => $id,
                            'payload' => json_encode($record, JSON_THROW_ON_ERROR | JSON_PRESERVE_ZERO_FRACTION),
                        ]);
                    }
                }
            } elseif ((int)$existing['source_version'] !== $version || $existing['source_sha256'] !== $sha256) {
                throw new DomainException('native-dataset-bound-to-other-source');
            }
            $saved = $this->readRecords();
            foreach ($records as $kind => $group) {
                if (count($group) !== count($saved[$kind])) {
                    throw new DomainException('native-records-mismatch');
                }
                foreach ($group as $id => $original) {
                    if (($saved[$kind][$id] ?? null) !== $original) {
                        throw new DomainException('native-records-mismatch');
                    }
                }
            }
            $checks = ShoppingChecks::run($saved);
            $this->database->commit();
        } catch (Throwable $error) {
            $this->database->rollBack();
            throw $error;
        }

        return ['records' => $saved, 'written' => $existing === false, 'shopping_checks' => $checks];
    }

    private function binding(int $datasetId = self::REHEARSAL_ID): array|false {
        $query = $this->database->getQueryBuilder();
        $result = $query->select('source_version', 'source_sha256')->from(self::DATASET)
            ->where($query->expr()->eq('id', $query->createNamedParameter($datasetId, IQueryBuilder::PARAM_INT)))
            ->executeQuery();
        try {
            return $result->fetchAssociative();
        } finally {
            $result->closeCursor();
        }
    }

    private function readRecords(?array $kinds = null, int $datasetId = self::REHEARSAL_ID): array {
        $records = array_fill_keys($kinds ?? ShoppingDataset::KINDS, []);
        $query = $this->database->getQueryBuilder();
        $result = $query->select('kind', 'record_id', 'payload')->from(self::RECORDS)
            ->where($query->expr()->eq('dataset_id', $query->createNamedParameter($datasetId, IQueryBuilder::PARAM_INT)));
        if ($kinds !== null) {
            $query->andWhere($query->expr()->in('kind', $query->createNamedParameter($kinds, IQueryBuilder::PARAM_STR_ARRAY)));
        }
        $result = $query->executeQuery();
        try {
            while (($saved = $result->fetchAssociative()) !== false) {
                $kind = $saved['kind'];
                if (!array_key_exists($kind, $records)) {
                    throw new DomainException('native-record-kind-invalid');
                }
                $records[$kind][$saved['record_id']] = json_decode($saved['payload'], true, 32, JSON_THROW_ON_ERROR);
            }
        } finally {
            $result->closeCursor();
        }
        return $records;
    }

    private function insert(string $table, array $values): void {
        $query = $this->database->getQueryBuilder();
        foreach ($values as $column => $value) {
            $values[$column] = is_int($value)
                ? $query->createNamedParameter($value, IQueryBuilder::PARAM_INT)
                : $query->createNamedParameter($value);
        }
        if ($query->insert($table)->values($values)->executeStatement() !== 1) {
            throw new DomainException('native-record-insert-failed');
        }
    }
}
