<?php
declare(strict_types=1);

namespace OCA\KorbivaTransfer\Service;

use OCP\DB\QueryBuilder\IQueryBuilder;
use OCP\IDBConnection;
use Throwable;

final class RehearsalStore {
    public const TABLE = 'korbiva_transfer_rows';
    private const MANIFEST = 'manifest';

    public function __construct(private IDBConnection $database) {
    }

    /**
     * Store or verify one previously validated bundle. Check exact row bytes before
     * committing. The manifest primary key prevents two imports from taking the table.
     */
    public function rehearse(array $bundle, bool $write): array {
        $manifest = json_encode([
            'format' => 'korbiva-worker-transfer-v1',
            'sha256' => $bundle['sha256'],
            'source_version' => $bundle['source_version'],
        ], JSON_THROW_ON_ERROR);
        $rows = [self::MANIFEST => [$manifest]];
        foreach ($bundle['tables'] as $section => $sourceRows) {
            $rows[$section] = array_map(
                static fn (array $row): string => json_encode(
                    $row, JSON_THROW_ON_ERROR | JSON_UNESCAPED_UNICODE | JSON_UNESCAPED_SLASHES | JSON_PRESERVE_ZERO_FRACTION
                ),
                $sourceRows
            );
        }
        $this->database->beginTransaction();
        try {
            $existing = $this->readManifest();
            if ($existing === false && !$write) {
                throw new RehearsalFailure('rehearsal-not-found');
            }
            if ($existing === false) {
                foreach ($rows as $section => $payloads) {
                    foreach ($payloads as $position => $payload) {
                        $this->insert($section, $position, $payload);
                    }
                }
            } elseif ($existing['payload'] !== $manifest) {
                throw new RehearsalFailure('rehearsal-different-bundle');
            }
            $verified = $this->verifyRows($rows) - 1;
            $this->database->commit();
        } catch (Throwable $error) {
            $this->database->rollBack();
            throw $error;
        }

        return [
            'verified' => true,
            'source_version' => $bundle['source_version'],
            'rows_written' => $existing === false ? $verified : 0,
            'rows_verified' => $verified,
            'counts' => $bundle['counts'],
        ];
    }

    private function readManifest(): array|false {
        $query = $this->database->getQueryBuilder();
        $result = $query->select('payload')->from(self::TABLE)
            ->where($query->expr()->eq('section', $query->createNamedParameter(self::MANIFEST)))
            ->andWhere($query->expr()->eq('row_no', $query->createNamedParameter(0, IQueryBuilder::PARAM_INT)))
            ->executeQuery();
        try {
            return $result->fetchAssociative();
        } finally {
            $result->closeCursor();
        }
    }

    private function insert(string $section, int $position, string $payload): void {
        $query = $this->database->getQueryBuilder();
        $inserted = $query->insert(self::TABLE)->values([
            'section' => $query->createNamedParameter($section),
            'row_no' => $query->createNamedParameter($position, IQueryBuilder::PARAM_INT),
            'payload' => $query->createNamedParameter($payload),
        ])->executeStatement();
        if ($inserted !== 1) {
            throw new RehearsalFailure('rehearsal-insert-failed');
        }
    }

    private function verifyRows(array $rows): int {
        $total = array_sum(array_map('count', $rows));
        $query = $this->database->getQueryBuilder();
        $result = $query->select('section', 'row_no', 'payload')->from(self::TABLE)->executeQuery();
        $matched = 0;
        try {
            while (($saved = $result->fetchAssociative()) !== false) {
                $section = $saved['section'];
                $position = $saved['row_no'];
                if (!isset($rows[$section][$position]) || $rows[$section][$position] !== $saved['payload']) {
                    throw new RehearsalFailure('rehearsal-readback-mismatch');
                }
                unset($rows[$section][$position]);
                $matched++;
            }
        } finally {
            $result->closeCursor();
        }
        if ($matched !== $total) {
            throw new RehearsalFailure('rehearsal-readback-mismatch');
        }
        return $matched;
    }
}
