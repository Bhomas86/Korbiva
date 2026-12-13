# Korbiva

**Gemeinsame Einkaufslisten für Android und deine Nextcloud.** Mit Korbiva plant ihr Einkäufe zusammen, hakt Artikel unterwegs ab und könnt später nachsehen, was ihr gekauft habt. Alle melden sich mit ihrem eigenen Nextcloud-Konto an. Die Listen und der Einkaufsverlauf liegen in der Datenbank eurer Nextcloud.

[Android-App herunterladen](https://github.com/Bhomas86/Korbiva/releases/latest) · [Einrichtung für Nextcloud-Admins](#einrichtung-für-nextcloud-admins) · [Startseitenentwurf ansehen](docs/ui-references/korbiva-startseite-freigegeben.jpg)

## Was Korbiva kann

- **Einkäufe planen.** Sammelt Artikel auf der allgemeinen Liste oder legt eigene Listen für eure Geschäfte an. Artikel können eine Menge und eine Einheit haben. Häufig verwendete Artikel lassen sich aus Vorschlägen übernehmen.
- **Zusammen einkaufen.** Startet einen allgemeinen Einkauf oder wählt ein Geschäft. Für einen Einkauf im Geschäft zeigt Korbiva offene Artikel aus der allgemeinen Liste und der Geschäftsliste zusammen an. Ihr könnt Artikel abhaken, Teilmengen kaufen und Positionen aus dem Wagen zurücklegen.
- **Im Verlauf nachsehen.** Abgeschlossene Einkäufe erscheinen mit ihren Positionen im Verlauf. Bei Bedarf lässt sich ein Einkauf wiederherstellen.
- **Stammdaten pflegen.** Unter **Verwalten** könnt ihr Geschäfte und Artikel anlegen, umbenennen und eine Standardeinheit pro Artikel hinterlegen.

Korbiva ist auf Deutsch, Englisch, Französisch, Spanisch und Niederländisch verfügbar. Sprache, Darstellung und Dezimalzeichen stellt ihr im Profil ein. Offline könnt ihr den zuletzt synchronisierten Listenstand ansehen. Änderungen benötigen eine Verbindung zur Nextcloud.

## Voraussetzungen

- **Auf dem Handy** Android 12 oder neuer.
- **Auf dem Server** eine per HTTPS erreichbare Nextcloud 35 mit der nativen Korbiva-App 0.16.0 für Android 1.0.0.
- **Für alle Mitwirkenden** ein freigegebenes Konto auf derselben Nextcloud. Die freigegebenen Konten teilen sich einen gemeinsamen Korbiva-Bestand.

## Auf dem Handy starten

1. Ladet die signierte Datei **korbiva.apk** von GitHub herunter und installiert sie. [Korbiva 1.0.0](https://github.com/Bhomas86/Korbiva/releases/tag/android-1.0.0)
2. Öffnet Korbiva, gebt die HTTPS-Adresse eurer Nextcloud ein und wählt **Mit Nextcloud anmelden**. Bestätigt die Anmeldung im Browser und kehrt zur App zurück.
3. Öffnet die **Allgemeine Liste** und fügt euren ersten Artikel hinzu.

## Einrichtung für Nextcloud-Admins

Die Server-App wird aus dem Quellcode installiert. Für das Beispiel gilt die Standardinstallation unter `/var/www/nextcloud` mit `www-data` als Webserver-Konto. Passt den Pfad und das Konto an eure Installation an.

1. Holt den Quellcode des Android-1.0.0-Releases. Dieser Stand enthält die passende Server-App. [Quellstand auf GitHub](https://github.com/Bhomas86/Korbiva/tree/android-1.0.0/nextcloud/korbiva)
2. Kopiert bei einer **Neuinstallation** das App-Verzeichnis aus dem ausgepackten Quellcode und aktiviert die App mit `occ`.

   ```bash
   (
     set -e
     app=/var/www/nextcloud/apps/korbiva
     sudo mkdir -m 0755 -- "$app"
     sudo cp -R -- nextcloud/korbiva/. "$app/"
     sudo chown -R root:root -- "$app"
     sudo -u www-data php /var/www/nextcloud/occ app:enable korbiva
   )
   ```

3. Öffnet in Nextcloud **Verwaltungseinstellungen → Korbiva**. Wählt **Korbiva-Gruppe einrichten** und fügt die gewünschten Nextcloud-Konten hinzu.
4. Wählt **Leere Liste einrichten**. Danach können sich die freigegebenen Konten auf ihren Android-Geräten anmelden.

Die Android-App verbindet sich über die Korbiva-Schnittstelle mit Nextcloud. Für diese Einrichtung braucht ihr weder einen Syncordner noch einen separaten Worker-Dienst.

## Weiterführende Dokumentation

- [Fachliche Abläufe](docs/ABLAEUFE.md)
- [Designreferenz und interaktive Oberflächenentwürfe](docs/ui-references/README.md)
- [Entwicklung der nativen Nextcloud-Anbindung](docs/KORBIVA-NEXTCLOUD-MIGRATION.md)
- [Historischer WebDAV-Synchronisationsvertrag](docs/SYNC-API-V1.md)
- [Fehler oder Vorschläge melden](https://github.com/Bhomas86/Korbiva/issues)
