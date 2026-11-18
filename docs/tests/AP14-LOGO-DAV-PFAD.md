# AP14 – Logo-Pfadkorrektur

Geräte-/Betreiberbefund nach Beta12: Worker stoppt in
store_logos.publish → NextcloudDav._url mit SyncError. Die lesende check-Prüfung
ist erfolgreich, da sie keine Logo-Publikation durchläuft.

Ursache im Code reproduziert: logo-<64-stelliger SHA256>.png hat73 Zeichen;
die allgemeine v1-Pfadsegmentprüfung erlaubt höchstens64. Der Fehler entsteht
vor der HTTP-Anfrage und belegt keinen Nextcloud-Rechtefehler.

PartitionedDav erlaubt nun ausschließlich catalog/logo-[0-9a-f]{64}.png.
UID und Mount werden weiterhin durch die unveränderte v1-Prüfung validiert.
Andere lange Namen, andere Ordner, Traversal und weitere Pfadsegmente bleiben
gesperrt. Kein globales Aufweichen gebundener v1-Quellen, keine neue APK.

Lokale Prüfung:159 Worker-Tests erfolgreich, einschließlich Regression für
den echten73-Zeichen-Namen und negative Pfadfälle. Keine Actions für diese
reine Worker-Korrektur gestartet. Nach Merge muss der Betreiber einen neuen
Checkout verwenden und denselben v2-Testworker mit bestehender privater
Konfiguration wiederaufnehmen. Reale Logo-Publikation/Rechte/Handyanzeige
sind noch nicht bestätigt.
