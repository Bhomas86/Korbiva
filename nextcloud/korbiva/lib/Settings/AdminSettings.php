<?php
declare(strict_types=1);

namespace OCA\Korbiva\Settings;

use OCA\Korbiva\Service\KorbivaAccess;
use OCA\Korbiva\Service\NativeDatasetStore;
use OCP\App\IAppManager;
use OCP\AppFramework\Http\TemplateResponse;
use OCP\IAppConfig;
use OCP\IRequest;
use OCP\IURLGenerator;
use OCP\IUser;
use OCP\Settings\ISettings;

final class AdminSettings implements ISettings {
    private const MESSAGES = [
        'group_created' => 'Die Korbiva-Gruppe wurde eingerichtet.',
        'group_already_configured' => 'Für Korbiva ist bereits eine Gruppe eingerichtet.',
        'group_name_in_use' => 'Der Gruppenname ist bereits belegt. Prüfe die Gruppe in der Nextcloud-Benutzerverwaltung.',
        'group_setup_failed' => 'Die Korbiva-Gruppe konnte nicht eingerichtet werden.',
        'group_unavailable' => 'Die Korbiva-Gruppe ist nicht verfügbar oder wurde geändert. Bitte prüfe die Gruppeneinstellungen.',
        'user_not_found' => 'Der Nextcloud-Benutzername wurde nicht gefunden.',
        'user_disabled' => 'Das Nextcloud-Konto ist deaktiviert.',
        'already_granted' => 'Das Konto ist bereits in der Gruppe.',
        'already_revoked' => 'Das Konto ist bereits aus der Gruppe entfernt.',
        'membership_unavailable' => 'Diese Gruppenmitgliedschaft kann in Nextcloud nicht geändert werden.',
        'membership_unconfirmed' => 'Nextcloud konnte die Änderung der Gruppenmitgliedschaft nicht bestätigen.',
        'granted' => 'Das Konto wurde zur Gruppe hinzugefügt.',
        'revoked' => 'Das Konto wurde aus der Gruppe entfernt.',
        'list_prepared' => 'Die native Liste ist eingerichtet.',
    ];

    public function __construct(
        private KorbivaAccess $access,
        private NativeDatasetStore $store,
        private IAppManager $apps,
        private IAppConfig $config,
        private IRequest $request,
        private IURLGenerator $urls,
    ) {
    }

    public function getForm(): TemplateResponse {
        $group = $this->access->managedGroup();
        $members = $group?->getUsers() ?? [];
        usort($members, static fn (IUser $first, IUser $second): int =>
            strnatcasecmp($first->getDisplayName(), $second->getDisplayName()));

        $result = $this->request->getParam('korbivaResult');
        $notice = is_string($result) ? (self::MESSAGES[$result] ?? '') : '';
        $folderVersion = $this->config->getValueString('groupfolders', 'installed_version');
        $folderStatus = match (true) {
            $this->apps->isEnabledForAnyone('groupfolders') => 'Aktiviert',
            $folderVersion !== '' => 'Installiert, aber deaktiviert',
            default => 'Nicht installiert',
        };

        return new TemplateResponse(KorbivaAccess::APP_ID, 'admin', [
            'folderStatus' => $folderStatus,
            'folderVersion' => $folderVersion,
            'groupId' => $group?->getGID() ?? $this->access->groupId(),
            'defaultGroup' => KorbivaAccess::DEFAULT_GROUP,
            'managed' => $group !== null,
            'members' => $members,
            'canAdd' => $group?->canAddUser() ?? false,
            'canRemove' => $group?->canRemoveUser() ?? false,
            'notice' => $notice,
            'success' => in_array($result, ['group_created', 'granted', 'revoked', 'already_granted', 'already_revoked', 'list_prepared'], true),
            'setupUrl' => $this->urls->linkToRoute('korbiva.admin.createGroup'),
            'membershipUrl' => $this->urls->linkToRoute('korbiva.admin.setMembership'),
            'searchUrl' => $this->urls->linkToRoute('korbiva.admin.findUsers'),
            'listReady' => $this->store->listPrepared(),
            'prepareUrl' => $this->urls->linkToRoute('korbiva.admin.prepareList'),
        ], TemplateResponse::RENDER_AS_BLANK);
    }

    public function getSection(): string {
        return AdminSection::ID;
    }

    public function getPriority(): int {
        return 10;
    }
}
