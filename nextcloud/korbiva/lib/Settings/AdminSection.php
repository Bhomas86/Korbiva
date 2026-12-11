<?php
declare(strict_types=1);

namespace OCA\Korbiva\Settings;

use OCP\IURLGenerator;
use OCP\Settings\IIconSection;

final class AdminSection implements IIconSection {
    public const ID = 'korbiva';

    public function __construct(private IURLGenerator $urls) {
    }

    public function getID(): string {
        return self::ID;
    }

    public function getName(): string {
        return 'Korbiva';
    }

    public function getPriority(): int {
        return 80;
    }

    public function getIcon(): string {
        return $this->urls->imagePath('core', 'actions/settings.svg');
    }
}
