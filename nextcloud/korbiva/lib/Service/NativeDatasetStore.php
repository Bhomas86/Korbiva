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

    public function generalList(bool $planning = false, ?string $owner = null, bool $includeGeneral = false, bool $detailedLogos = false): ?array {
        for ($attempt = 0; $attempt < 4; $attempt++) {
            $binding = $this->binding(self::LIVE_ID);
            if ($binding === false) {
                return null;
            }
            $kinds = $planning ? [...NativePlanning::KINDS, 'active_checkout', 'learning_signal'] : NativePlanning::KINDS;
            $records = $this->readRecords($kinds, self::LIVE_ID);
            $planRevision = $planning && $owner !== null ? ($this->readListRecord('learning_users', hash('sha256', $owner))['revision'] ?? 0) : 0;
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
                    $item += array_intersect_key($entry, array_flip(['product_id', 'store_id', 'quantity', 'unit_id', 'revision']));
                }
                $items[] = $item;
            }
            $list = ['dataset' => $binding['source_sha256'], 'version' => (int)$binding['source_version'], 'items' => self::byName($items)];
            if ($planning) {
                $active = array_values(array_filter(array_column($records['active_checkout'], 'trip'),
                    static fn (?array $trip): bool => $trip !== null && ($includeGeneral || $trip['store_id'] !== null)));
                foreach ($active as $index => $trip) {
                    if ($trip['store_id'] !== null) {
                        $active[$index]['store_name_fallback'] = $records['stores'][$trip['store_id']]['name'] ?? $trip['store_name_fallback'];
                    }
                }
                usort($active, static fn (array $a, array $b): int => strcmp($a['store_id'] ?? '', $b['store_id'] ?? ''));
                $stores = self::byName($records['stores']);
                if (!$detailedLogos) {
                    foreach ($stores as $index => $store) {
                        if (($store['logo']['bytes'] ?? 0) > NativeStoreLogo::LEGACY_MAX_BYTES) {
                            $stores[$index]['logo'] = null;
                        }
                    }
                }
                $list += [
                    'stores' => $stores,
                    'products' => self::byName($records['products']),
                    'units' => self::byName(NativePlanning::units($records['units'])),
                    'active_trips' => $active,
                    'learning_generation' => $planRevision . ':' . ($records['learning_signal']['shared']['revision'] ?? 0),
                    'learning_invalidations' => (object)($records['learning_signal']['shared']['invalidations'] ?? []),
                    'partial_purchase' => true,
                    'cancel_checkout' => true,
                    'entry_removal' => true,
                    'catalog_editing' => true,
                    'detailed_logos' => true,
                    'product_creation_unit' => true,
                ];
                if ($includeGeneral) {
                    $list['general_checkout'] = true;
                }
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
        return $this->mutateList($owner, $dataset, $id, hash('sha256', $owner . "\0" . $name), [
            'type' => 'entry.add', 'name' => $name, 'store_id' => null, 'quantity' => null, 'unit_id' => null,
        ]);
    }

    public function applyPlanning(string $owner, string $dataset, string $id, array $operation): ?array {
        $fingerprint = hash('sha256', json_encode([$owner, $operation], JSON_THROW_ON_ERROR));
        return $this->mutateList($owner, $dataset, $id, $fingerprint, $operation);
    }

    private function mutateList(string $owner, string $dataset, string $id, string $fingerprint, array $operation): ?array {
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
            $next = $version + 1;
            if (str_starts_with($operation['type'], 'trip.')) {
                try {
                    $this->applyCheckout($records, $owner, $id, $operation, $next);
                    $receipt = ['status' => 'confirmed', 'id' => $id, 'version' => $next];
                } catch (DomainException $error) {
                    $codes = ['EMPTY_TRIP', 'VERSION_CONFLICT', 'ENTITY_NOT_FOUND', 'ENTITY_EXISTS', 'GROUP_CHANGED',
                        'SOURCE_CHANGED', 'PURCHASES_CHANGED', 'TRIP_NOT_ACTIVE', 'TRIP_NOT_CLOSED', 'TRIP_ALREADY_ACTIVE',
                        'RESTORE_TOO_OLD', 'RESTORE_NEWER_STORE_TRIP', 'CART_FULL', 'LIST_FULL', 'NO_PURCHASES', 'INVALID_QUANTITY'];
                    if (!in_array($error->getMessage(), $codes, true)) {
                        throw $error;
                    }
                    $receipt = ['status' => 'checkout_conflict', 'id' => $id, 'code' => $error->getMessage()];
                }
            } else {
                $status = $this->applyListChange($records, $id, $operation, $owner, $next);
                if ($status !== 'confirmed') {
                    $this->database->rollBack();
                    return ['status' => $status, 'id' => $id];
                }
                $receipt = ['status' => 'confirmed', 'id' => $id, 'version' => $next];
            }
            $this->insertListRecord('list_operations', $id, ['fingerprint' => $fingerprint, 'receipt' => $receipt]);
            $this->database->commit();
            return $receipt;
        } catch (Throwable $error) {
            $this->database->rollBack();
            throw $error;
        }
    }

    private function applyCheckout(array $records, string $owner, string $id, array $operation, int $version): void {
        $type = $operation['type'];
        $tripId = $operation['trip_id'] ?? $id;
        $trip = $type === 'trip.start' ? null : $this->readListRecord('trips', $tripId);
        $records['trips'] = in_array($type, ['trip.start', 'trip.finish', 'trip.restore'], true)
            ? $this->readRecords(['trips'], self::LIVE_ID)['trips']
            : ($trip === null ? [] : [$tripId => $trip]);
        $records['purchased_entries'] = $trip === null ? [] : ($this->readListRecord('trip_baskets', $tripId)['purchases'] ?? []);
        $records['entry_lifecycle'] = [];
        $records['units'] = NativePlanning::units($records['units']);
        $returnsPurchases = in_array($type, ['trip.undo', 'trip.cancel'], true);
        if ($returnsPurchases) {
            foreach ($records['purchased_entries'] as $purchase) {
                if ($purchase['status'] === 'checked' && ($type === 'trip.cancel' || $purchase['product_id'] === $operation['product_id'])) {
                    $source = $purchase['source_entry_id'];
                    if (!isset($records['entries'][$source]) && ($spent = $this->readListRecord('spent_entries', $source)) !== null) {
                        $records['entries'][$source] = $spent;
                        $records['entry_lifecycle'][$source] = ['reason' => 'purchased'];
                    }
                }
            }
        }
        $result = NativeCheckout::apply($records, $owner, $id, $operation, $version);
        $updated = $result['records'];
        if ($returnsPurchases && count(array_filter($updated['entries'], static fn (array $entry): bool => !$entry['removed'])) > self::MAX_LIST_ITEMS) {
            throw new DomainException('LIST_FULL');
        }
        $tripId = $result['trip_id'];
        $currentTrip = $updated['trips'][$tripId];
        if (($records['trips'][$tripId] ?? null) === $currentTrip) {
            return;
        }
        $changedEntries = array_filter($updated['entries'], static fn (array $entry, string $id): bool =>
            $entry !== $records['entries'][$id], ARRAY_FILTER_USE_BOTH);
        if ($returnsPurchases) {
            try {
                foreach ($changedEntries as $entry) {
                    NativePlanning::quantity($entry['quantity']);
                }
            } catch (\InvalidArgumentException $error) {
                throw new DomainException('INVALID_QUANTITY', 0, $error);
            }
        }
        foreach ($changedEntries as $entryId => $entry) {
            if ($entry['removed']) {
                $this->retireListEntry($entry);
            } elseif ($records['entries'][$entryId]['removed']) {
                $this->insertListRecord('entries', $entryId, $entry);
                $this->deleteLiveRecord('spent_entries', $entryId);
            } else {
                $this->updateListRecord('entries', $entryId, $entry);
            }
        }
        $this->writeLiveRecord('trips', $tripId, $currentTrip);
        if ($updated['purchased_entries'] !== $records['purchased_entries']) {
            $this->writeLiveRecord('trip_baskets', $tripId, ['purchases' => $updated['purchased_entries']]);
        }
        $store = $currentTrip['store_id'];
        $this->writeLiveRecord('active_checkout', $store ?? 'general', [
            'trip' => $currentTrip['state'] === 'active' ? NativeCheckout::tripSummary($currentTrip) : null,
        ]);
        if ($type === 'trip.restore' || $type === 'trip.finish') {
            $signal = $this->readListRecord('learning_signal', 'shared') ?? ['invalidations' => []];
            $signal['revision'] = $version;
            if ($type === 'trip.restore' && $store !== null) {
                $signal['invalidations'][$store] = $version;
            }
            $this->writeLiveRecord('learning_signal', 'shared', $signal);
        }
    }

    public function checkout(string $id): ?array {
        return $this->consistentLiveRead(function (array $binding) use ($id): ?array {
            $trip = $this->readListRecord('trips', $id);
            if ($trip === null) {
                return null;
            }
            $basket = $this->readListRecord('trip_baskets', $id)['purchases'] ?? [];
            return $this->liveVersion($binding) + NativeCheckout::detail($trip, $basket);
        });
    }

    public function archive(int $before, ?string $store = null, bool $includeGeneral = false): ?array {
        return $this->consistentLiveRead(function (array $binding) use ($before, $store, $includeGeneral): array {
            $trips = array_filter($this->readRecords(['trips'], self::LIVE_ID)['trips'], static fn (array $trip): bool =>
                $trip['state'] === 'closed' && ($includeGeneral || $trip['store_id'] !== null)
                && ($store === null || ($trip['store_id'] ?? 'general') === $store)
                && ($before === 0 || $trip['archived_at_version'] < $before));
            usort($trips, static fn (array $a, array $b): int => $b['archived_at_version'] <=> $a['archived_at_version']);
            $page = array_slice($trips, 0, NativeCheckout::ARCHIVE_PAGE);
            return $this->liveVersion($binding) + [
                'trips' => array_map([NativeCheckout::class, 'tripSummary'], $page),
                'next' => count($trips) > count($page) ? end($page)['archived_at_version'] : null,
            ];
        });
    }

    public function learning(string $owner): ?array {
        return $this->consistentLiveRead(function (array $binding) use ($owner): array {
            $record = $this->readListRecord('learning_plans', hash('sha256', $owner));
            $signal = $this->readListRecord('learning_signal', 'shared');
            return $this->liveVersion($binding) + [
                'generation' => ($record['revision'] ?? 0) . ':' . ($signal['revision'] ?? 0),
                'plans' => array_values($record['plans'] ?? []),
                'trips' => NativeLearning::trips($this->readRecords(['trips'], self::LIVE_ID)['trips']),
            ];
        });
    }

    private function liveVersion(array $binding): array {
        return ['dataset' => $binding['source_sha256'], 'version' => (int)$binding['source_version']];
    }

    private function consistentLiveRead(callable $read): ?array {
        for ($attempt = 0; $attempt < 4; $attempt++) {
            $binding = $this->binding(self::LIVE_ID);
            if ($binding === false) {
                return null;
            }
            $result = $read($binding);
            if ($this->binding(self::LIVE_ID) === $binding) {
                return $result;
            }
        }
        return null;
    }

    private function writeLiveRecord(string $kind, string $id, array $record): void {
        if ($this->readListRecord($kind, $id) === null) {
            $this->insertListRecord($kind, $id, $record);
        } else {
            $this->updateListRecord($kind, $id, $record);
        }
    }

    private function deleteLiveRecord(string $kind, string $id): void {
        $query = $this->database->getQueryBuilder();
        $changed = $query->delete(self::RECORDS)
            ->where($query->expr()->eq('dataset_id', $query->createNamedParameter(self::LIVE_ID, IQueryBuilder::PARAM_INT)))
            ->andWhere($query->expr()->eq('kind', $query->createNamedParameter($kind)))
            ->andWhere($query->expr()->eq('record_id', $query->createNamedParameter($id)))
            ->executeStatement();
        if ($changed !== 1) {
            throw new DomainException('native-record-delete-failed');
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

    private function applyListChange(array $records, string $id, array $operation, string $owner, int $version): string {
        $type = $operation['type'];
        if ($type === 'store.logo.set') {
            return $this->setStoreLogo($records['stores'][$operation['store_id']] ?? null, $operation);
        }
        if ($type === 'store.create') {
            return $this->createCatalogRecord('stores', $records['stores'], $operation, 100);
        }
        if ($type === 'unit.create') {
            $units = NativePlanning::units($records['units']);
            return $this->createCatalogRecord('units', $units, $operation, 100);
        }
        if ($type === 'product.create') {
            $defaultUnit = $operation['default_unit_id'] ?? null;
            if ($defaultUnit !== null && !isset(NativePlanning::units($records['units'])[$defaultUnit])) {
                return 'unknown_unit';
            }
            return $this->createCatalogRecord('products', $records['products'], $operation, self::MAX_LIST_ITEMS);
        }
        if ($type === 'store.rename' || $type === 'product.update') {
            return $this->updateCatalogItem($records, $operation);
        }

        $unitId = $operation['unit_id'] ?? null;
        if ($unitId !== null && !isset(NativePlanning::units($records['units'])[$unitId])) {
            return 'unknown_unit';
        }
        if ($type === 'entry.quantity.set' || $type === 'entry.remove') {
            $entry = $records['entries'][$operation['entry_id']] ?? null;
            if ($entry === null || $entry['removed'] || $entry['revision'] !== $operation['expected_revision']) {
                return 'entry_changed';
            }
            $entry['revision']++;
            if ($type === 'entry.remove') {
                // A partially purchased entry can still be the origin of a cart position.
                $entry['quantity'] = null;
                $entry['removed'] = true;
                $this->retireListEntry($entry);
            } else {
                $entry['quantity'] = $operation['quantity'];
                $entry['unit_id'] = $unitId;
                $this->updateListRecord('entries', $entry['entry_id'], $entry);
            }
            return 'confirmed';
        }

        $storeId = $operation['store_id'];
        if ($storeId !== null && !isset($records['stores'][$storeId])) {
            return 'unknown_store';
        }
        if (count($records['entries']) >= self::MAX_LIST_ITEMS) {
            return 'list_full';
        }
        $productId = $operation['product_id'] ?? self::catalogIdByName($records['products'], $operation['name']);
        if ($productId !== null && !isset($records['products'][$productId])) {
            return 'product_changed';
        }
        if ($productId === null) {
            $status = $this->createCatalogRecord('products', $records['products'], $operation, self::MAX_LIST_ITEMS);
            if ($status !== 'confirmed') {
                return $status;
            }
            $productId = array_key_last($records['products']);
        }
        $this->insertListRecord('entries', $id, [
            'entry_id' => $id, 'product_id' => $productId, 'store_id' => $storeId,
            'list_scope' => $storeId === null ? 'general' : 'store',
            'quantity' => $operation['quantity'], 'unit_id' => $unitId, 'revision' => 1, 'removed' => false,
        ]);
        if (isset($operation['planning_session_id'])) {
            $key = hash('sha256', $owner);
            $saved = $this->readListRecord('learning_plans', $key) ?? [];
            $plan = NativeLearning::record($saved, $operation, $productId, $version);
            if ($plan !== $saved) {
                $this->writeLiveRecord('learning_plans', $key, $plan);
                $this->writeLiveRecord('learning_users', $key, ['revision' => $version]);
            }
        }
        return 'confirmed';
    }

    private function retireListEntry(array $entry): void {
        $this->writeLiveRecord('spent_entries', $entry['entry_id'], $entry);
        $this->deleteLiveRecord('entries', $entry['entry_id']);
    }

    private static function catalogIdByName(array $records, string $name): ?string {
        $id = array_search($name, array_column($records, 'name', 'id'), true);
        return $id === false ? null : (string)$id;
    }

    private function createCatalogRecord(string $kind, array &$records, array $operation, int $limit): string {
        $name = $operation['name'];
        if (self::catalogIdByName($records, $name) !== null) {
            return 'already_exists';
        }
        if (count($records) >= $limit) {
            return 'catalog_full';
        }
        $id = $kind === 'products' ? substr(hash('sha256', $name), 0, 32) : NativePlanning::key($kind, $name);
        while (isset($records[$id])) {
            $id = bin2hex(random_bytes(16));
        }
        $record = ['id' => $id, 'revision' => 1, 'name' => $name];
        if ($kind === 'products' && isset($operation['default_unit_id'])) {
            $record['default_unit_id'] = $operation['default_unit_id'];
        }
        if ($kind === 'units') {
            foreach ($records as $unit) {
                if ($unit['symbol'] === $operation['symbol']) {
                    return 'already_exists';
                }
            }
            $record['symbol'] = $operation['symbol'];
        }
        $this->insertListRecord($kind, $id, $record);
        $records[$id] = $record;
        return 'confirmed';
    }

    private function updateCatalogItem(array $records, array $operation): string {
        $isStore = $operation['type'] === 'store.rename';
        $kind = $isStore ? 'stores' : 'products';
        $id = $operation[$isStore ? 'store_id' : 'product_id'];
        $record = $records[$kind][$id] ?? null;
        if ($record === null || $record['revision'] !== $operation['expected_revision']) {
            return $isStore ? 'store_changed' : 'product_changed';
        }
        $other = self::catalogIdByName($records[$kind], $operation['name']);
        if ($other !== null && $other !== $id) {
            return 'already_exists';
        }
        if (!$isStore) {
            $unit = $operation['default_unit_id'];
            if ($unit !== null && !isset(NativePlanning::units($records['units'])[$unit])) {
                return 'unknown_unit';
            }
            $record['default_unit_id'] = $unit;
        }
        $record['name'] = $operation['name'];
        $record['revision']++;
        $this->updateListRecord($kind, $id, $record);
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
                $record = json_decode($saved['payload'], true, 32, JSON_THROW_ON_ERROR);
                if ($datasetId === self::LIVE_ID && $kind === 'entries') {
                    // Native 0.10.0 stored general-list entries without list_scope.
                    $record['list_scope'] ??= $record['store_id'] === null ? 'general' : 'store';
                }
                $records[$kind][$saved['record_id']] = $record;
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
