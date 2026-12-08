<?php
declare(strict_types=1);

namespace OCA\KorbivaTransfer\Migration;

use Closure;
use OCA\KorbivaTransfer\Service\RehearsalStore;
use OCA\KorbivaTransfer\Service\TransferBundle;
use OCP\DB\Types;
use OCP\Migration\IOutput;
use OCP\Migration\SimpleMigrationStep;

final class Version000100Date20261207190000 extends SimpleMigrationStep {
    public function changeSchema(IOutput $output, Closure $schemaClosure, array $options) {
        $schema = $schemaClosure();
        if (!$schema->hasTable(RehearsalStore::TABLE)) {
            $table = $schema->createTable(RehearsalStore::TABLE);
            $table->addColumn('section', Types::STRING, ['notnull' => true, 'length' => 32]);
            $table->addColumn('row_no', Types::INTEGER, ['notnull' => true]);
            $table->addColumn('payload', Types::TEXT, ['notnull' => true, 'length' => TransferBundle::MAX_BYTES]);
            $table->setPrimaryKey(['section', 'row_no']);
        }
        return $schema;
    }
}
