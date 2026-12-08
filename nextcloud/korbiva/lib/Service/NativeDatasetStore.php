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

    public function __construct(private IDBConnection $database) {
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

    private function binding(): array|false {
        $query = $this->database->getQueryBuilder();
        $result = $query->select('source_version', 'source_sha256')->from(self::DATASET)
            ->where($query->expr()->eq('id', $query->createNamedParameter(self::REHEARSAL_ID, IQueryBuilder::PARAM_INT)))
            ->executeQuery();
        try {
            return $result->fetchAssociative();
        } finally {
            $result->closeCursor();
        }
    }

    private function readRecords(?array $kinds = null): array {
        $records = array_fill_keys(ShoppingDataset::KINDS, []);
        $query = $this->database->getQueryBuilder();
        $result = $query->select('kind', 'record_id', 'payload')->from(self::RECORDS)
            ->where($query->expr()->eq('dataset_id', $query->createNamedParameter(self::REHEARSAL_ID, IQueryBuilder::PARAM_INT)));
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
