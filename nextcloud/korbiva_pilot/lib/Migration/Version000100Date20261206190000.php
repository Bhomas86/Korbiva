<?php
declare(strict_types=1);

namespace OCA\KorbivaPilot\Migration;

use Closure;
use OCA\KorbivaPilot\Repair\SeedPilotList;
use OCA\KorbivaPilot\Service\PilotStore;
use OCP\DB\Types;
use OCP\IDBConnection;
use OCP\Migration\IOutput;
use OCP\Migration\SimpleMigrationStep;

final class Version000100Date20261206190000 extends SimpleMigrationStep {
    public function __construct(private IDBConnection $database) {
    }

    public function changeSchema(IOutput $output, Closure $schemaClosure, array $options) {
        $schema = $schemaClosure();
        if (!$schema->hasTable(PilotStore::TABLE)) {
            $table = $schema->createTable(PilotStore::TABLE);
            $table->addColumn('id', Types::INTEGER, ['notnull' => true]);
            $table->addColumn('generation', Types::INTEGER, ['notnull' => true]);
            $table->addColumn('version', Types::INTEGER, ['notnull' => true]);
            $table->addColumn('payload', Types::TEXT, ['notnull' => true, 'length' => 1048576]);
            $table->setPrimaryKey(['id']);
        }
        return $schema;
    }

    public function postSchemaChange(IOutput $output, Closure $schemaClosure, array $options) {
        (new SeedPilotList($this->database))->run($output);
    }
}
