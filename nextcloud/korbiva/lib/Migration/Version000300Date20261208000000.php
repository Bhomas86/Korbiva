<?php
declare(strict_types=1);

namespace OCA\Korbiva\Migration;

use Closure;
use OCA\Korbiva\Service\QuantityTestStore;
use OCP\DB\Types;
use OCP\Migration\IOutput;
use OCP\Migration\SimpleMigrationStep;

final class Version000300Date20261208000000 extends SimpleMigrationStep {
    public function changeSchema(IOutput $output, Closure $schemaClosure, array $options) {
        $schema = $schemaClosure();
        if (!$schema->hasTable(QuantityTestStore::TABLE)) {
            $table = $schema->createTable(QuantityTestStore::TABLE);
            $table->addColumn('id', Types::INTEGER, ['notnull' => true]);
            $table->addColumn('generation', Types::INTEGER, ['notnull' => true]);
            $table->addColumn('payload', Types::TEXT, ['notnull' => true, 'length' => 8 * 1024 * 1024]);
            $table->setPrimaryKey(['id']);
        }
        return $schema;
    }
}
