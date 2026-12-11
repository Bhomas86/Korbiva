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

    public function generalList(bool $planning = false): ?array {
        for ($attempt = 0; $attempt < 4; $attempt++) {
            $binding = $this->binding(self::LIVE_ID);
            if ($binding === false) {
                return null;
            }
            $records = $this->readRecords(NativePlanning::KINDS, self::LIVE_ID);
            if ($this->binding(self::LIVE_ID) !== $binding) {
                continue;
            }

            $items = [];
            foreach ($records['entries'] as $entry) {
                if ($entry['removed'] || (!$planning && $entry['store_id'] !== null)) {
                    continue;
                }
                $item = ['id' => $entry['entry_id'], 'name' => $records['products'][$entry['product_id']]['name']];
                if ($planning) {
                    $item += array_intersect_key($entry, array_flip(['store_id', 'quantity', 'unit_id', 'revision']));
                }
                $items[] = $item;
            }
            $list = ['dataset' => $binding['source_sha256'], 'version' => (int)$binding['source_version'], 'items' => self::byName($items)];
            if ($planning) {
                $list += [
                    'stores' => self::byName($records['stores']),
                    'products' => self::byName($records['products']),
                    'units' => self::byName(NativePlanning::units($records['units'])),
                ];
            }
            return $list;
        }
        return null;
    }

    private static function byName(array $items): array {
        usort($items, static fn (array $a, array $b): int => strnatcasecmp($a['name'], $b['name']) ?: strcmp($a['id'], $b['id']));
        return $items;
    }

    public function addToGeneralList(string $owner, string $dataset, string $id, string $name): ?array {
        return $this->mutateList($dataset, $id, hash('sha256', $owner . "\0" . $name), [
            'type' => 'entry.add', 'name' => $name, 'store_id' => null, 'quantity' => null, 'unit_id' => null,
        ]);
    }

    public function applyPlanning(string $owner, string $dataset, string $id, array $operation): ?array {
        $fingerprint = hash('sha256', json_encode([$owner, $operation], JSON_THROW_ON_ERROR));
        return $this->mutateList($dataset, $id, $fingerprint, $operation);
    }

    private function mutateList(string $dataset, string $id, string $fingerprint, array $operation): ?array {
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
            $previous = $this->readListRecord('list_operations', $id);
            if ($previous !== null) {
                $this->database->rollBack();
                return $previous['fingerprint'] === $fingerprint
                    ? $previous['receipt'] : ['status' => 'operation_conflict', 'id' => $id];
            }
            $records = $this->readRecords(NativePlanning::KINDS, self::LIVE_ID);
            $status = $this->applyListChange($records, $id, $operation);
            if ($status !== 'confirmed') {
                $this->database->rollBack();
                return ['status' => $status, 'id' => $id];
            }
            $receipt = ['status' => 'confirmed', 'id' => $id, 'version' => $version + 1];
            $this->insertListRecord('list_operations', $id, ['fingerprint' => $fingerprint, 'receipt' => $receipt]);
            $this->database->commit();
            return $receipt;
        } catch (Throwable $error) {
            $this->database->rollBack();
            throw $error;
        }
    }

    private function readListRecord(string $kind, string $id): ?array {
        $query = $this->database->getQueryBuilder();
        $result = $query->select('payload')->from(self::RECORDS)
            ->where($query->expr()->eq('dataset_id', $query->createNamedParameter(self::LIVE_ID, IQueryBuilder::PARAM_INT)))
            ->andWhere($query->expr()->eq('kind', $query->createNamedParameter($kind)))
            ->andWhere($query->expr()->eq('record_id', $query->createNamedParameter($id)))
            ->executeQuery();
        try {
            $row = $result->fetchAssociative();
            return $row === false ? null : json_decode($row['payload'], true, 32, JSON_THROW_ON_ERROR);
        } finally {
            $result->closeCursor();
        }
    }

    public function storeLogo(string $storeId, string $digest): ?array {
        $store = $this->readListRecord('stores', $storeId);
        $reference = $store['logo'] ?? null;
        if ($reference === null || $reference['sha256'] !== $digest) {
            return null;
        }
        $asset = $this->readListRecord('logo_assets', $digest);
        return $asset === null ? null : $reference + ['png_base64' => $asset['png_base64']];
    }

    private function setStoreLogo(?array $store, array $operation): string {
        if ($store === null || $store['revision'] !== $operation['expected_revision']) {
            return 'store_changed';
        }
        $store['website'] = $operation['website'];
        $store['logo'] = null;
        if ($operation['png_base64'] !== null) {
            $raw = base64_decode($operation['png_base64'], true);
            $digest = hash('sha256', $raw);
            if ($this->readListRecord('logo_assets', $digest) === null) {
                $this->insertListRecord('logo_assets', $digest, ['png_base64' => $operation['png_base64']]);
            }
            $store['logo'] = ['sha256' => $digest, 'bytes' => strlen($raw)];
        }
        $store['revision']++;
        $this->updateListRecord('stores', $store['id'], $store);
        return 'confirmed';
    }

    private function applyListChange(array $records, string $id, array $operation): string {
        $type = $operation['type'];
        if ($type === 'store.logo.set') {
            return $this->setStoreLogo($records['stores'][$operation['store_id']] ?? null, $operation);
        }
        if ($type === 'store.create') {
            return $this->createCatalogRecord('stores', $records['stores'], $operation, 100);
        }
        if ($type === 'unit.create') {
            return $this->createCatalogRecord('units', NativePlanning::units($records['units']), $operation, 100);
        }
        if ($type === 'product.create') {
            return $this->createCatalogRecord('products', $records['products'], $operation, self::MAX_LIST_ITEMS);
        }

        $unitId = $operation['unit_id'];
        if ($unitId !== null && !isset(NativePlanning::units($records['units'])[$unitId])) {
            return 'unknown_unit';
        }
        if ($type === 'entry.quantity.set') {
            $entry = $records['entries'][$operation['entry_id']] ?? null;
            if ($entry === null || $entry['removed'] || $entry['revision'] !== $operation['expected_revision']) {
                return 'entry_changed';
            }
            $entry['quantity'] = $operation['quantity'];
            $entry['unit_id'] = $unitId;
            $entry['revision']++;
            $this->updateListRecord('entries', $entry['entry_id'], $entry);
            return 'confirmed';
        }

        $storeId = $operation['store_id'];
        if ($storeId !== null && !isset($records['stores'][$storeId])) {
            return 'unknown_store';
        }
        if (count($records['entries']) >= self::MAX_LIST_ITEMS) {
            return 'list_full';
        }
        $productId = substr(hash('sha256', $operation['name']), 0, 32);
        if (!isset($records['products'][$productId])) {
            $status = $this->createCatalogRecord('products', $records['products'], $operation, self::MAX_LIST_ITEMS);
            if ($status !== 'confirmed') {
                return $status;
            }
        }
        $this->insertListRecord('entries', $id, [
            'entry_id' => $id, 'product_id' => $productId, 'store_id' => $storeId,
            'list_scope' => $storeId === null ? 'general' : 'store',
            'quantity' => $operation['quantity'], 'unit_id' => $unitId, 'revision' => 1, 'removed' => false,
        ]);
        return 'confirmed';
    }

    private function createCatalogRecord(string $kind, array $records, array $operation, int $limit): string {
        $name = $operation['name'];
        $id = $kind === 'products' ? substr(hash('sha256', $name), 0, 32) : NativePlanning::key($kind, $name);
        if (isset($records[$id])) {
            return 'already_exists';
        }
        if (count($records) >= $limit) {
            return 'catalog_full';
        }
        $record = ['id' => $id, 'revision' => 1, 'name' => $name];
        if ($kind === 'units') {
            foreach ($records as $unit) {
                if ($unit['name'] === $name || $unit['symbol'] === $operation['symbol']) {
                    return 'already_exists';
                }
            }
            $record['symbol'] = $operation['symbol'];
        }
        $this->insertListRecord($kind, $id, $record);
        return 'confirmed';
    }

    private function updateListRecord(string $kind, string $id, array $record): void {
        $query = $this->database->getQueryBuilder();
        $changed = $query->update(self::RECORDS)
            ->set('payload', $query->createNamedParameter(json_encode($record, JSON_THROW_ON_ERROR)))
            ->where($query->expr()->eq('dataset_id', $query->createNamedParameter(self::LIVE_ID, IQueryBuilder::PARAM_INT)))
            ->andWhere($query->expr()->eq('kind', $query->createNamedParameter($kind)))
            ->andWhere($query->expr()->eq('record_id', $query->createNamedParameter($id)))
            ->executeStatement();
        if ($changed !== 1) {
            throw new DomainException('native-record-update-failed');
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
