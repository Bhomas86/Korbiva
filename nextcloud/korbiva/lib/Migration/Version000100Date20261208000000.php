<?php
declare(strict_types=1);

namespace OCA\Korbiva\Migration;

use Closure;
use OCA\Korbiva\Service\NativeDatasetStore;
use OCP\DB\Types;
use OCP\Migration\IOutput;
use OCP\Migration\SimpleMigrationStep;

final class Version000100Date20261208000000 extends SimpleMigrationStep {
    public function changeSchema(IOutput $output, Closure $schemaClosure, array $options) {
        $schema = $schemaClosure();
        if (!$schema->hasTable(NativeDatasetStore::DATASET)) {
            $table = $schema->createTable(NativeDatasetStore::DATASET);
            $table->addColumn('id', Types::INTEGER, ['notnull' => true]);
            $table->addColumn('source_version', Types::BIGINT, ['notnull' => true]);
            $table->addColumn('source_sha256', Types::STRING, ['notnull' => true, 'length' => 64]);
            $table->setPrimaryKey(['id']);
        }
        if (!$schema->hasTable(NativeDatasetStore::RECORDS)) {
            $table = $schema->createTable(NativeDatasetStore::RECORDS);
            $table->addColumn('dataset_id', Types::INTEGER, ['notnull' => true]);
            $table->addColumn('kind', Types::STRING, ['notnull' => true, 'length' => 32]);
            $table->addColumn('record_id', Types::STRING, ['notnull' => true, 'length' => 64]);
            $table->addColumn('payload', Types::TEXT, ['notnull' => true, 'length' => 32 * 1024 * 1024]);
            $table->setPrimaryKey(['dataset_id', 'kind', 'record_id']);
        }
        return $schema;
    }
}
