<?php
declare(strict_types=1);

namespace OCP {
    interface IDBConnection {
        public function insertIgnoreConflict(string $table, array $values): int;
    }
}

namespace OCP\Migration {
    interface IOutput {}
    interface IRepairStep {
        public function getName();
        public function run(IOutput $output);
    }
}

namespace {
    use OCA\KorbivaPilot\Repair\SeedPilotList;

    require __DIR__ . '/../korbiva_pilot/lib/Service/PilotList.php';
    require __DIR__ . '/../korbiva_pilot/lib/Service/PilotStore.php';
    require __DIR__ . '/../korbiva_pilot/lib/Repair/SeedPilotList.php';

    $database = new class implements OCP\IDBConnection {
        public array $rows = [];

        public function insertIgnoreConflict(string $table, array $values): int {
            if ($table !== 'korbiva_pilot_list' || $values['id'] !== 1) {
                throw new RuntimeException('Unexpected seed target');
            }
            if (isset($this->rows[1])) {
                return 0;
            }
            $this->rows[1] = $values;
            return 1;
        }
    };
    $output = new class implements OCP\Migration\IOutput {};
    $step = new SeedPilotList($database);
    $info = file_get_contents(__DIR__ . '/../korbiva_pilot/appinfo/info.xml');
    if (!preg_match('~<install>\s*<step>' . preg_quote(SeedPilotList::class, '~') . '</step>\s*</install>~', $info)) {
        throw new RuntimeException('Fresh-install seed step is missing');
    }
    $step->run($output);
    $created = $database->rows[1];
    if (count(json_decode($created['payload'], true, 16, JSON_THROW_ON_ERROR)['items']) !== 8) {
        throw new RuntimeException('Expected eight test items');
    }
    $database->rows[1]['version'] = 27;
    $step->run($output);
    if ($database->rows[1]['version'] !== 27) {
        throw new RuntimeException('Seed must preserve an existing list');
    }
    echo "Installationsschritt registriert, acht Testartikel angelegt, vorhandene Liste erhalten: OK\n";
}
