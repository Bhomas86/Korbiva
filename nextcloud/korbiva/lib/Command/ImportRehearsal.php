<?php
declare(strict_types=1);

namespace OCA\Korbiva\Command;

use DomainException;
use OCA\Korbiva\Service\NativeDatasetStore;
use OCA\Korbiva\Service\ShoppingDataset;
use OCA\KorbivaTransfer\Service\RehearsalFailure;
use OCA\KorbivaTransfer\Service\RehearsalStore;
use OCA\KorbivaTransfer\Service\TransferBundle;
use OCP\IDBConnection;
use Symfony\Component\Console\Command\Command;
use Symfony\Component\Console\Input\InputInterface;
use Symfony\Component\Console\Input\InputOption;
use Symfony\Component\Console\Output\OutputInterface;
use Throwable;
use UnexpectedValueException;

final class ImportRehearsal extends Command {
    public function __construct(private IDBConnection $database) {
        parent::__construct();
    }

    protected function configure(): void {
        $this->setName('korbiva:import-rehearsal')
            ->setDescription('Geprüften Altbestand in das native Einkaufsmodell übernehmen und prüfen')
            ->addOption('expected-version', null, InputOption::VALUE_REQUIRED, 'Erwarteter Quellstand')
            ->addOption('write', null, InputOption::VALUE_NONE, 'Geprüften Bestand erstmalig übernehmen');
    }

    protected function execute(InputInterface $input, OutputInterface $output): int {
        $version = $input->getOption('expected-version');
        if (!is_string($version) || !ctype_digit($version)) {
            return $this->failure($output, 'expected-version-required');
        }
        if (!class_exists(TransferBundle::class) || !class_exists(RehearsalStore::class)) {
            return $this->failure($output, 'transfer-app-required');
        }
        try {
            $raw = stream_get_contents(STDIN, TransferBundle::MAX_BYTES + 1);
            if ($raw === false) {
                return $this->failure($output, 'transfer-unreadable-or-too-large');
            }
            $bundle = TransferBundle::read($raw);
            unset($raw);
            if ((string)$bundle['source_version'] !== $version) {
                return $this->failure($output, 'expected-version-mismatch');
            }
            (new RehearsalStore($this->database))->rehearse($bundle, false);
            $records = ShoppingDataset::fromTransfer($bundle);
            $result = (new NativeDatasetStore($this->database))->import(
                $records, $bundle['source_version'], $bundle['sha256'], (bool)$input->getOption('write')
            );
        } catch (DomainException | RehearsalFailure | UnexpectedValueException $error) {
            return $this->failure($output, $error->getMessage());
        } catch (Throwable) {
            return $this->failure($output, 'native-import-failed');
        }
        $counts = array_map('count', $result['records']);
        $total = array_sum($counts);
        $output->writeln(json_encode([
            'verified' => true,
            'source_version' => $bundle['source_version'],
            'records_written' => $result['written'] ? $total : 0,
            'records_verified' => $total,
            'counts' => $counts,
            'shopping_checks' => $result['shopping_checks'],
        ], JSON_THROW_ON_ERROR | JSON_PRETTY_PRINT));
        return Command::SUCCESS;
    }

    private function failure(OutputInterface $output, string $reason): int {
        $output->writeln(json_encode(['verified' => false, 'reason' => $reason], JSON_THROW_ON_ERROR));
        return Command::FAILURE;
    }
}
