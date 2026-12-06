<?php
declare(strict_types=1);

namespace OCA\KorbivaPilot\Repair;

use OCA\KorbivaPilot\Service\PilotList;
use OCA\KorbivaPilot\Service\PilotStore;
use OCP\IDBConnection;
use OCP\Migration\IOutput;
use OCP\Migration\IRepairStep;

/** Installation runs only schema migrations before executing app install steps. */
final class SeedPilotList implements IRepairStep {
    public function __construct(private IDBConnection $database) {
    }

    public function getName(): string {
        return 'Korbiva-Pilotliste bei Bedarf anlegen';
    }

    public function run(IOutput $output): void {
        $this->database->insertIgnoreConflict(PilotStore::TABLE, [
            'id' => PilotStore::LIST_ID,
            'generation' => 0,
            'version' => 0,
            'payload' => json_encode(PilotList::seed(), JSON_THROW_ON_ERROR),
        ]);
    }
}
