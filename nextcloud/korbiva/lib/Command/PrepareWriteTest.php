<?php
declare(strict_types=1);

namespace OCA\Korbiva\Command;

use DomainException;
use OCA\Korbiva\Service\NativeDatasetStore;
use OCA\Korbiva\Service\QuantityTestStore;
use Symfony\Component\Console\Command\Command;
use Symfony\Component\Console\Input\InputInterface;
use Symfony\Component\Console\Input\InputOption;
use Symfony\Component\Console\Output\OutputInterface;
use Throwable;

final class PrepareWriteTest extends Command {
    public function __construct(private NativeDatasetStore $source, private QuantityTestStore $test) {
        parent::__construct();
    }

    protected function configure(): void {
        $this->setName('korbiva:prepare-write-test')
            ->setDescription('Einen offenen Posten für den isolierten Schreibtest kopieren')
            ->addOption('expected-version', null, InputOption::VALUE_REQUIRED, 'Erwarteter Quellstand')
            ->addOption('with-batch', null, InputOption::VALUE_NONE, 'Acht zusätzliche Stapel-Testposten vorbereiten');
    }

    protected function execute(InputInterface $input, OutputInterface $output): int {
        $version = $input->getOption('expected-version');
        if (!is_string($version) || !ctype_digit($version) || (string)(int)$version !== $version) {
            $output->writeln('Erwarteten Quellstand mit --expected-version angeben.');
            return Command::FAILURE;
        }
        try {
            $source = $this->source->quantityTestSource((int)$version);
            $withBatch = (bool)$input->getOption('with-batch');
            $created = $withBatch ? $this->test->prepareBatch($source) : $this->test->prepare($source);
        } catch (DomainException $error) {
            $output->writeln('Schreibtest konnte nicht vorbereitet werden (' . $error->getMessage() . ').');
            return Command::FAILURE;
        } catch (Throwable) {
            $output->writeln('Datenbankfehler bei der Vorbereitung des Schreibtests.');
            return Command::FAILURE;
        }
        $label = $withBatch ? 'Stapelschreibtest' : 'Schreibtest';
        $output->writeln($created ? $label . ' für Quellstand ' . $version . ' vorbereitet.'
            : $label . ' bereits vorhanden. Die bisherigen Ergebnisse bleiben erhalten.');
        return Command::SUCCESS;
    }
}
