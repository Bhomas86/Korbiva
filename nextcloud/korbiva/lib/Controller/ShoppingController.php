<?php
declare(strict_types=1);

namespace OCA\Korbiva\Controller;

use InvalidArgumentException;
use OCA\Korbiva\Service\KorbivaAccess;
use OCA\Korbiva\Service\NativeDatasetStore;
use OCA\Korbiva\Service\NativePlanning;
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
    public function generalList(): DataResponse {
        return $this->readList(false);
    }

    #[NoAdminRequired]
    public function planning(): DataResponse {
        return $this->readList(true);
    }

    #[NoAdminRequired]
    public function storeLogo(string $storeId, string $digest): DataResponse {
        if ($this->member(KorbivaAccess::GROUP_KEY) === null) {
            return $this->denied();
        }
        $logo = $this->validListRequest($digest, $storeId) ? $this->store->storeLogo($storeId, $digest) : null;
        return $logo === null
            ? $this->reply(['error' => 'logo_not_found'], Http::STATUS_NOT_FOUND)
            : $this->reply($logo, Http::STATUS_OK);
    }

    private function readList(bool $planning): DataResponse {
        $owner = $this->member(KorbivaAccess::GROUP_KEY);
        if ($owner === null) {
            return $this->denied();
        }
        $list = $this->store->generalList($planning, $owner, $this->supportsGeneralCheckout(),
            $this->request->getHeader('X-Korbiva-Detailed-Logos') === '1');
        return $list === null
            ? $this->reply(['error' => 'list_unavailable'], Http::STATUS_SERVICE_UNAVAILABLE)
            : $this->reply($list, Http::STATUS_OK);
    }

    #[NoAdminRequired]
    public function addListItem(mixed $dataset = null, mixed $id = null, mixed $name = null): DataResponse {
        $owner = $this->member(KorbivaAccess::GROUP_KEY);
        if ($owner === null) {
            return $this->denied();
        }
        if (!$this->hasJsonBody()) {
            return $this->reply(['error' => 'json_required'], Http::STATUS_UNSUPPORTED_MEDIA_TYPE);
        }
        if (!$this->validListRequest($dataset, $id) || !NativePlanning::validName($name)) {
            return $this->reply(['error' => 'invalid_list_item'], Http::STATUS_BAD_REQUEST);
        }
        return $this->listReceipt($this->store->addToGeneralList($owner, $dataset, $id, $name));
    }

    #[NoAdminRequired]
    public function applyPlanning(mixed $dataset = null, mixed $id = null, mixed $operation = null): DataResponse {
        $owner = $this->member(KorbivaAccess::GROUP_KEY);
        if ($owner === null) {
            return $this->denied();
        }
        if (!$this->hasJsonBody()) {
            return $this->reply(['error' => 'json_required'], Http::STATUS_UNSUPPORTED_MEDIA_TYPE);
        }
        if (!$this->validListRequest($dataset, $id)) {
            return $this->reply(['error' => 'invalid_list_item'], Http::STATUS_BAD_REQUEST);
        }
        try {
            $operation = NativePlanning::validate($operation);
        } catch (InvalidArgumentException) {
            return $this->reply(['error' => 'invalid_list_item'], Http::STATUS_BAD_REQUEST);
        }
        return $this->listReceipt($this->store->applyPlanning($owner, $dataset, $id, $operation));
    }

    private function validListRequest(mixed $dataset, mixed $id): bool {
        return is_string($dataset) && preg_match('/\A[0-9a-f]{64}\z/', $dataset) === 1
            && is_string($id) && preg_match('/\A[0-9a-f]{32}\z/', $id) === 1;
    }

    private function listReceipt(?array $receipt): DataResponse {
        return match ($receipt['status'] ?? null) {
            'confirmed' => $this->reply($receipt, Http::STATUS_OK),
            'dataset_changed', 'operation_conflict', 'list_full', 'entry_changed', 'unknown_unit',
            'unknown_store', 'already_exists', 'catalog_full', 'store_changed', 'product_changed', 'checkout_conflict' => $this->reply($receipt, Http::STATUS_CONFLICT),
            default => $this->reply(['error' => 'list_retry'], Http::STATUS_SERVICE_UNAVAILABLE),
        };
    }

    #[NoAdminRequired]
    public function checkout(string $id): DataResponse {
        if ($this->member(KorbivaAccess::GROUP_KEY) === null) {
            return $this->denied();
        }
        if (preg_match('/\A[0-9a-f]{32}\z/', $id) !== 1) {
            return $this->reply(['error' => 'invalid_trip'], Http::STATUS_BAD_REQUEST);
        }
        return $this->checkoutRead($this->store->checkout($id));
    }

    #[NoAdminRequired]
    public function archive(string $before, string $storeId): DataResponse {
        if ($this->member(KorbivaAccess::GROUP_KEY) === null) {
            return $this->denied();
        }
        $includeGeneral = $this->supportsGeneralCheckout();
        if (preg_match('/\A(?:0|[1-9][0-9]{0,17})\z/', $before) !== 1
            || ($storeId !== 'all' && !($includeGeneral && $storeId === 'general')
                && preg_match('/\A[0-9a-f]{32}\z/', $storeId) !== 1)) {
            return $this->reply(['error' => 'invalid_archive_cursor'], Http::STATUS_BAD_REQUEST);
        }
        return $this->checkoutRead($this->store->archive((int)$before, $storeId === 'all' ? null : $storeId, $includeGeneral));
    }

    #[NoAdminRequired]
    public function learning(): DataResponse {
        $owner = $this->member(KorbivaAccess::GROUP_KEY);
        return $owner === null ? $this->denied() : $this->checkoutRead($this->store->learning($owner));
    }

    private function checkoutRead(?array $data): DataResponse {
        return $data === null
            ? $this->reply(['error' => 'checkout_unavailable'], Http::STATUS_SERVICE_UNAVAILABLE)
            : $this->reply($data, Http::STATUS_OK);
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

    private function supportsGeneralCheckout(): bool {
        return $this->request->getHeader('X-Korbiva-General-Checkout') === '1';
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
