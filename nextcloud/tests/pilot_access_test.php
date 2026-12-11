<?php
declare(strict_types=1);

namespace OCP {
    interface IRequest { public function getHeader(string $name): string; }
    interface IUserSession { public function getUser(): ?User; }
    interface IGroupManager { public function get(string $id): ?Group; }
    interface IAppConfig { public function getValueString(string $app, string $key): string; }
    interface IDBConnection { public function getQueryBuilder(): mixed; }

    final class User {
        public bool $enabled = true;
        public function isEnabled(): bool { return $this->enabled; }
        public function getUID(): string { return 'account-a'; }
    }
    final class Group {
        public bool $member = true;
        public function inGroup(User $user): bool { return $this->member; }
    }
}

namespace OCP\AppFramework {
    class OCSController {
        public function __construct(string $app, protected \OCP\IRequest $request) {}
    }
}

namespace OCP\AppFramework\Http {
    final class DataResponse {
        public function __construct(public array $data, public int $status, public array $headers) {}
    }
}

namespace OCP\AppFramework {
    final class Http {
        public const STATUS_OK = 200;
        public const STATUS_FORBIDDEN = 403;
        public const STATUS_BAD_REQUEST = 400;
        public const STATUS_UNSUPPORTED_MEDIA_TYPE = 415;
    }
}

namespace {
    use OCA\Korbiva\Controller\ShoppingController;
    use OCA\Korbiva\Service\NativeDatasetStore;
    use OCA\Korbiva\Service\QuantityTest;
    use OCA\Korbiva\Service\QuantityTestStore;
    use OCA\Korbiva\Service\ShoppingRehearsalStore;
    use OCA\KorbivaPilot\Controller\PilotController;
    use OCA\KorbivaPilot\Service\PilotStore;
    use OCP\Group;
    use OCP\User;

    require __DIR__ . '/../korbiva_pilot/lib/Service/PilotList.php';
    require __DIR__ . '/../korbiva_pilot/lib/Service/PilotStore.php';
    require __DIR__ . '/../korbiva_pilot/lib/Controller/PilotController.php';
    require __DIR__ . '/../korbiva/lib/Service/NativeDatasetStore.php';
    require __DIR__ . '/../korbiva/lib/Service/QuantityTest.php';
    require __DIR__ . '/../korbiva/lib/Service/RehearsalStateStore.php';
    require __DIR__ . '/../korbiva/lib/Service/QuantityTestStore.php';
    require __DIR__ . '/../korbiva/lib/Service/ShoppingRehearsal.php';
    require __DIR__ . '/../korbiva/lib/Service/ShoppingRehearsalStore.php';
    require __DIR__ . '/../korbiva/lib/Controller/ShoppingController.php';

    $request = new class implements OCP\IRequest {
        public string $type = 'application/json';
        public function getHeader(string $name): string { return $this->type; }
    };
    $session = new class implements OCP\IUserSession {
        public ?User $user = null;
        public function getUser(): ?User { return $this->user; }
    };
    $groups = new class implements OCP\IGroupManager {
        public ?Group $group = null;
        public function get(string $id): ?Group { return $id === 'test' ? $this->group : null; }
    };
    $config = new class implements OCP\IAppConfig {
        public string $id = '';
        public string $nativeGroup = '';
        public string $writeGroup = '';
        public function getValueString(string $app, string $key): string {
            return $app === 'korbiva' ? ($key === 'read_group_id' ? $this->nativeGroup : $this->writeGroup) : $this->id;
        }
    };
    $database = new class implements OCP\IDBConnection {
        public function getQueryBuilder(): mixed { throw new RuntimeException('Unexpected database access'); }
    };
    $store = new PilotStore($database);
    $controller = new PilotController($request, $session, $groups, $config, $store);
    $native = new ShoppingController($request, $session, $groups, $config, new NativeDatasetStore($database), new QuantityTestStore($database), new ShoppingRehearsalStore($database));
    $checks = [$controller->version(), $controller->snapshot(), $controller->batch([]), $native->overview(),
        $native->writeTest(), $native->setTestQuantity([]), $native->batchTest(), $native->applyTestBatch([]),
        $native->shoppingTest(), $native->applyShoppingTest([]), $native->shoppingTest('android'), $native->applyShoppingTest([], 'android'),
        $native->shoppingTest('start'), $native->applyShoppingTest([], 'start')];
    $session->user = new User();
    $checks[] = $controller->snapshot();
    $config->id = 'test';
    $checks[] = $controller->snapshot();
    $groups->group = new Group();
    $checks[] = $native->overview();
    $config->nativeGroup = 'missing';
    $checks[] = $native->overview();
    $config->nativeGroup = 'test';
    $session->user->enabled = false;
    $checks[] = $native->overview();
    $session->user->enabled = true;
    $checks[] = $native->writeTest();
    $checks[] = $native->setTestQuantity([]);
    $checks[] = $native->batchTest();
    $checks[] = $native->applyTestBatch([]);
    $checks[] = $native->shoppingTest();
    $checks[] = $native->applyShoppingTest([]);
    $config->writeGroup = 'test';
    if ($native->setTestQuantity([])->status !== 400 || $native->applyTestBatch([])->status !== 400
        || $native->applyShoppingTest([])->status !== 400 || $native->shoppingTest('unknown')->status !== 400) {
        throw new RuntimeException('Allowed writer must reach request validation');
    }
    try {
        $native->overview();
        throw new RuntimeException('Expected to reach protected database read');
    } catch (RuntimeException $error) {
        if ($error->getMessage() !== 'Unexpected database access') {
            throw $error;
        }
    }
    if ($controller->batch([])->status !== 400) {
        throw new RuntimeException('Allowed user must reach request validation');
    }
    $request->type = 'text/plain';
    if ($controller->batch([])->status !== 415) {
        throw new RuntimeException('Only JSON mutation inputs are accepted');
    }
    $groups->group->member = false;
    $checks[] = $native->overview();
    $checks[] = $native->writeTest();
    $checks[] = $native->setTestQuantity([]);
    $checks[] = $native->batchTest();
    $checks[] = $native->applyTestBatch([]);
    $checks[] = $native->shoppingTest();
    $checks[] = $native->applyShoppingTest([]);
    $checks[] = $controller->version();
    $checks[] = $controller->snapshot();
    $checks[] = $controller->batch([]);
    foreach ($checks as $response) {
        if ($response->status !== 403 || $response->headers['Cache-Control'] !== 'private, no-store') {
            throw new RuntimeException('Expected private access denial');
        }
    }
    echo "Fehlende Anmeldung, fehlende Gruppe und Gruppenentzug verweigern Zugriff vor Datenbankzugriff: OK\n";
}
