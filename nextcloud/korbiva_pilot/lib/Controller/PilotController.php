<?php
declare(strict_types=1);

namespace OCA\KorbivaPilot\Controller;

use InvalidArgumentException;
use OCA\KorbivaPilot\Service\PilotList;
use OCA\KorbivaPilot\Service\PilotStore;
use OCP\AppFramework\Http;
use OCP\AppFramework\Http\Attribute\NoAdminRequired;
use OCP\AppFramework\Http\DataResponse;
use OCP\AppFramework\OCSController;
use OCP\IAppConfig;
use OCP\IGroupManager;
use OCP\IRequest;
use OCP\IUserSession;
use OverflowException;

final class PilotController extends OCSController {
    public const APP_ID = 'korbiva_pilot';

    public function __construct(
        IRequest $request,
        private IUserSession $users,
        private IGroupManager $groups,
        private IAppConfig $config,
        private PilotStore $store,
    ) {
        parent::__construct(self::APP_ID, $request);
    }

    #[NoAdminRequired]
    public function version(): DataResponse {
        if ($this->member() === null) {
            return $this->denied();
        }
        return $this->reply(['version' => $this->store->version()]);
    }

    #[NoAdminRequired]
    public function snapshot(): DataResponse {
        if ($this->member() === null) {
            return $this->denied();
        }
        return $this->reply($this->store->snapshot());
    }

    #[NoAdminRequired]
    public function batch(mixed $operations = null): DataResponse {
        $owner = $this->member();
        if ($owner === null) {
            return $this->denied();
        }
        $contentType = explode(';', $this->request->getHeader('Content-Type'), 2)[0];
        if (strtolower(trim($contentType)) !== 'application/json') {
            return $this->reply(['error' => 'json_required'], Http::STATUS_UNSUPPORTED_MEDIA_TYPE);
        }
        try {
            $operations = PilotList::validateBatch($operations);
        } catch (InvalidArgumentException $error) {
            return $this->reply(['error' => $error->getMessage()], Http::STATUS_BAD_REQUEST);
        }
        try {
            $result = $this->store->apply($owner, $operations);
        } catch (OverflowException) {
            return $this->reply(['error' => 'pilot_capacity_reached'], 507);
        }
        if ($result === null) {
            return $this->reply(['error' => 'concurrent_write_retry'], Http::STATUS_SERVICE_UNAVAILABLE);
        }
        return $this->reply($result);
    }

    private function member(): ?string {
        $user = $this->users->getUser();
        $groupId = $this->config->getValueString(self::APP_ID, 'group_id');
        if ($user === null || !$user->isEnabled() || $groupId === '') {
            return null;
        }
        $group = $this->groups->get($groupId);
        return $group !== null && $group->inGroup($user) ? $user->getUID() : null;
    }

    private function denied(): DataResponse {
        return $this->reply(['error' => 'group_access_required'], Http::STATUS_FORBIDDEN);
    }

    private function reply(array $data, int $status = Http::STATUS_OK): DataResponse {
        return new DataResponse($data, $status, ['Cache-Control' => 'private, no-store']);
    }
}
