<?php
declare(strict_types=1);

namespace OCA\Korbiva\Controller;

use InvalidArgumentException;
use OCA\Korbiva\Service\KorbivaAccess;
use OCA\Korbiva\Service\NativeDatasetStore;
use OCA\Korbiva\Service\QuantityTest;
use OCA\Korbiva\Service\QuantityTestStore;
use OCA\Korbiva\Service\ShoppingRehearsal;
use OCA\Korbiva\Service\ShoppingRehearsalStore;
use OCP\AppFramework\Http;
use OCP\AppFramework\Http\Attribute\NoAdminRequired;
use OCP\AppFramework\Http\DataResponse;
use OCP\AppFramework\OCSController;
use OCP\IAppConfig;
use OCP\IGroupManager;
use OCP\IRequest;
use OCP\IUserSession;
use OverflowException;

final class ShoppingController extends OCSController {
    public const APP_ID = 'korbiva';

    public function __construct(
        IRequest $request,
        private IUserSession $users,
        private IGroupManager $groups,
        private IAppConfig $config,
        private NativeDatasetStore $store,
        private QuantityTestStore $test,
        private ShoppingRehearsalStore $shoppingTest,
    ) {
        parent::__construct(self::APP_ID, $request);
    }

    #[NoAdminRequired]
    public function overview(): DataResponse {
        if ($this->member(KorbivaAccess::GROUP_KEY) === null) {
            return $this->denied();
        }
        $overview = $this->store->overview();
        if ($overview === null) {
            return $this->reply(['error' => 'native_dataset_unavailable'], Http::STATUS_SERVICE_UNAVAILABLE);
        }
        return $this->reply($overview, Http::STATUS_OK);
    }

    #[NoAdminRequired]
    public function writeTest(): DataResponse {
        if ($this->member('write_test_group_id') === null) {
            return $this->denied();
        }
        $state = $this->test->snapshot();
        return $state === null
            ? $this->reply(['error' => 'quantity_test_unavailable'], Http::STATUS_SERVICE_UNAVAILABLE)
            : $this->reply($state, Http::STATUS_OK);
    }

    #[NoAdminRequired]
    public function setTestQuantity(mixed $operation = null): DataResponse {
        $owner = $this->member('write_test_group_id');
        if ($owner === null) {
            return $this->denied();
        }
        if (!$this->hasJsonBody()) {
            return $this->reply(['error' => 'json_required'], Http::STATUS_UNSUPPORTED_MEDIA_TYPE);
        }
        try {
            $operation = QuantityTest::validate($operation);
        } catch (InvalidArgumentException $error) {
            return $this->reply(['error' => $error->getMessage()], Http::STATUS_BAD_REQUEST);
        }
        try {
            $result = $this->test->apply($owner, $operation);
        } catch (OverflowException) {
            return $this->reply(['error' => 'quantity_test_capacity_reached'], 507);
        }
        if ($result === null) {
            return $this->reply(['error' => 'quantity_test_unavailable_or_retry'], Http::STATUS_SERVICE_UNAVAILABLE);
        }
        return $this->reply($result, match ($result['status']) {
            'confirmed' => Http::STATUS_OK,
            'entry_not_found' => Http::STATUS_NOT_FOUND,
            default => Http::STATUS_CONFLICT,
        });
    }

    #[NoAdminRequired]
    public function batchTest(): DataResponse {
        if ($this->member('write_test_group_id') === null) {
            return $this->denied();
        }
        $state = $this->test->batchSnapshot();
        return $state === null
            ? $this->reply(['error' => 'quantity_batch_unavailable'], Http::STATUS_SERVICE_UNAVAILABLE)
            : $this->reply($state, Http::STATUS_OK);
    }

    #[NoAdminRequired]
    public function applyTestBatch(mixed $operations = null): DataResponse {
        $owner = $this->member('write_test_group_id');
        if ($owner === null) {
            return $this->denied();
        }
        if (!$this->hasJsonBody()) {
            return $this->reply(['error' => 'json_required'], Http::STATUS_UNSUPPORTED_MEDIA_TYPE);
        }
        try {
            $operations = QuantityTest::validateBatch($operations);
        } catch (InvalidArgumentException $error) {
            return $this->reply(['error' => $error->getMessage()], Http::STATUS_BAD_REQUEST);
        }
        try {
            $result = $this->test->applyBatch($owner, $operations);
        } catch (OverflowException) {
            return $this->reply(['error' => 'quantity_test_capacity_reached'], 507);
        }
        return $result === null
            ? $this->reply(['error' => 'quantity_batch_unavailable_or_retry'], Http::STATUS_SERVICE_UNAVAILABLE)
            : $this->reply($result, Http::STATUS_OK);
    }

    #[NoAdminRequired]
    public function shoppingTest(mixed $sample = 'terminal'): DataResponse {
        if ($this->member('write_test_group_id') === null) {
            return $this->denied();
        }
        if (!is_string($sample) || !isset(ShoppingRehearsalStore::SAMPLE_IDS[$sample])) {
            return $this->reply(['error' => 'INVALID_SAMPLE'], Http::STATUS_BAD_REQUEST);
        }
        $snapshot = $this->shoppingTest->snapshot($sample);
        if ($snapshot !== null && $sample !== 'terminal') {
            $snapshot['sample'] = $sample;
        }
        return $snapshot === null
            ? $this->reply(['error' => 'shopping_test_unavailable'], Http::STATUS_SERVICE_UNAVAILABLE)
            : $this->reply($snapshot, Http::STATUS_OK);
    }

    #[NoAdminRequired]
    public function applyShoppingTest(mixed $operation = null, mixed $sample = 'terminal'): DataResponse {
        $owner = $this->member('write_test_group_id');
        if ($owner === null) {
            return $this->denied();
        }
        if (!$this->hasJsonBody()) {
            return $this->reply(['error' => 'json_required'], Http::STATUS_UNSUPPORTED_MEDIA_TYPE);
        }
        if (!is_string($sample) || !isset(ShoppingRehearsalStore::SAMPLE_IDS[$sample])) {
            return $this->reply(['error' => 'INVALID_SAMPLE'], Http::STATUS_BAD_REQUEST);
        }
        try {
            $operation = ShoppingRehearsal::validate($operation);
        } catch (InvalidArgumentException $error) {
            return $this->reply(['error' => $error->getMessage()], Http::STATUS_BAD_REQUEST);
        }
        try {
            $result = $this->shoppingTest->apply($owner, $operation, $sample);
        } catch (OverflowException) {
            return $this->reply(['error' => 'shopping_test_capacity_reached'], 507);
        }
        if ($result === null) {
            return $this->reply(['error' => 'shopping_test_unavailable_or_retry'], Http::STATUS_SERVICE_UNAVAILABLE);
        }
        if ($sample !== 'terminal') {
            $result['sample'] = $sample;
        }
        return $this->reply($result, $result['status'] === 'confirmed' ? Http::STATUS_OK : Http::STATUS_CONFLICT);
    }

    private function hasJsonBody(): bool {
        $contentType = explode(';', $this->request->getHeader('Content-Type'), 2)[0];
        return strtolower(trim($contentType)) === 'application/json';
    }

    private function member(string $configKey): ?string {
        $user = $this->users->getUser();
        if ($user === null || !$user->isEnabled()) {
            return null;
        }
        $groupId = $this->config->getValueString(self::APP_ID, $configKey);
        return $groupId !== '' && ($this->groups->get($groupId)?->inGroup($user) ?? false) ? $user->getUID() : null;
    }

    private function denied(): DataResponse {
        return $this->reply(['error' => 'group_access_required'], Http::STATUS_FORBIDDEN);
    }

    private function reply(array $data, int $status): DataResponse {
        return new DataResponse($data, $status, ['Cache-Control' => 'private, no-store']);
    }
}
