<?php
declare(strict_types=1);

namespace OCA\Korbiva\Controller;

use OCA\Korbiva\Service\NativeDatasetStore;
use OCP\AppFramework\Http;
use OCP\AppFramework\Http\Attribute\NoAdminRequired;
use OCP\AppFramework\Http\DataResponse;
use OCP\AppFramework\OCSController;
use OCP\IAppConfig;
use OCP\IGroupManager;
use OCP\IRequest;
use OCP\IUserSession;

final class ShoppingController extends OCSController {
    public const APP_ID = 'korbiva';

    public function __construct(
        IRequest $request,
        private IUserSession $users,
        private IGroupManager $groups,
        private IAppConfig $config,
        private NativeDatasetStore $store,
    ) {
        parent::__construct(self::APP_ID, $request);
    }

    #[NoAdminRequired]
    public function overview(): DataResponse {
        $user = $this->users->getUser();
        if ($user === null || !$user->isEnabled()) {
            return $this->denied();
        }
        $groupId = $this->config->getValueString(self::APP_ID, 'read_group_id');
        if ($groupId === '' || !($this->groups->get($groupId)?->inGroup($user) ?? false)) {
            return $this->denied();
        }
        $overview = $this->store->overview();
        if ($overview === null) {
            return $this->reply(['error' => 'native_dataset_unavailable'], Http::STATUS_SERVICE_UNAVAILABLE);
        }
        return $this->reply($overview, Http::STATUS_OK);
    }

    private function denied(): DataResponse {
        return $this->reply(['error' => 'group_access_required'], Http::STATUS_FORBIDDEN);
    }

    private function reply(array $data, int $status): DataResponse {
        return new DataResponse($data, $status, ['Cache-Control' => 'private, no-store']);
    }
}
