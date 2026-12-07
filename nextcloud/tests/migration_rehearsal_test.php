<?php
declare(strict_types=1);

namespace OCP {
    interface IDBConnection {
        public function getQueryBuilder();
        public function beginTransaction();
        public function commit();
        public function rollBack();
    }
}

namespace OCP\DB\QueryBuilder {
    interface IQueryBuilder {
        public const PARAM_INT = 1;
    }
}

namespace {
    use OCA\KorbivaTransfer\Service\RehearsalFailure;
    use OCA\KorbivaTransfer\Service\RehearsalStore;
    use OCA\KorbivaTransfer\Service\TransferBundle;

    foreach (['TransferBundle', 'RehearsalFailure', 'RehearsalStore'] as $name) {
        require __DIR__ . '/../korbiva_transfer/lib/Service/' . $name . '.php';
    }

    final class Database implements OCP\IDBConnection {
        public array $rows = [];
        private ?array $before = null;
        public bool $damageOnRead = false;

        public function getQueryBuilder(): Query {
            return new Query($this);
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
        private array $columns = [];
        private array $filters = [];
        private array $values = [];

        public function __construct(private Database $database) {
        }
        public function select(string ...$columns): self {
            $this->columns = $columns;
            return $this;
        }
        public function from(string $table): self {
            check($table === 'korbiva_transfer_rows');
            return $this;
        }
        public function insert(string $table): self {
            return $this->from($table);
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
        public function where(array $filter): self {
            $this->filters = [$filter];
            return $this;
        }
        public function andWhere(array $filter): self {
            $this->filters[] = $filter;
            return $this;
        }
        public function executeStatement(): int {
            $key = $this->values['section'] . '/' . $this->values['row_no'];
            check(!isset($this->database->rows[$key]));
            $this->database->rows[$key] = $this->values;
            return 1;
        }
        public function executeQuery(): Result {
            $matching = [];
            foreach ($this->database->rows as $row) {
                foreach ($this->filters as [$column, $value]) {
                    if ($row[$column] !== $value) {
                        continue 2;
                    }
                }
                $matching[] = array_intersect_key($row, array_flip($this->columns));
            }
            if ($this->database->damageOnRead && $this->filters === []) {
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
}
