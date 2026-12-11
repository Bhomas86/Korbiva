<?php
declare(strict_types=1);

namespace OCA\Korbiva\Service;

use OCP\IAppConfig;
use OCP\IGroup;
use OCP\IGroupManager;
use OCP\IUserManager;

final class KorbivaAccess {
    public const APP_ID = 'korbiva';
    public const GROUP_KEY = 'read_group_id';
    public const DEFAULT_GROUP = 'korbiva-users';

    public function __construct(
        private IAppConfig $config,
        private IGroupManager $groups,
        private IUserManager $users,
    ) {
    }

    public function groupId(): string {
        return $this->config->getValueString(self::APP_ID, self::GROUP_KEY);
    }

    public function createGroup(): string {
        if ($this->groupId() !== '') {
            return 'group_already_configured';
        }
        if ($this->groups->get(self::DEFAULT_GROUP) !== null) {
            return 'group_name_in_use';
        }

        $group = $this->groups->createGroup(self::DEFAULT_GROUP);
        if ($group === null || $group->getUsers() !== []) {
            return 'group_setup_failed';
        }
        if (!$this->config->setValueString(self::APP_ID, self::GROUP_KEY, $group->getGID())) {
            return 'group_setup_failed';
        }
        return 'group_created';
    }

    public function managedGroup(): ?IGroup {
        $groupId = $this->groupId();
        return $groupId === '' || $groupId === 'admin' ? null : $this->groups->get($groupId);
    }

    public function setMembership(string $groupId, string $uid, bool $grant): string {
        $group = $this->managedGroup();
        if ($group === null || $group->getGID() !== $groupId) {
            return 'group_unavailable';
        }
        $user = $this->users->get($uid);
        if ($user === null) {
            return 'user_not_found';
        }
        if ($grant && !$user->isEnabled()) {
            return 'user_disabled';
        }
        if ($group->inGroup($user) === $grant) {
            return $grant ? 'already_granted' : 'already_revoked';
        }
        if ($grant && $group->canAddUser()) {
            $group->addUser($user);
        } elseif (!$grant && $group->canRemoveUser()) {
            $group->removeUser($user);
        } else {
            return 'membership_unavailable';
        }

        if ($group->inGroup($user) !== $grant) {
            return 'membership_unconfirmed';
        }
        return $grant ? 'granted' : 'revoked';
    }
}
