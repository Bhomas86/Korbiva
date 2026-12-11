<?php
declare(strict_types=1);
?>
<div class="section">
    <h2>Team-Ordner</h2>
    <p><?php p($_['folderStatus']); ?>
        <?php if ($_['folderVersion'] !== ''): ?>
            (Version <?php p($_['folderVersion']); ?>)
        <?php endif; ?>
    </p>
    <p class="settings-hint">Der native Korbiva-Bestand wird in der Nextcloud-Datenbank gespeichert.</p>
</div>

<div class="section">
    <h2>Zugriff auf Korbiva</h2>
    <?php if ($_['notice'] !== ''): ?>
        <p class="<?php p($_['success'] ? 'success' : 'warning'); ?>" role="status"><?php p($_['notice']); ?></p>
    <?php endif; ?>

    <?php if ($_['groupId'] === ''): ?>
        <p>Richte die Nextcloud-Gruppe <?php p($_['defaultGroup']); ?> ein, um Konten für den nativen Bestand freizugeben.</p>
        <form action="<?php p($_['setupUrl']); ?>" method="post">
            <input type="hidden" name="requesttoken" value="<?php p($_['requesttoken']); ?>">
            <button type="submit" class="primary">Korbiva-Gruppe einrichten</button>
        </form>
    <?php else: ?>
        <p>Nextcloud-Gruppe <strong><?php p($_['groupId']); ?></strong></p>
        <?php if (!$_['managed']): ?>
            <p class="warning">Diese Gruppe kann hier nicht verwaltet werden. Prüfe die konfigurierte Gruppe in Nextcloud.</p>
        <?php else: ?>
            <p class="settings-hint">Gruppenmitglieder können die native Liste lesen und bearbeiten. Änderungen an der Gruppe wirken auch auf andere Freigaben, die sie verwenden.</p>
            <?php if ($_['canAdd']): ?>
                <?php script('korbiva', 'admin-user-search'); ?>
                <form action="<?php p($_['membershipUrl']); ?>" method="post">
                    <input type="hidden" name="requesttoken" value="<?php p($_['requesttoken']); ?>">
                    <input type="hidden" name="groupId" value="<?php p($_['groupId']); ?>">
                    <input type="hidden" name="change" value="grant">
                    <label for="korbiva-uid">Nextcloud-Benutzername</label>
                    <input type="text" name="uid" id="korbiva-uid" required autocomplete="off"
                           aria-controls="korbiva-user-suggestions"
                           data-search-url="<?php p($_['searchUrl']); ?>">
                    <button type="submit" class="primary">Hinzufügen</button>
                    <ul id="korbiva-user-suggestions" aria-label="Passende Nextcloud-Konten" hidden></ul>
                    <p id="korbiva-user-search-status" class="settings-hint" role="status"></p>
                </form>
            <?php endif; ?>
            <h3>Gruppenmitglieder</h3>
            <?php if ($_['members'] === []): ?>
                <p>Die Gruppe hat noch keine Mitglieder.</p>
            <?php else: ?>
                <ul>
                    <?php foreach ($_['members'] as $member): ?>
                        <li>
                            <?php if ($member->getDisplayName() !== $member->getUID()): ?>
                                <?php p($member->getDisplayName()); ?> (<?php p($member->getUID()); ?>)
                            <?php else: ?>
                                <?php p($member->getUID()); ?>
                            <?php endif; ?>
                            <?php if (!$member->isEnabled()): ?>
                                · Deaktiviert
                            <?php endif; ?>
                            <?php if ($_['canRemove']): ?>
                                <form action="<?php p($_['membershipUrl']); ?>" method="post">
                                    <input type="hidden" name="requesttoken" value="<?php p($_['requesttoken']); ?>">
                                    <input type="hidden" name="groupId" value="<?php p($_['groupId']); ?>">
                                    <input type="hidden" name="uid" value="<?php p($member->getUID()); ?>">
                                    <input type="hidden" name="change" value="revoke">
                                    <button type="submit" aria-label="<?php p(sprintf('%s aus der Gruppe entfernen', $member->getUID())); ?>">Entfernen</button>
                                </form>
                            <?php endif; ?>
                        </li>
                    <?php endforeach; ?>
                </ul>
            <?php endif; ?>
        <?php endif; ?>
    <?php endif; ?>
</div>

<div class="section">
    <h2>Native Einkaufsliste</h2>
    <?php if ($_['listReady']): ?>
        <p>Die native Liste ist eingerichtet.</p>
    <?php elseif ($_['managed']): ?>
        <p>Die freigegebene Gruppe startet mit einer leeren allgemeinen Liste.</p>
        <form action="<?php p($_['prepareUrl']); ?>" method="post">
            <input type="hidden" name="requesttoken" value="<?php p($_['requesttoken']); ?>">
            <button type="submit" class="primary">Leere Liste einrichten</button>
        </form>
    <?php else: ?>
        <p>Richte zuerst eine Gruppe für den Korbiva-Zugriff ein.</p>
    <?php endif; ?>
</div>
