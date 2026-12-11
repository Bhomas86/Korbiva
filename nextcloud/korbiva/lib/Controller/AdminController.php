<?php
declare(strict_types=1);

namespace OCA\Korbiva\Controller;

use OCA\Korbiva\Service\KorbivaAccess;
use OCA\Korbiva\Service\NativeDatasetStore;
use OCA\Korbiva\Settings\AdminSection;
use OCP\AppFramework\Controller;
use OCP\AppFramework\Http\JSONResponse;
use OCP\AppFramework\Http\RedirectResponse;
use OCP\IRequest;
use OCP\IURLGenerator;

final class AdminController extends Controller {
    public function __construct(
        IRequest $request,
        private KorbivaAccess $access,
        private NativeDatasetStore $store,
        private IURLGenerator $urls,
    ) {
        parent::__construct(KorbivaAccess::APP_ID, $request);
    }

    public function createGroup(): RedirectResponse {
        return $this->back($this->access->createGroup());
    }

    public function prepareList(): RedirectResponse {
        if ($this->access->managedGroup() === null) {
            return $this->back('group_unavailable');
        }
        $this->store->prepareList();
        return $this->back('list_prepared');
    }

    public function findUsers(mixed $groupId = null, mixed $query = null): JSONResponse {
        $users = is_string($groupId) && is_string($query) ? $this->access->findUsers($groupId, trim($query)) : [];
        return new JSONResponse(['users' => $users], 200, ['Cache-Control' => 'private, no-store']);
    }

    public function setMembership(mixed $groupId = null, mixed $uid = null, mixed $change = null): RedirectResponse {
        if (!is_string($groupId) || !is_string($uid) || trim($uid) === ''
            || !in_array($change, ['grant', 'revoke'], true)) {
            return $this->back('membership_unavailable');
        }
        return $this->back($this->access->setMembership($groupId, trim($uid), $change === 'grant'));
    }

    private function back(string $result): RedirectResponse {
        return new RedirectResponse($this->urls->linkToRoute('settings.AdminSettings.index', [
            'section' => AdminSection::ID,
            'korbivaResult' => $result,
        ]));
    }
}
