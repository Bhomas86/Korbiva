<?php
declare(strict_types=1);

namespace OCA\Korbiva\Command;

use OCA\Korbiva\Service\ShoppingRehearsalStore;
use Symfony\Component\Console\Command\Command;
use Symfony\Component\Console\Input\InputInterface;
use Symfony\Component\Console\Input\InputOption;
use Symfony\Component\Console\Output\OutputInterface;
use Throwable;

final class PrepareShoppingTest extends Command {
    public function __construct(private ShoppingRehearsalStore $test) {
        parent::__construct();
    }

    protected function configure(): void {
        $this->setName('korbiva:prepare-shopping-test')->setDescription('Den isolierten Einkaufs-Funktionstest einmalig vorbereiten')
            ->addOption('android', null, InputOption::VALUE_NONE, 'Eigenen Einkauf für den Android-Test vorbereiten')
            ->addOption('start', null, InputOption::VALUE_NONE, 'Offene Posten für den Starttest vorbereiten');
    }

    protected function execute(InputInterface $input, OutputInterface $output): int {
        $android = (bool)$input->getOption('android');
        $start = (bool)$input->getOption('start');
        if ($android && $start) {
            $output->writeln('Bitte entweder --android oder --start angeben.');
            return Command::FAILURE;
        }
        $sample = $start ? 'start' : ($android ? 'android' : 'terminal');
        try {
            $created = $this->test->prepare($sample);
        } catch (Throwable) {
            $output->writeln('Datenbankfehler bei der Vorbereitung des Einkaufstests.');
            return Command::FAILURE;
        }
        $output->writeln($created ? 'Synthetischen Einkauf vorbereitet.' : 'Einkaufstest ist bereits vorbereitet.');
        return Command::SUCCESS;
    }
}
