<?php
declare(strict_types=1);

namespace OCP {
    interface IDBConnection {
        public function getQueryBuilder();
        public function insertIgnoreConflict(string $table, array $values): int;
        public function beginTransaction();
        public function commit();
        public function rollBack();
    }
}

namespace OCP\DB\QueryBuilder {
    interface IQueryBuilder {
        public const PARAM_INT = 1;
        public const PARAM_STR_ARRAY = 2;
    }
}

namespace {
    use OCA\Korbiva\Service\NativeDatasetStore;
    use OCA\Korbiva\Service\NativePlanning;
    use OCA\Korbiva\Service\NativeStoreLogo;
    use OCA\Korbiva\Service\QuantityTest;
    use OCA\Korbiva\Service\QuantityTestStore;
    use OCA\Korbiva\Service\ShoppingActions;
    use OCA\Korbiva\Service\ShoppingDataset;
    use OCA\Korbiva\Service\ShoppingRehearsal;
    use OCA\Korbiva\Service\ShoppingRehearsalStore;
    use OCA\KorbivaTransfer\Service\RehearsalFailure;
    use OCA\KorbivaTransfer\Service\RehearsalStore;
    use OCA\KorbivaTransfer\Service\TransferBundle;

    foreach (['TransferBundle', 'RehearsalFailure', 'RehearsalStore'] as $name) {
        require __DIR__ . '/../korbiva_transfer/lib/Service/' . $name . '.php';
    }

    foreach (['ShoppingDataset', 'NativeDatasetStore', 'NativePlanning', 'NativeCheckout', 'NativeLearning', 'NativeStoreLogo', 'ShoppingActions', 'ShoppingChecks', 'ShoppingOverview', 'QuantityTest', 'RehearsalStateStore', 'QuantityTestStore', 'ShoppingRehearsal', 'ShoppingRehearsalStore'] as $name) {
        require __DIR__ . '/../korbiva/lib/Service/' . $name . '.php';
    }

    final class Database implements OCP\IDBConnection {
        public array $rows = [];
        private ?array $before = null;
        public bool $damageOnRead = false;
        public ?Closure $beforeQuantityUpdate = null;

        public function getQueryBuilder(): Query {
            return new Query($this);
        }
        public function insertIgnoreConflict(string $table, array $values): int {
            check(in_array($table, ['korbiva_dataset', 'korbiva_quantity_test', 'korbiva_shopping_test'], true));
            $key = ($table === 'korbiva_dataset' ? 'native-dataset' : $table) . '/' . $values['id'];
            if (isset($this->rows[$key])) {
                return 0;
            }
            $this->rows[$key] = $values;
            return 1;
        }
        public function beginTransaction(): void {
            $this->before = $this->rows;
        }
        public function commit(): void {
            $this->before = null;
        }
        public function rollBack(): void {
            $this->rows = $this->before;
            $this->before = null;
        }
    }

    final class Query {
        private string $table;
        private array $columns = [];
        private array $filters = [];
        private array $values = [];
        private array $updates = [];
        private bool $deleting = false;

        public function __construct(private Database $database) {
        }
        public function select(string ...$columns): self {
            $this->columns = $columns;
            return $this;
        }
        public function from(string $table): self {
            check(in_array($table, ['korbiva_transfer_rows', 'korbiva_dataset', 'korbiva_records', 'korbiva_quantity_test', 'korbiva_shopping_test'], true));
            $this->table = $table;
            return $this;
        }
        public function insert(string $table): self {
            return $this->from($table);
        }
        public function update(string $table): self {
            return $this->from($table);
        }
        public function set(string $column, mixed $value): self {
            $this->updates[$column] = $value;
            return $this;
        }
        public function values(array $values): self {
            $this->values = $values;
            return $this;
        }
        public function expr(): self {
            return $this;
        }
        public function createNamedParameter(mixed $value, ?int $type = null): mixed {
            return $value;
        }
        public function eq(string $column, mixed $value): array {
            return [$column, $value];
        }
        public function in(string $column, array $values): array {
            return [$column, $values];
        }
        public function where(array $filter): self {
            $this->filters = [$filter];
            return $this;
        }
        public function andWhere(array $filter): self {
            $this->filters[] = $filter;
            return $this;
        }
        public function delete(string $table): self {
            $this->table = $table;
            $this->deleting = true;
            return $this;
        }
        public function executeStatement(): int {
            if ($this->deleting) {
                check($this->table === 'korbiva_records');
                $key = 'native-record/' . implode('/', array_column($this->filters, 1));
                check(isset($this->database->rows[$key]));
                unset($this->database->rows[$key]);
                return 1;
            }
            if ($this->updates !== []) {
                $interleave = $this->database->beforeQuantityUpdate;
                $this->database->beforeQuantityUpdate = null;
                if ($interleave !== null) {
                    $interleave();
                }
                $key = ($this->table === 'korbiva_dataset' ? 'native-dataset' : $this->table) . '/' . $this->filters[0][1];
                if ($this->table === 'korbiva_records') {
                    $key = 'native-record/' . implode('/', array_column($this->filters, 1));
                }
                $row = $this->database->rows[$key];
                foreach ($this->filters as [$column, $value]) {
                    if ($row[$column] !== $value) {
                        return 0;
                    }
                }
                $this->database->rows[$key] = $this->updates + $row;
                return 1;
            }
            $key = match ($this->table) {
                'korbiva_transfer_rows' => $this->values['section'] . '/' . $this->values['row_no'],
                'korbiva_dataset' => 'native-dataset/' . $this->values['id'],
                'korbiva_records' => 'native-record/' . $this->values['dataset_id'] . '/'
                    . $this->values['kind'] . '/' . $this->values['record_id'],
            };
            check(!isset($this->database->rows[$key]));
            $this->database->rows[$key] = $this->values;
            return 1;
        }
        public function executeQuery(): Result {
            $matching = [];
            foreach ($this->database->rows as $key => $row) {
                $matchingTable = match ($this->table) {
                    'korbiva_transfer_rows' => isset($row['section']),
                    'korbiva_dataset' => isset($row['source_sha256']),
                    'korbiva_records' => isset($row['dataset_id']),
                    'korbiva_quantity_test', 'korbiva_shopping_test' => str_starts_with($key, $this->table . '/'),
                };
                if (!$matchingTable) {
                    continue;
                }
                foreach ($this->filters as [$column, $value]) {
                    if (is_array($value) ? !in_array($row[$column], $value, true) : $row[$column] !== $value) {
                        continue 2;
                    }
                }
                $matching[] = array_intersect_key($row, array_flip($this->columns));
            }
            if ($this->database->damageOnRead && $this->table === 'korbiva_records') {
                $matching[0]['payload'] = '{}';
            } elseif ($this->database->damageOnRead && $this->filters === []) {
                $matching[1]['payload'] .= ' ';
            }
            return new Result($matching);
        }
    }

    final class Result {
        public function __construct(private array $rows) {
        }
        public function fetchAssociative(): array|false {
            return array_shift($this->rows) ?? false;
        }
        public function closeCursor(): void {
        }
    }

    function check(bool $valid): void {
        if (!$valid) {
            throw new RuntimeException('Unexpected rehearsal state');
        }
    }
    function refusal(RehearsalStore $store, array $bundle, bool $write, string $reason): void {
        try {
            $store->rehearse($bundle, $write);
        } catch (RehearsalFailure $error) {
            check($error->getMessage() === $reason);
            return;
        }
        throw new RuntimeException('Expected ' . $reason);
    }

    $bundle = TransferBundle::read(stream_get_contents(STDIN));
    $database = new Database();
    $store = new RehearsalStore($database);
    $expectedRows = array_sum(array_map('count', $bundle['tables']));
    refusal($store, $bundle, false, 'rehearsal-not-found');
    check($database->rows === []);
    $database->damageOnRead = true;
    refusal($store, $bundle, true, 'rehearsal-readback-mismatch');
    check($database->rows === []);
    $database->damageOnRead = false;
    $import = $store->rehearse($bundle, true);
    check($import['rows_written'] === $expectedRows && $import['rows_verified'] === $expectedRows);
    $saved = $database->rows;
    check(count($saved) === $expectedRows + 1);
    $repeat = $store->rehearse($bundle, true);
    check($repeat['rows_written'] === 0 && $repeat['rows_verified'] === $expectedRows);
    $verify = $store->rehearse($bundle, false);
    check($verify === $repeat && $database->rows === $saved);
    check(json_decode($saved['metadata/0']['payload'], true)['state_version'] === $bundle['source_version']);

    $other = $bundle;
    $other['sha256'] = str_repeat('0', 64);
    refusal($store, $other, true, 'rehearsal-different-bundle');
    check($database->rows === $saved);

    unset($database->rows['metadata/0']);
    refusal($store, $bundle, false, 'rehearsal-readback-mismatch');
    $database->rows = $saved;
    $database->rows['unexpected/0'] = ['section' => 'unexpected', 'row_no' => 0, 'payload' => '{}'];
    refusal($store, $bundle, false, 'rehearsal-readback-mismatch');
    echo "Probeimport, vollständiger Vergleich, Wiederholung, Abweisungen und Rückrollen: OK\n";

    // Continue from the confirmed staging data using the native schema.
    $database->rows = $saved;
    $version = $bundle['source_version'];
    $store = new NativeDatasetStore($database);
    $records = ShoppingDataset::fromTransfer($bundle);
    $metadata = reset($records['metadata']);
    check(!isset($metadata['device_owners']) && !isset($metadata['client_protocol']) && !isset($records['presence']));
    check(count($records['purchased_entries']) === 5);
    $bad = $bundle;
    $bad['tables']['entries'][0]['product_id'] = str_repeat('f', 32);
    try {
        ShoppingDataset::fromTransfer($bad);
        throw new RuntimeException('Expected broken reference to fail');
    } catch (DomainException $error) {
        check($error->getMessage() === 'entry-reference-missing');
    }
    $database->damageOnRead = true;
    try {
        $store->import($records, $version, $bundle['sha256'], true);
        throw new RuntimeException('Expected native read-back to fail');
    } catch (DomainException $error) {
        check($error->getMessage() === 'native-records-mismatch');
    }
    check($database->rows === $saved);
    $database->damageOnRead = false;
    $import = $store->import($records, $version, $bundle['sha256'], true);
    check($import['written'] && $import['records'] === $records && $import['shopping_checks'] === [
        'restore' => 'passed', 'partial_purchase' => 'passed', 'changes_saved' => false,
    ]);
    $allRows = $database->rows;
    $repeat = $store->import($records, $version, $bundle['sha256'], false);
    check(!$repeat['written'] && $database->rows === $allRows);
    $overview = $store->overview();
    check($overview['version'] === $version && $overview['closed_count'] === 5 && $overview['open_count'] === 1);
    check($overview['open_items'] === [['name' => 'Milch', 'quantity' => '2.1', 'unit' => 'l', 'store' => null]]);
    check(count($overview['recent_trips']) === 5 && array_keys($overview['recent_trips'][0]) === ['store', 'finished_at']);
    check(array_keys($overview) === ['version', 'stores_count', 'open_count', 'closed_count', 'open_items', 'recent_trips']);
    try {
        $store->import($records, $version, str_repeat('0', 64), true);
        throw new RuntimeException('Expected other native import to fail');
    } catch (DomainException $error) {
        check($error->getMessage() === 'native-dataset-bound-to-other-source' && $database->rows === $allRows);
    }

    $trips = array_values($records['trips']);
    usort($trips, static fn (array $a, array $b) => $a['creation_ordinal'] <=> $b['creation_ordinal']);
    try {
        ShoppingActions::restore($records, $trips[0]['id'], $trips[0]['revision']);
        throw new RuntimeException('Expected older shopping trip to be locked');
    } catch (DomainException $error) {
        check($error->getMessage() === 'RESTORE_NEWER_STORE_TRIP');
    }
    $recent = $trips[count($trips) - 1];
    try {
        ShoppingActions::restore($records, $recent['id'], $recent['revision'] - 1);
        throw new RuntimeException('Expected stale restore to fail');
    } catch (DomainException $error) {
        check($error->getMessage() === 'VERSION_CONFLICT');
    }

    $active = ShoppingActions::restore($records, $recent['id'], $recent['revision']);
    $entry = reset($active['entries']);
    $general = str_repeat('d', 32);
    $specific = str_repeat('c', 32);
    $source = ['product_id' => $entry['product_id'], 'unit_id' => $entry['unit_id'], 'revision' => 1, 'removed' => false];
    $active['entries'][$general] = $source + [
        'entry_id' => $general, 'list_scope' => 'general', 'store_id' => null, 'quantity' => '999999999000',
    ];
    $active['entries'][$specific] = $source + [
        'entry_id' => $specific, 'list_scope' => 'store', 'store_id' => $recent['store_id'], 'quantity' => '1',
    ];
    $expectedSources = ShoppingActions::sourceRevisions($active, $recent['store_id'], $entry['product_id']);
    $original = $active;
    $now = new DateTimeImmutable('2026-12-08T00:00:00Z');
    try {
        ShoppingActions::buyPartial($active, $recent['id'], $recent['revision'] + 1, $entry['product_id'],
            $expectedSources, [$general => '0.000000001', $specific => '1.000000001'], $version + 1, $now);
        throw new RuntimeException('Expected out-of-range partial purchase to fail');
    } catch (DomainException $error) {
        check($error->getMessage() === 'INVALID_QUANTITY' && $active === $original);
    }
    $after = ShoppingActions::buyPartial($active, $recent['id'], $recent['revision'] + 1, $entry['product_id'],
        $expectedSources, [$general => '0.000000001', $specific => '1'], $version + 1, $now);
    check($after['entries'][$general]['quantity'] === '999999998999.999999999');
    check($after['entries'][$specific]['removed'] && $active === $original);
    echo "Nativer Import, Teilkauf, Wiederherstellung und schreibfreie Wiederholung: OK\n";

    $writeTest = new QuantityTestStore($database);
    check($writeTest->snapshot() === null);
    $source = $store->quantityTestSource($version);
    check($writeTest->prepare($source));
    $initial = $writeTest->snapshot();
    $operation = QuantityTest::validate([
        'quantity' => '3.50', 'expected_revision' => $initial['entry']['revision'],
        'entry_id' => $initial['entry']['id'], 'id' => str_repeat('a', 32),
    ]);
    $other = array_replace($operation, ['id' => str_repeat('b', 32), 'quantity' => '4']);
    $winner = null;
    $database->beforeQuantityUpdate = static function () use ($writeTest, $operation, &$winner): void {
        $winner = $writeTest->apply('writer-a', $operation);
    };
    $loser = $writeTest->apply('writer-b', $other);
    check($winner['status'] === 'confirmed' && $winner['entry']['quantity'] === '3.5');
    check($winner['entry']['revision'] === $initial['entry']['revision'] + 1);
    check($loser['status'] === 'revision_conflict' && $loser['entry'] === $winner['entry']);
    check($writeTest->snapshot()['entry'] === $winner['entry']);
    $savedWriteTest = $database->rows;
    check($writeTest->apply('writer-a', $operation) === $winner);
    check($writeTest->apply('writer-b', $other) === $loser);
    check($writeTest->apply('writer-b', $operation) === ['id' => $operation['id'], 'status' => 'operation_id_conflict']);
    check($writeTest->apply('writer-a', array_replace($operation, ['quantity' => '3.5']))['status'] === 'operation_id_conflict');
    check(!$writeTest->prepare($source) && $database->rows === $savedWriteTest);
    check($store->overview() === $overview);
    foreach (['0', '-1', '1e2', '1.0000001', '999999999.1', 42] as $invalid) {
        try {
            QuantityTest::validate(array_replace($operation, ['quantity' => $invalid]));
            throw new RuntimeException('Expected invalid quantity to fail');
        } catch (InvalidArgumentException $error) {
            check($error->getMessage() === 'invalid_quantity');
        }
    }
    check(QuantityTest::validate(array_replace($operation, ['quantity' => '999999999.000000']))['quantity'] === '999999999.000000');
    echo "Isolierter Schreibtest, parallele Revisionen und unveränderliche Bestätigungen: OK\n";

    $single = $writeTest->snapshot();
    check($writeTest->batchSnapshot() === null);
    check($writeTest->prepareBatch($source));
    $batch = $writeTest->batchSnapshot();
    check($batch['source_version'] === $version && count($batch['entries']) === 8);
    $batchOperations = [];
    foreach ($batch['entries'] as $index => $entry) {
        $batchOperations[] = [
            'id' => sprintf('%032x', $index + 100),
            'entry_id' => $entry['id'],
            'expected_revision' => $entry['revision'],
            'quantity' => '2',
        ];
    }
    $batchOperations = QuantityTest::validateBatch($batchOperations);
    foreach ([[], [$batchOperations[0], $batchOperations[0]], array_fill(0, 33, $batchOperations[0])] as $invalidBatch) {
        try {
            QuantityTest::validateBatch($invalidBatch);
            throw new RuntimeException('Expected invalid batch to fail');
        } catch (InvalidArgumentException $error) {
            check(in_array($error->getMessage(), ['invalid_batch', 'duplicate_operation_id'], true));
        }
    }

    $concurrent = array_replace($batchOperations[0], ['id' => str_repeat('c', 32), 'quantity' => '3']);
    $database->beforeQuantityUpdate = static function () use ($writeTest, $concurrent): void {
        check($writeTest->applyBatch('writer-b', [$concurrent])['results'][0]['status'] === 'confirmed');
    };
    $result = $writeTest->applyBatch('writer-a', $batchOperations);
    check(array_column($result['results'], 'status') === ['revision_conflict', ...array_fill(0, 7, 'confirmed')]);
    check(array_column($result['results'], 'id') === array_column($batchOperations, 'id'));
    $afterBatch = $writeTest->batchSnapshot();
    check($afterBatch['entries'] === array_column($result['results'], 'entry'));
    check(array_column($afterBatch['entries'], 'quantity') === ['3', ...array_fill(0, 7, '2')]);
    check(array_column($afterBatch['entries'], 'revision') === array_fill(0, 8, 2));
    $savedBatch = $database->rows;
    check($writeTest->applyBatch('writer-a', $batchOperations) === $result);
    check(array_column($writeTest->applyBatch('writer-b', $batchOperations)['results'], 'status')
        === array_fill(0, 8, 'operation_id_conflict'));
    check(!$writeTest->prepareBatch($source) && $database->rows === $savedBatch);
    check($writeTest->snapshot() === $single && $writeTest->apply('writer-a', $operation) === $winner);
    check($store->overview() === $overview);
    echo "Stapel, Einzelkonflikt, Wiederholung und getrennter Datenbestand: OK\n";

    $shopping = new ShoppingRehearsalStore($database);
    check($shopping->snapshot() === null && $shopping->prepare());
    $start = $shopping->snapshot();
    check(!$shopping->prepare() && $shopping->snapshot() === $start);
    $trip = $start['trip'];
    $restore = ShoppingRehearsal::validate([
        'id' => str_repeat('a', 32), 'trip_id' => $trip['id'], 'action' => 'restore',
        'expected_revision' => $trip['revision'],
    ]);
    $restored = null;
    $database->beforeQuantityUpdate = static function () use ($shopping, $restore, &$restored): void {
        $restored = $shopping->apply('writer-a', $restore);
    };
    $stale = array_replace($restore, ['id' => str_repeat('b', 32)]);
    check($shopping->apply('writer-b', $stale)['code'] === 'VERSION_CONFLICT');
    $active = $shopping->snapshot();
    check($restored['status'] === 'confirmed' && $restored['snapshot'] === $active);
    check($active['trip']['state'] === 'active' && $active['trip']['id'] === $trip['id'] && !$active['trip']['is_final']);
    check($active['cart'][0]['id'] === $start['cart'][0]['id'] && $active['cart'][0]['status'] === 'checked');
    check($active['open_entries'] === $start['open_entries']);

    [$general, $specific] = $active['open_entries'];
    $sources = [$general['entry_id'] => $general['revision'], $specific['entry_id'] => $specific['revision']];
    $amounts = [$general['entry_id'] => '1.2', $specific['entry_id'] => '1'];
    $partial = ShoppingRehearsal::validate([
        'id' => str_repeat('c', 32), 'trip_id' => $trip['id'], 'action' => 'partial_purchase',
        'expected_revision' => $active['trip']['revision'], 'product_id' => $general['product_id'],
        'expected_sources' => $sources, 'amounts' => $amounts,
    ]);
    $invalid = array_replace($partial, ['id' => str_repeat('d', 32), 'amounts' => [$general['entry_id'] => '3']]);
    check($shopping->apply('writer-b', $invalid)['code'] === 'INVALID_QUANTITY' && $shopping->snapshot() === $active);
    $partialResult = $shopping->apply('writer-b', $partial);
    $end = $shopping->snapshot();
    check($partialResult['status'] === 'confirmed' && $end === $partialResult['snapshot']);
    check(count($end['open_entries']) === 1 && $end['open_entries'][0]['list_scope'] === 'general'
        && $end['open_entries'][0]['entry_id'] === $general['entry_id'] && $end['open_entries'][0]['quantity'] === '0.9');
    check(count($end['cart']) === 3 && $end['cart'][0] === $active['cart'][0]);
    $bought = array_column(array_slice($end['cart'], 1), 'quantity', 'source_entry_id');
    check($bought == $amounts);
    check($shopping->snapshot('android') === null && $shopping->prepare('android') && !$shopping->prepare('android'));
    $androidStart = $shopping->snapshot('android');
    check($androidStart['trip']['state'] === 'closed' && $androidStart['trip']['id'] !== $end['trip']['id']);
    $androidRestore = array_replace($restore, ['trip_id' => $androidStart['trip']['id']]);
    check($shopping->apply('writer-a', $androidRestore, 'android')['status'] === 'confirmed');
    check($shopping->snapshot('android')['trip']['state'] === 'active' && $shopping->snapshot() === $end);
    $savedShopping = $database->rows;
    check($shopping->apply('writer-b', $partial) === $partialResult && $shopping->apply('writer-a', $restore) === $restored);
    check($shopping->apply('writer-a', $partial)['code'] === 'OPERATION_ID_CONFLICT');
    check(!$shopping->prepare() && $database->rows === $savedShopping);
    check($writeTest->snapshot() === $single && $writeTest->batchSnapshot() === $afterBatch && $store->overview() === $overview);
    echo "Einkaufsprobe mit Restore, Teilkauf, Konflikt und getrenntem Datenbestand: OK\n";

    $finish = ShoppingRehearsal::validate([
        'id' => str_repeat('e', 32), 'trip_id' => $trip['id'], 'action' => 'finish',
        'expected_revision' => $end['trip']['revision'],
        'expected_sources' => array_column($end['open_entries'], 'revision', 'entry_id'),
        'expected_purchases' => array_column($end['cart'], 'revision', 'id'),
    ]);
    $missingSource = array_replace($finish, ['id' => str_repeat('f', 32), 'expected_sources' => []]);
    $missingPurchase = array_replace($finish, [
        'id' => str_repeat('9', 32), 'expected_purchases' => array_slice($finish['expected_purchases'], 1, null, true),
    ]);
    check($shopping->apply('writer-b', $missingSource)['code'] === 'SOURCE_CHANGED');
    check($shopping->apply('writer-b', $missingPurchase)['code'] === 'PURCHASES_CHANGED' && $shopping->snapshot() === $end);
    $finished = null;
    $database->beforeQuantityUpdate = static function () use ($shopping, $finish, &$finished): void {
        $finished = $shopping->apply('writer-a', $finish);
    };
    $contender = array_replace($finish, ['id' => str_repeat('8', 32)]);
    check($shopping->apply('writer-b', $contender)['code'] === 'VERSION_CONFLICT');
    $archived = $shopping->snapshot();
    check($finished['status'] === 'confirmed' && $finished['snapshot'] === $archived);
    check($archived['trip']['id'] === $trip['id'] && $archived['trip']['state'] === 'closed'
        && $archived['trip']['is_final'] && $archived['trip']['revision'] === $end['trip']['revision'] + 1
        && $archived['trip']['first_completion_ordinal'] === $trip['first_completion_ordinal']
        && $archived['trip']['completion_revision'] === 2);
    check($archived['open_entries'] === $end['open_entries'] && count($archived['cart']) === count($end['cart']));
    foreach ($end['cart'] as $index => $purchase) {
        check($archived['cart'][$index] === array_replace($purchase, ['status' => 'archived', 'revision' => $purchase['revision'] + 1]));
    }
    check($shopping->apply('writer-a', $finish) === $finished && $shopping->snapshot() === $archived);
    $reopen = array_replace($restore, ['id' => str_repeat('7', 32), 'expected_revision' => $archived['trip']['revision']]);
    $reopened = $shopping->apply('writer-a', $reopen);
    check($reopened['status'] === 'confirmed' && $reopened['snapshot']['trip']['id'] === $trip['id']
        && $reopened['snapshot']['open_entries'] === $archived['open_entries']
        && array_column($reopened['snapshot']['cart'], 'status') === ['checked', 'checked', 'checked']);
    echo "Abschluss mit Quell- und Wagenrevisionen, Archiv und erneuter Wiederherstellung: OK\n";

    $current = $reopened['snapshot'];
    $leftover = $current['open_entries'][0];
    $purchase = current(array_filter($current['cart'], static fn (array $item): bool => $item['source_entry_id'] === $leftover['entry_id']));
    $return = ShoppingRehearsal::validate([
        'id' => str_repeat('6', 32), 'trip_id' => $trip['id'], 'action' => 'return_partial',
        'expected_revision' => $current['trip']['revision'], 'purchase_id' => $purchase['id'],
        'expected_purchase_revision' => $purchase['revision'],
        'expected_sources' => [$leftover['entry_id'] => $leftover['revision']], 'quantity' => '0.4',
    ]);
    $tooMuch = array_replace($return, ['id' => str_repeat('5', 32), 'quantity' => '1.2']);
    check($shopping->apply('writer-b', $tooMuch)['code'] === 'INVALID_QUANTITY' && $shopping->snapshot() === $current);
    $staleSource = array_replace($return, ['id' => str_repeat('2', 32), 'expected_sources' => [$leftover['entry_id'] => $leftover['revision'] - 1]]);
    check($shopping->apply('writer-b', $staleSource)['code'] === 'SOURCE_CHANGED' && $shopping->snapshot() === $current);
    $returned = $shopping->apply('writer-a', $return);
    $afterReturn = $returned['snapshot'];
    check($afterReturn['open_entries'] === [array_replace($leftover, ['quantity' => '1.3', 'revision' => $leftover['revision'] + 1])]);
    $purchases = array_column($afterReturn['cart'], null, 'id');
    foreach ($current['cart'] as $item) {
        $expected = $item['id'] === $purchase['id']
            ? array_replace($item, ['quantity' => '0.8', 'returned_quantity' => '0.4', 'revision' => $item['revision'] + 1]) : $item;
        check($purchases[$item['id']] === $expected);
    }
    check($shopping->apply('writer-b', array_replace($return, ['id' => str_repeat('4', 32)]))['code'] === 'VERSION_CONFLICT');
    check($shopping->apply('writer-a', $return) === $returned && $shopping->snapshot() === $afterReturn);
    $storePurchase = current(array_filter($afterReturn['cart'], static fn (array $item): bool => $item['list_scope'] === 'store'));
    $storeReturn = array_replace($return, [
        'id' => str_repeat('3', 32), 'purchase_id' => $storePurchase['id'], 'expected_purchase_revision' => $storePurchase['revision'],
        'expected_sources' => array_column($afterReturn['open_entries'], 'revision', 'entry_id'),
        'expected_revision' => $afterReturn['trip']['revision'], 'quantity' => '0.5',
    ]);
    $afterStoreReturn = $shopping->apply('writer-b', $storeReturn)['snapshot'];
    [$unchangedGeneral, $reopenedSource] = $afterStoreReturn['open_entries'];
    check($unchangedGeneral === $afterReturn['open_entries'][0] && $reopenedSource['list_scope'] === 'store'
        && $reopenedSource['store_id'] === $storePurchase['store_id'] && $reopenedSource['quantity'] === '0.5'
        && $reopenedSource['entry_id'] !== $storePurchase['source_entry_id']);
    echo "Teilmenge zurückgelegt, Listenherkunft, Wiederholung und Revisionskonflikt: OK\n";

    check($shopping->snapshot('start') === null && $shopping->prepare('start') && !$shopping->prepare('start'));
    $beforeStart = $shopping->snapshot('start');
    $beforeAndroid = $shopping->snapshot('android');
    check($beforeStart['trip'] === null && $beforeStart['trip_count'] === 0 && $beforeStart['cart'] === []);
    $opA = ShoppingRehearsal::validate([
        'id' => str_repeat('a', 32), 'trip_id' => str_repeat('1a', 16),
        'store_id' => $beforeStart['store']['id'], 'action' => 'start',
    ]);
    $opB = ShoppingRehearsal::validate(array_replace($opA, ['id' => str_repeat('b', 32), 'trip_id' => str_repeat('2b', 16)]));
    $started = null;
    $database->beforeQuantityUpdate = static function () use ($shopping, $opA, &$started): void {
        $started = $shopping->apply('writer-a', $opA, 'start');
    };
    $joined = $shopping->apply('writer-b', $opB, 'start');
    $activeStart = $shopping->snapshot('start');
    check($started['status'] === 'confirmed' && $joined['status'] === 'confirmed'
        && $started['snapshot'] === $joined['snapshot'] && $joined['snapshot'] === $activeStart);
    check($activeStart['trip']['id'] === $opA['trip_id'] && $activeStart['trip']['store_id'] === $opA['store_id']
        && $activeStart['trip_count'] === 1 && $activeStart['trip']['state'] === 'active' && $activeStart['trip']['revision'] === 1
        && count($activeStart['open_entries']) === 2 && $activeStart['open_entries'] === $beforeStart['open_entries']
        && $activeStart['cart'] === []);
    $savedStart = $database->rows;
    check($shopping->apply('writer-a', $opA, 'start') === $started && $shopping->apply('writer-b', $opB, 'start') === $joined);
    check($shopping->apply('writer-b', $opA, 'start')['code'] === 'OPERATION_ID_CONFLICT');
    check($shopping->apply('writer-a', array_replace($opA, ['trip_id' => $opB['trip_id']]), 'start')['code'] === 'OPERATION_ID_CONFLICT');
    check(!$shopping->prepare('start') && $database->rows === $savedStart);
    $wrongStore = array_replace($opB, ['id' => str_repeat('c', 32), 'store_id' => str_repeat('3c', 16)]);
    check($shopping->apply('writer-b', $wrongStore, 'start')['code'] === 'ENTITY_NOT_FOUND');
    check($shopping->snapshot() === $afterStoreReturn && $shopping->snapshot('android') === $beforeAndroid);
    check($shopping->prepare('android-start') && !$shopping->prepare('android-start'));
    $mobileStart = $shopping->snapshot('android-start');
    check($mobileStart['trip'] === null && $mobileStart['trip_count'] === 0
        && $mobileStart['store']['id'] !== $beforeStart['store']['id'] && $shopping->snapshot('start') === $activeStart);

    $empty = ShoppingRehearsal::seed(true);
    $empty['records']['entries'] = [];
    $emptyStart = ShoppingRehearsal::apply($empty, 'writer-a', array_replace($opA, ['store_id' => $empty['start_store_id']]));
    check($emptyStart['result']['code'] === 'EMPTY_TRIP' && $emptyStart['state']['records']['trips'] === []);
    echo "Paralleler Einkaufsstart, gemeinsame Sitzung und getrennte Testbestände: OK\n";

    $sources = $activeStart['open_entries'];
    $checkA = ShoppingRehearsal::validate([
        'id' => str_repeat('d', 32), 'trip_id' => $activeStart['trip']['id'], 'action' => 'check_group',
        'expected_revision' => $activeStart['trip']['revision'], 'product_id' => $sources[0]['product_id'],
        'expected_sources' => array_column($sources, 'revision', 'entry_id'),
    ]);
    $incomplete = array_replace($checkA, ['id' => str_repeat('e', 32), 'expected_sources' => [$sources[0]['entry_id'] => 1]]);
    check($shopping->apply('writer-b', $incomplete, 'start')['code'] === 'GROUP_CHANGED' && $shopping->snapshot('start') === $activeStart);
    $checkB = array_replace($checkA, ['id' => str_repeat('f', 32)]);
    $firstCheck = null;
    $database->beforeQuantityUpdate = static function () use ($shopping, $checkA, &$firstCheck): void {
        $firstCheck = $shopping->apply('writer-a', $checkA, 'start');
    };
    $secondCheck = $shopping->apply('writer-b', $checkB, 'start');
    $checked = $shopping->snapshot('start');
    check($firstCheck['status'] === 'confirmed' && $firstCheck['snapshot'] === $checked
        && $secondCheck['code'] === 'VERSION_CONFLICT');
    check($checked['trip']['id'] === $activeStart['trip']['id'] && $checked['trip']['revision'] === 2
        && $checked['open_entries'] === [] && count($checked['cart']) === 2);
    $checkedSources = array_column($checked['cart'], null, 'source_entry_id');
    check(count($checkedSources) === 2 && count(array_unique(array_column($checked['cart'], 'check_order'))) === 1);
    foreach ($sources as $source) {
        $purchase = $checkedSources[$source['entry_id']];
        check($purchase['status'] === 'checked' && $purchase['quantity'] === $source['quantity']
            && $purchase['list_scope'] === $source['list_scope'] && $purchase['store_id'] === $source['store_id']
            && $purchase['unit_snapshot']['id'] === $source['unit_id']);
    }
    $savedCheck = $database->rows;
    check($shopping->apply('writer-a', $checkA, 'start') === $firstCheck
        && $shopping->apply('writer-b', $checkB, 'start') === $secondCheck && $database->rows === $savedCheck);
    check($shopping->snapshot('android-start') === $mobileStart);
    echo "Paralleles Abhaken mit genau zwei ursprungsgetreuen Wagenpositionen: OK\n";

    $live = new NativeDatasetStore($database);
    check(!$live->listPrepared() && $live->generalList() === null);
    $live->prepareList();
    $emptyList = $live->generalList();
    check($live->listPrepared() && $emptyList['version'] === 0 && $emptyList['items'] === []);
    $dataset = $emptyList['dataset'];
    $firstId = str_repeat('1', 32);
    $receipt = $live->addToGeneralList('writer-a', $dataset, $firstId, 'Äpfel');
    check($receipt === ['status' => 'confirmed', 'id' => $firstId, 'version' => 1]);
    $live->prepareList();
    check($live->addToGeneralList('writer-a', $dataset, $firstId, 'Äpfel') === $receipt);
    check($live->addToGeneralList('writer-a', $dataset, $firstId, 'Birnen')['status'] === 'operation_conflict');
    check($live->addToGeneralList('writer-b', $dataset, $firstId, 'Äpfel')['status'] === 'operation_conflict');
    check($live->addToGeneralList('writer-a', str_repeat('0', 64), $firstId, 'Äpfel')['status'] === 'dataset_changed');
    check($live->generalList() === ['dataset' => $dataset, 'version' => 1, 'items' => [['id' => $firstId, 'name' => 'Äpfel']]]);
    $secondId = str_repeat('2', 32);
    check($live->addToGeneralList('writer-b', $dataset, $secondId, 'Brot')['version'] === 2);
    check($live->generalList()['version'] === 2 && count($live->generalList()['items']) === 2);
    check($live->overview() === $overview);
    echo "Leere native Liste, zwei Konten, idempotente Aufträge und getrennte Importprobe: OK\n";
    $apply = static fn (string $owner, string $key, array $op): array =>
        $live->applyPlanning($owner, $dataset, str_repeat($key, 32), NativePlanning::validate($op));
    $createStore = ['type' => 'store.create', 'name' => 'Testmarkt'];
    $storeId = NativePlanning::key('stores', 'Testmarkt');
    check($apply('writer-a', '3', $createStore)['version'] === 3);
    check($apply('writer-a', '3', $createStore)['version'] === 3);
    check($apply('writer-a', '4', ['type' => 'product.create', 'name' => 'Mehl'])['version'] === 4);
    check($apply('writer-b', '5', ['type' => 'unit.create', 'name' => 'Packung', 'symbol' => 'Pck'])['version'] === 5);
    $kg = NativePlanning::key('unit', 'kg');
    $item = ['type' => 'entry.add', 'name' => 'Mehl', 'store_id' => $storeId, 'quantity' => '0.5', 'unit_id' => $kg];
    check($apply('writer-b', '6', $item)['version'] === 6);
    $planning = $live->generalList(true);
    $byId = array_column($planning['items'], null, 'id');
    $marketEntry = str_repeat('6', 32);
    check($byId[$marketEntry]['quantity'] === '0.5' && $byId[$marketEntry]['store_id'] === $storeId
        && $byId[$marketEntry]['unit_id'] === $kg && $byId[$marketEntry]['revision'] === 1);
    check($byId[$firstId]['quantity'] === null && count($live->generalList()['items']) === 2);
    check(count($planning['products']) === 3 && count($planning['stores']) === 1 && count($planning['units']) === 6);
    $edit = ['type' => 'entry.quantity.set', 'entry_id' => $marketEntry, 'expected_revision' => 1, 'quantity' => '0.75', 'unit_id' => $kg];
    check($apply('writer-a', '7', $edit)['version'] === 7);
    check($apply('writer-b', '8', $edit)['status'] === 'entry_changed');
    check($apply('writer-b', '9', array_replace($item, ['store_id' => str_repeat('f', 32)]))['status'] === 'unknown_store');
    $byId = array_column($live->generalList(true)['items'], null, 'id');
    check($byId[$marketEntry]['quantity'] === '0.75' && $byId[$marketEntry]['revision'] === 2);
    echo "Native Stammdaten, Marktzuordnung, Dezimalmenge und Revisionsschutz: OK\n";

    $chunk = static fn (string $type, string $data): string =>
        pack('N', strlen($data)) . $type . $data . hash('crc32b', $type . $data, true);
    $makeLogo = static fn (string $pixel): string =>
        "\x89PNG\r\n\x1a\n" . $chunk('IHDR', pack('NNCCCCC', 1, 1, 8, 6, 0, 0, 0))
        . $chunk('IDAT', gzcompress("\0" . $pixel)) . $chunk('IEND', '');
    $png = $makeLogo("\xff\0\0\xff");
    $logo = ['type' => 'store.logo.set', 'store_id' => $storeId, 'expected_revision' => 1,
        'website' => 'https://example.invalid/', 'png_base64' => base64_encode($png)];
    $firstLogo = hash('sha256', $png);
    check($apply('writer-a', 'a', $logo)['version'] === 8);
    check($apply('writer-a', 'a', $logo)['version'] === 8);
    check($apply('writer-b', 'b', $logo)['status'] === 'store_changed');
    check($live->storeLogo($storeId, $firstLogo)['png_base64'] === base64_encode($png));
    check($live->generalList(true)['stores'][0]['logo'] === ['sha256' => $firstLogo, 'bytes' => strlen($png)]);
    $replacement = $makeLogo("\0\xff\0\xff");
    check($apply('writer-b', 'c', array_replace($logo, ['expected_revision' => 2, 'png_base64' => base64_encode($replacement)]))['version'] === 9);
    check($live->storeLogo($storeId, $firstLogo) === null);
    check($live->storeLogo($storeId, hash('sha256', $replacement))['png_base64'] === base64_encode($replacement));
    check($apply('writer-a', 'd', array_replace($logo, ['expected_revision' => 3, 'png_base64' => null]))['version'] === 10);
    check($live->generalList(true)['stores'][0]['logo'] === null);
    foreach (['<svg/>', substr_replace($png, 'X', 26, 1), $png . 'extra'] as $badLogo) {
        try {
            NativePlanning::validate(array_replace($logo, ['png_base64' => base64_encode($badLogo)]));
            throw new RuntimeException('Invalid logo accepted');
        } catch (InvalidArgumentException $expected) {
        }
    }
    echo "Native Logos: Speicherung, Revisionsschutz, Bildwechsel und ungültige Formate geprüft.\n";

    $plan = str_repeat('b', 32);
    $planA = ['type' => 'entry.add', 'name' => 'Milch', 'store_id' => $storeId,
        'quantity' => '2', 'unit_id' => NativePlanning::key('unit', 'l'), 'planning_session_id' => $plan];
    $planB = array_replace($planA, ['store_id' => null, 'quantity' => '3', 'unit_id' => null]);
    $run = static fn (string $owner, array $op, ?string $id = null): array =>
        $live->applyPlanning($owner, $dataset, $id ?? bin2hex(random_bytes(16)), NativePlanning::validate($op));
    check($run('writer-a', $planA)['status'] === 'confirmed');
    $legacy = $run('writer-b', $planB);
    check($legacy['status'] === 'confirmed');
    // Native 0.10.0 stored general entries without list_scope. Editing quantity kept that shape.
    $legacyKey = 'native-record/2/entries/' . $legacy['id'];
    $legacyEntry = json_decode($database->rows[$legacyKey]['payload'], true, 32, JSON_THROW_ON_ERROR);
    unset($legacyEntry['list_scope']);
    $database->rows[$legacyKey]['payload'] = json_encode($legacyEntry, JSON_THROW_ON_ERROR);
    check($run('writer-a', array_replace($planA, ['name' => 'Butter']))['status'] === 'confirmed');
    $plans = $live->learning('writer-a')['plans'];
    check(count($plans) === 1 && count($plans[0]['products']) === 2);
    check(count($live->learning('writer-b')['plans'][0]['products']) === 1);
    $start = ['type' => 'trip.start', 'store_id' => $storeId];
    $run('writer-a', $start);
    $active = $live->generalList(true)['active_trips'][0];
    $run('writer-b', $start);
    check($live->generalList(true)['active_trips'] === [$active]);
    $tripId = $active['id'];
    $items = $live->generalList(true)['items'];
    $milk = array_values(array_filter($items, static fn (array $row): bool => $row['name'] === 'Milch'));
    $butter = array_values(array_filter($items, static fn (array $row): bool => $row['name'] === 'Butter'));
    $group = static fn (array $entries): array => ['product_id' => $entries[0]['product_id'],
        'expected_sources' => array_column($entries, 'revision', 'id')];
    $check = ['type' => 'trip.check', 'trip_id' => $tripId, 'expected_revision' => $active['revision'],
        'groups' => [$group($milk), $group($butter)]];
    $invalid = $check;
    $invalid['groups'][1]['expected_sources'] = [$butter[0]['id'] => 99];
    check($run('writer-a', $invalid)['code'] === 'GROUP_CHANGED');
    check($live->generalList(true)['items'] === $items && $live->checkout($tripId)['purchases'] === []);
    $checkId = bin2hex(random_bytes(16));
    $checked = $run('writer-a', $check, $checkId);
    check($checked['status'] === 'confirmed' && $run('writer-a', $check, $checkId) === $checked);
    check($run('writer-b', $check, $checkId)['status'] === 'operation_conflict');
    check($run('writer-b', $check)['code'] === 'VERSION_CONFLICT');
    $cart = $live->checkout($tripId);
    check(count($cart['purchases']) === 3 && count($live->generalList(true)['items']) === count($items) - 3);
    $milkBuys = array_filter($cart['purchases'], static fn (array $p): bool => $p['product_id'] === $milk[0]['product_id']);
    $legacyBuy = array_values(array_filter($milkBuys, static fn (array $p): bool => $p['unit_snapshot'] === null));
    check(count($legacyBuy) === 1 && $legacyBuy[0]['quantity'] === '3');
    $savedBasket = json_decode($database->rows['native-record/2/trip_baskets/' . $tripId]['payload'], true);
    $savedLegacyBuy = array_column($savedBasket['purchases'], null, 'source_entry_id')[$legacy['id']];
    check($savedLegacyBuy['list_scope'] === 'general' && $savedLegacyBuy['store_id'] === null);
    $undo = ['type' => 'trip.undo', 'trip_id' => $tripId, 'expected_revision' => $cart['trip']['revision'],
        'product_id' => $milk[0]['product_id'], 'expected_sources' => [],
        'expected_purchases' => array_column($milkBuys, 'revision', 'id')];
    check($run('writer-b', $undo)['status'] === 'confirmed');
    $remaining = $live->generalList(true)['items'];
    check(count($remaining) === count($items) - 1);
    foreach ($milk as $entry) {
        $restored = array_column($remaining, null, 'id')[$entry['id']];
        check($restored['store_id'] === $entry['store_id'] && $restored['quantity'] === $entry['quantity']);
    }
    $cart = $live->checkout($tripId);
    $finish = ['type' => 'trip.finish', 'trip_id' => $tripId, 'expected_revision' => $cart['trip']['revision'],
        'expected_sources' => array_column($remaining, 'revision', 'id'), 'expected_purchases' => array_column($cart['purchases'], 'revision', 'id')];
    check($run('writer-a', $finish)['status'] === 'confirmed');
    $archive = $live->archive(0);
    check($archive['trips'][0]['id'] === $tripId && $archive['trips'][0]['product_count'] === 1);
    check($live->generalList(true)['active_trips'] === [] && $live->generalList(true)['items'] === $remaining);
    check($live->learning('writer-b')['trips'][0]['products'] === [$butter[0]['product_id']]);
    check($run('writer-b', ['type' => 'trip.restore', 'trip_id' => $tripId,
        'expected_revision' => $archive['trips'][0]['revision']])['status'] === 'confirmed');
    check($live->archive(0)['trips'] === [] && $live->learning('writer-a')['trips'] === []);
    check((array)$live->generalList(true)['learning_invalidations'] === [$storeId => $live->generalList(true)['version']]);
    check($live->checkout($tripId)['trip']['id'] === $tripId && count($live->checkout($tripId)['purchases']) === 1);
    $again = $live->checkout($tripId);
    check($run('writer-b', array_replace($finish, ['expected_revision' => $again['trip']['revision'],
        'expected_purchases' => array_column($again['purchases'], 'revision', 'id')]))['status'] === 'confirmed');
    check(count($live->archive(0, $storeId)['trips']) === 1 && count($live->learning('writer-b')['trips']) === 1);
    check($live->archive(0, str_repeat('f', 32))['trips'] === []);
    check($live->overview() === $overview);
    echo "Nativer Einkauf, Stapelkonflikt, Wagen-Undo, Archiv und geschützte Lerndaten: OK\n";

    $general = ['type' => 'trip.start', 'store_id' => null];
    check($run('writer-a', $general)['status'] === 'confirmed');
    $generalTrip = $live->generalList(true, 'writer-a', true)['active_trips'][0];
    check($generalTrip['store_id'] === null && $generalTrip['store_name_fallback'] === 'Allgemeiner Einkauf');
    check($live->generalList(true, 'writer-b', true)['general_checkout'] === true);
    check($live->generalList(true)['active_trips'] === []);
    check($run('writer-b', $general)['status'] === 'confirmed');
    check($live->generalList(true, 'writer-b', true)['active_trips'] === [$generalTrip]);
    check($run('writer-b', $start)['status'] === 'confirmed');
    $marketTrip = $live->generalList(true)['active_trips'][0];
    check($marketTrip['store_id'] === $storeId);

    $items = $live->generalList(true)['items'];
    $milk = array_filter($items, static fn (array $row): bool => $row['name'] === 'Milch');
    $generalMilk = array_values(array_filter($milk, static fn (array $row): bool => $row['store_id'] === null));
    check(count($milk) === 2 && count($generalMilk) === 1);
    $checkGeneral = ['type' => 'trip.check', 'trip_id' => $generalTrip['id'], 'expected_revision' => 1,
        'groups' => [$group($generalMilk)]];
    check($run('writer-b', array_replace($checkGeneral, ['groups' => [$group(array_values($milk))]]))['code'] === 'GROUP_CHANGED');
    check($run('writer-b', $checkGeneral)['status'] === 'confirmed');
    check($run('writer-a', ['type' => 'trip.check', 'trip_id' => $marketTrip['id'], 'expected_revision' => 1,
        'groups' => [$group(array_values($milk))]])['code'] === 'GROUP_CHANGED');
    $basket = $live->checkout($generalTrip['id']);
    check(count($basket['purchases']) === 1 && count($live->generalList(true)['items']) === count($items) - 1);
    $remaining = array_filter($live->generalList(true)['items'], static fn (array $row): bool => $row['store_id'] === null);
    $finishGeneral = ['type' => 'trip.finish', 'trip_id' => $generalTrip['id'], 'expected_revision' => $basket['trip']['revision'],
        'expected_sources' => array_column($remaining, 'revision', 'id'), 'expected_purchases' => array_column($basket['purchases'], 'revision', 'id')];
    check($run('writer-a', $finishGeneral)['status'] === 'confirmed');
    $archived = $live->archive(0, 'general', true)['trips'];
    check(count($archived) === 1 && $archived[0]['id'] === $generalTrip['id']);
    check(count($live->archive(0, null, true)['trips']) === 2 && count($live->archive(0)['trips']) === 1);
    check(array_column($live->learning('writer-a')['trips'], 'store') === [$storeId]);
    check($run('writer-a', ['type' => 'trip.restore', 'trip_id' => $generalTrip['id'],
        'expected_revision' => $archived[0]['revision']])['status'] === 'confirmed');
    check($live->archive(0, 'general', true)['trips'] === []);
    $resumed = $live->checkout($generalTrip['id']);
    check($resumed['trip']['state'] === 'active' && count($resumed['purchases']) === 1);
    check(count($live->generalList(true, 'writer-b', true)['active_trips']) === 2);
    echo "Allgemeiner Einkauf, getrennte Marktartikel, Archive und Schutz vor Doppelkauf: OK\n";

    check($live->generalList(true)['partial_purchase'] === true);
    $juice = ['type' => 'entry.add', 'name' => 'Saft', 'store_id' => null,
        'quantity' => '2', 'unit_id' => NativePlanning::key('unit', 'l')];
    $generalJuice = $run('writer-a', $juice)['id'];
    $marketJuice = $run('writer-b', array_replace($juice, ['store_id' => $storeId,
        'quantity' => '1000', 'unit_id' => NativePlanning::key('unit', 'ml')]))['id'];
    $entries = array_column($live->generalList(true)['items'], null, 'id');
    $partial = ['type' => 'trip.buy_partial', 'trip_id' => $marketTrip['id'], 'expected_revision' => 1,
        'product_id' => $entries[$generalJuice]['product_id'], 'expected_sources' => [$generalJuice => 1, $marketJuice => 1],
        'source_amounts' => [$generalJuice => '1', $marketJuice => '1000']];
    $tooMuch = array_replace($partial, ['source_amounts' => [$generalJuice => '3', $marketJuice => '1000']]);
    check($run('writer-a', $tooMuch)['code'] === 'INVALID_QUANTITY');
    check(array_column($live->generalList(true)['items'], null, 'id') === $entries);
    $partialId = bin2hex(random_bytes(16));
    $receipt = $run('writer-a', $partial, $partialId);
    check($receipt['status'] === 'confirmed' && $run('writer-a', $partial, $partialId) === $receipt);
    check($run('writer-b', $partial)['code'] === 'VERSION_CONFLICT');
    $entries = array_column($live->generalList(true)['items'], null, 'id');
    check($entries[$generalJuice]['quantity'] === '1' && !isset($entries[$marketJuice]));
    $basket = $live->checkout($marketTrip['id']);
    $parts = array_column($basket['purchases'], 'quantity', 'id');
    sort($parts);
    check($parts === ['1', '1000']);
    $undoPartial = ['type' => 'trip.undo', 'trip_id' => $marketTrip['id'], 'expected_revision' => $basket['trip']['revision'],
        'product_id' => $partial['product_id'], 'expected_sources' => [$generalJuice => $entries[$generalJuice]['revision']],
        'expected_purchases' => array_column($basket['purchases'], 'revision', 'id')];
    check($run('writer-b', $undoPartial)['status'] === 'confirmed');
    $entries = array_column($live->generalList(true)['items'], null, 'id');
    check($entries[$generalJuice]['quantity'] === '2' && $entries[$marketJuice]['quantity'] === '1000');
    check($entries[$generalJuice]['store_id'] === null && $entries[$marketJuice]['store_id'] === $storeId);
    $generalPartial = array_replace($partial, ['trip_id' => $generalTrip['id'], 'expected_revision' => $resumed['trip']['revision'],
        'expected_sources' => [$generalJuice => $entries[$generalJuice]['revision']], 'source_amounts' => [$generalJuice => '0.5']]);
    check($run('writer-b', $generalPartial)['status'] === 'confirmed');
    $entries = array_column($live->generalList(true)['items'], null, 'id');
    check($entries[$generalJuice]['quantity'] === '1.5' && $entries[$marketJuice]['quantity'] === '1000');
    $generalBasket = $live->checkout($generalTrip['id']);
    $remainingGeneral = array_filter($entries, static fn (array $row): bool => $row['store_id'] === null);
    check($run('writer-a', array_replace($finishGeneral, ['expected_revision' => $generalBasket['trip']['revision'],
        'expected_sources' => array_column($remainingGeneral, 'revision', 'id'),
        'expected_purchases' => array_column($generalBasket['purchases'], 'revision', 'id')]))['status'] === 'confirmed');
    $juicePurchase = array_column($live->checkout($generalTrip['id'])['purchases'], null, 'product_id')[$partial['product_id']];
    check($juicePurchase['quantity'] === '0.5' && $juicePurchase['unit_snapshot']['symbol'] === 'l');
    check(array_column($live->generalList(true)['items'], null, 'id')[$generalJuice]['quantity'] === '1.5');
    echo "Nativer Teilkauf, Originaleinheiten, Wiederholung, Konflikte und Rücknahme: OK\n";

    check($live->generalList(true)['cancel_checkout'] === true);
    check($run('writer-b', $general)['status'] === 'confirmed');
    $emptyTrip = array_values(array_filter($live->generalList(true, 'writer-b', true)['active_trips'],
        static fn (array $row): bool => $row['store_id'] === null))[0];
    $emptyCancel = ['type' => 'trip.cancel', 'trip_id' => $emptyTrip['id'], 'expected_revision' => $emptyTrip['revision'],
        'expected_sources' => array_column($remainingGeneral, 'revision', 'id'), 'expected_purchases' => []];
    $archiveBefore = $live->archive(0, null, true)['trips'];
    check($run('writer-a', $emptyCancel)['status'] === 'confirmed');
    check($live->checkout($emptyTrip['id'])['trip']['state'] === 'cancelled');
    check($live->generalList(true, 'writer-b', true)['active_trips'] === $live->generalList(true)['active_trips']);
    check($live->archive(0, null, true)['trips'] === $archiveBefore);

    $extra = $run('writer-a', array_replace($juice, ['name' => 'Apfelschorle', 'quantity' => '3']))['id'];
    $before = array_column($live->generalList(true)['items'], null, 'id');
    $tripId = $marketTrip['id'];
    $learnedBefore = $live->learning('writer-b')['trips'];
    $market = $live->checkout($tripId);
    check($run('writer-a', array_replace($partial, ['expected_revision' => $market['trip']['revision'],
        'expected_sources' => [$generalJuice => $before[$generalJuice]['revision'], $marketJuice => $before[$marketJuice]['revision']],
        'source_amounts' => [$generalJuice => '0.5', $marketJuice => '1000']]))['status'] === 'confirmed');
    $basket = $live->checkout($tripId);
    check($run('writer-a', ['type' => 'trip.check', 'trip_id' => $tripId, 'expected_revision' => $basket['trip']['revision'],
        'groups' => [$group([$before[$extra]])]])['status'] === 'confirmed');

    $basket = $live->checkout($tripId);
    $open = $live->generalList(true)['items'];
    check(count($basket['purchases']) === 3);
    $cancel = ['type' => 'trip.cancel', 'trip_id' => $tripId, 'expected_revision' => $basket['trip']['revision'],
        'expected_sources' => array_column($open, 'revision', 'id'),
        'expected_purchases' => array_column($basket['purchases'], 'revision', 'id')];
    check($run('writer-b', array_replace($cancel, ['expected_purchases' => []]))['code'] === 'PURCHASES_CHANGED');
    check($run('writer-b', array_replace($cancel, ['expected_sources' => []]))['code'] === 'SOURCE_CHANGED');
    check($live->generalList(true)['items'] === $open && $live->checkout($tripId)['purchases'] === $basket['purchases']);
    $remainder = array_column($open, null, 'id')[$generalJuice];
    $editRemainder = ['type' => 'entry.quantity.set', 'entry_id' => $generalJuice,
        'expected_revision' => $remainder['revision'], 'unit_id' => $remainder['unit_id'], 'quantity' => '999999999'];
    check($run('writer-a', $editRemainder)['status'] === 'confirmed');
    $open = $live->generalList(true)['items'];
    $cancel['expected_sources'] = array_column($open, 'revision', 'id');
    check($run('writer-b', $cancel)['code'] === 'INVALID_QUANTITY');
    check($live->generalList(true)['items'] === $open && $live->checkout($tripId)['purchases'] === $basket['purchases']);
    check($run('writer-a', array_replace($editRemainder, ['expected_revision' => $cancel['expected_sources'][$generalJuice],
        'quantity' => $remainder['quantity']]))['status'] === 'confirmed');
    $cancel['expected_sources'] = array_column($live->generalList(true)['items'], 'revision', 'id');
    $cancelId = bin2hex(random_bytes(16));
    $cancelled = $run('writer-b', $cancel, $cancelId);
    check($cancelled['status'] === 'confirmed' && $run('writer-b', $cancel, $cancelId) === $cancelled);
    $final = $live->checkout($tripId);
    check($final['trip']['state'] === 'cancelled' && $final['trip']['finished_by'] === 'writer-b' && $final['purchases'] === []);
    check($live->generalList(true, 'writer-a', true)['active_trips'] === []);
    $after = array_column($live->generalList(true)['items'], null, 'id');
    foreach ([$generalJuice, $marketJuice, $extra] as $entryId) {
        check($before[$entryId] === array_replace($after[$entryId], ['revision' => $before[$entryId]['revision']]));
    }
    check(count($after) === count($before));
    check($live->archive(0, null, true)['trips'] === $archiveBefore && $live->learning('writer-b')['trips'] === $learnedBefore);
    check($run('writer-a', $start)['status'] === 'confirmed' && $live->generalList(true)['active_trips'][0]['id'] !== $tripId);
    echo "Einkaufsabbruch mit leerem und befülltem Wagen, Rückgabe, Konflikt und Wiederholung: OK\n";

    $snapshot = $live->generalList(true);
    check($snapshot['entry_removal'] === true);
    $nextTrip = $snapshot['active_trips'][0];
    check($run('writer-a', array_replace($partial, ['trip_id' => $nextTrip['id'], 'expected_revision' => $nextTrip['revision'],
        'expected_sources' => [$generalJuice => $after[$generalJuice]['revision'], $marketJuice => $after[$marketJuice]['revision']],
        'source_amounts' => [$generalJuice => '0.5']]))['status'] === 'confirmed');
    $current = $live->generalList(true);
    $open = array_column($current['items'], null, 'id');
    $basket = $live->checkout($nextTrip['id']);
    $remove = ['type' => 'entry.remove', 'entry_id' => $generalJuice, 'expected_revision' => $open[$generalJuice]['revision']];
    check($run('writer-b', array_replace($remove, ['expected_revision' => $after[$generalJuice]['revision']]))['status'] === 'entry_changed');
    check($live->generalList(true) == $current);
    $removeId = bin2hex(random_bytes(16));
    $removed = $run('writer-b', $remove, $removeId);
    check($removed['status'] === 'confirmed' && $removed['version'] === $current['version'] + 1);
    check($run('writer-b', $remove, $removeId) === $removed);
    check($run('writer-a', $remove)['status'] === 'entry_changed');
    $current = $live->generalList(true);
    $remaining = array_column($current['items'], null, 'id');
    unset($open[$generalJuice]);
    check($remaining === $open && $current['version'] === $removed['version']);
    check($current['products'] === $snapshot['products'] && $live->checkout($nextTrip['id'])['purchases'] === $basket['purchases']);
    check($live->archive(0, null, true)['trips'] === $archiveBefore);

    check($run('writer-a', ['type' => 'trip.cancel', 'trip_id' => $nextTrip['id'],
        'expected_revision' => $basket['trip']['revision'], 'expected_sources' => array_column($remaining, 'revision', 'id'),
        'expected_purchases' => array_column($basket['purchases'], 'revision', 'id')])['status'] === 'confirmed');
    $returned = array_column($live->generalList(true)['items'], null, 'id');
    check($returned[$generalJuice]['quantity'] === '0.5' && $returned[$generalJuice]['store_id'] === null);
    check($returned[$marketJuice] === $remaining[$marketJuice]);
    echo "Artikelentfernung mit Revisionsschutz, Wiederholung und Teilkaufrückgabe: OK\n";

    check($run('writer-a', $start)['status'] === 'confirmed');
    $snapshot = $live->generalList(true);
    check($snapshot['catalog_editing'] === true);
    $store = array_column($snapshot['stores'], null, 'id')[$storeId];
    $productId = $partial['product_id'];
    $product = array_column($snapshot['products'], null, 'id')[$productId];
    $renameStore = ['type' => 'store.rename', 'store_id' => $storeId, 'name' => 'Testmarkt Neu', 'expected_revision' => $store['revision']];
    check($run('writer-a', $renameStore)['status'] === 'confirmed');
    check($run('writer-b', $renameStore)['status'] === 'store_changed');
    $unit = NativePlanning::key('unit', 'ml');
    $updateProduct = ['type' => 'product.update', 'product_id' => $productId, 'name' => 'Apfelsaft',
        'default_unit_id' => $unit, 'expected_revision' => $product['revision']];
    check($run('writer-b', array_replace($updateProduct, ['default_unit_id' => str_repeat('f', 32)]))['status'] === 'unknown_unit');
    check($run('writer-b', array_replace($updateProduct, ['name' => 'Apfelschorle']))['status'] === 'already_exists');
    $updateId = bin2hex(random_bytes(16));
    $changed = $run('writer-a', $updateProduct, $updateId);
    check($changed['status'] === 'confirmed' && $run('writer-a', $updateProduct, $updateId) === $changed);
    check($run('writer-b', $updateProduct)['status'] === 'product_changed');

    $current = $live->generalList(true);
    $updatedStore = array_column($current['stores'], null, 'id')[$storeId];
    check($updatedStore === array_replace($store, ['name' => 'Testmarkt Neu', 'revision' => $store['revision'] + 1]));
    check($current['active_trips'][0]['store_name_fallback'] === 'Testmarkt Neu');
    $updatedProduct = array_column($current['products'], null, 'id')[$productId];
    check($updatedProduct['name'] === 'Apfelsaft' && $updatedProduct['default_unit_id'] === $unit);
    $open = array_column($current['items'], null, 'id');
    check($open[$generalJuice] === array_replace($returned[$generalJuice], ['name' => 'Apfelsaft']));
    check($open[$marketJuice] === array_replace($returned[$marketJuice], ['name' => 'Apfelsaft']));
    check($live->archive(0, null, true)['trips'] === $archiveBefore);

    $fromName = $run('writer-a', array_replace($juice, ['name' => 'Apfelsaft', 'unit_id' => $unit]))['id'];
    $staleName = $run('writer-b', array_replace($juice, ['product_id' => $productId, 'unit_id' => $unit]))['id'];
    $newOldName = $run('writer-b', $juice)['id'];
    $items = array_column($live->generalList(true)['items'], null, 'id');
    check($items[$fromName]['product_id'] === $productId && $items[$fromName]['unit_id'] === $unit);
    check($items[$staleName]['product_id'] === $productId && $items[$staleName]['name'] === 'Apfelsaft');
    check($items[$newOldName]['product_id'] !== $productId && $items[$newOldName]['name'] === 'Saft');
    check($run('writer-b', ['type' => 'store.create', 'name' => $store['name']])['status'] === 'confirmed');
    echo "Stammdaten bearbeiten, Identität, Standardeinheit, Konflikte und vorhandene Mengen: OK\n";

    $buildPng = static function (int $edge, bool $detailed) use ($chunk): string {
        $pixels = '';
        for ($row = 0; $row < $edge; $row++) {
            $pixels .= "\0" . ($detailed ? random_bytes($edge * 4) : str_repeat("\xff\0\0\xff", $edge));
        }
        return "\x89PNG\r\n\x1a\n" . $chunk('IHDR', pack('NNCCCCC', $edge, $edge, 8, 6, 0, 0, 0))
            . $chunk('IDAT', gzcompress($pixels)) . $chunk('IEND', '');
    };
    $square = $buildPng(192, false);
    check(NativeStoreLogo::decode(base64_encode($square)) === $square);
    $detailed = $buildPng(96, true);
    check(strlen($detailed) > NativeStoreLogo::LEGACY_MAX_BYTES);
    check($run('writer-a', array_replace($logo, ['expected_revision' => $updatedStore['revision'],
        'png_base64' => base64_encode($detailed)]))['status'] === 'confirmed');
    $legacy = array_column($live->generalList(true)['stores'], null, 'id')[$storeId];
    $modern = array_column($live->generalList(true, detailedLogos: true)['stores'], null, 'id')[$storeId];
    check($legacy['logo'] === null && $modern['logo']['bytes'] === strlen($detailed));
    check($live->storeLogo($storeId, $modern['logo']['sha256'])['png_base64'] === base64_encode($detailed));
    foreach ([$buildPng(193, false), $buildPng(192, true)] as $invalidPng) {
        try {
            NativeStoreLogo::decode(base64_encode($invalidPng));
            throw new RuntimeException('Oversized logo accepted');
        } catch (\InvalidArgumentException $expected) {
            check(true);
        }
    }
    echo "Höher aufgelöste Logos, Größenlimits und Kompatibilität älterer Apps: OK\n";

    $snapshot = $live->generalList(true);
    check($snapshot['product_creation_unit'] === true);
    $newProduct = ['type' => 'product.create', 'name' => 'Blaubeeren', 'default_unit_id' => NativePlanning::key('unit', 'g')];
    check($run('writer-b', array_replace($newProduct, ['default_unit_id' => str_repeat('f', 32)]))['status'] === 'unknown_unit');
    check($live->generalList(true) == $snapshot);
    $operationId = bin2hex(random_bytes(16));
    $receipt = $run('writer-a', $newProduct, $operationId);
    check($receipt['status'] === 'confirmed' && $run('writer-a', $newProduct, $operationId) === $receipt);
    $made = array_column($live->generalList(true)['products'], null, 'name')['Blaubeeren'];
    check($made['default_unit_id'] === $newProduct['default_unit_id'] && $made['revision'] === 1);
    $withoutUnit = ['type' => 'product.create', 'name' => 'Heidelbeeren'];
    check(NativePlanning::validate($withoutUnit) === NativePlanning::validate($withoutUnit + ['default_unit_id' => null]));
    check($run('writer-b', $withoutUnit)['status'] === 'confirmed');
    check(!isset(array_column($live->generalList(true)['products'], null, 'name')['Heidelbeeren']['default_unit_id']));
}
