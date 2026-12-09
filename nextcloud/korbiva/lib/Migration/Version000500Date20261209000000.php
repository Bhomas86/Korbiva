<?php
declare(strict_types=1);

namespace OCA\Korbiva\Migration;

use Closure;
use OCA\Korbiva\Service\ShoppingRehearsalStore;
use OCP\DB\Types;
use OCP\Migration\IOutput;
use OCP\Migration\SimpleMigrationStep;

final class Version000500Date20261209000000 extends SimpleMigrationStep {
    public function changeSchema(IOutput $output, Closure $schemaClosure, array $options) {
        $schema = $schemaClosure();
        if (!$schema->hasTable(ShoppingRehearsalStore::TABLE)) {
            $table = $schema->createTable(ShoppingRehearsalStore::TABLE);
            $table->addColumn('id', Types::INTEGER, ['notnull' => true]);
            $table->addColumn('generation', Types::INTEGER, ['notnull' => true]);
            $table->addColumn('payload', Types::TEXT, ['notnull' => true, 'length' => 1024 * 1024]);
            $table->setPrimaryKey(['id']);
        }
        return $schema;
    }
}
