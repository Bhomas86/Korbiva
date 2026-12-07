<?php
declare(strict_types=1);

namespace OCA\KorbivaTransfer\Command;

use OCA\KorbivaTransfer\Service\RehearsalFailure;
use OCA\KorbivaTransfer\Service\RehearsalStore;
use OCA\KorbivaTransfer\Service\TransferBundle;
use Symfony\Component\Console\Command\Command;
use Symfony\Component\Console\Input\InputInterface;
use Symfony\Component\Console\Input\InputOption;
use Symfony\Component\Console\Output\OutputInterface;
use Throwable;
use UnexpectedValueException;

final class RehearseImport extends Command {
    public function __construct(private RehearsalStore $store) {
        parent::__construct();
    }

    protected function configure(): void {
        $this->setName('korbiva-transfer:rehearse')
            ->setDescription('Übernahmedatei von der Standardeingabe in getrennter Tabelle prüfen')
            ->addOption('expected-version', null, InputOption::VALUE_REQUIRED, 'Erwarteter Quellstand')
            ->addOption('write', null, InputOption::VALUE_NONE, 'Geprüfte Datensätze erstmalig speichern');
    }

    protected function execute(InputInterface $input, OutputInterface $output): int {
        $version = $input->getOption('expected-version');
        if (!is_string($version) || !ctype_digit($version)) {
            return $this->failure($output, 'expected-version-required');
        }
        try {
            $raw = stream_get_contents(STDIN, TransferBundle::MAX_BYTES + 1);
            if ($raw === false) {
                return $this->failure($output, 'transfer-unreadable-or-too-large');
            }
            $bundle = TransferBundle::read($raw);
            unset($raw);
        } catch (UnexpectedValueException $error) {
            return $this->failure($output, $error->getMessage());
        } catch (Throwable) {
            return $this->failure($output, 'transfer-could-not-be-read');
        }
        if ((string)$bundle['source_version'] !== $version) {
            return $this->failure($output, 'expected-version-mismatch');
        }
        try {
            $report = $this->store->rehearse($bundle, (bool)$input->getOption('write'));
        } catch (RehearsalFailure $error) {
            return $this->failure($output, $error->getMessage());
        } catch (Throwable) {
            return $this->failure($output, 'rehearsal-database-failed');
        }
        $output->writeln(json_encode($report, JSON_THROW_ON_ERROR | JSON_PRETTY_PRINT));
        return Command::SUCCESS;
    }

    private function failure(OutputInterface $output, string $reason): int {
        $output->writeln(json_encode(['verified' => false, 'reason' => $reason], JSON_THROW_ON_ERROR));
        return Command::FAILURE;
    }
}
