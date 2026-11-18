"""Interactive read-only account/password check; performs no installation."""
import argparse
import getpass
import json
from pathlib import Path
import subprocess
import urllib.request
from worker.webdav import NextcloudDav, NoRedirect


class SetupError(Exception):
    pass


def identifier(value):
    if not isinstance(value, str) or not value or value != value.strip() or len(value) > 512 or any(ord(c) < 32 or ord(c) == 127 for c in value):
        raise SetupError("Bitte eine gültige, exakt geschriebene Kennung eingeben.")
    return value


def check_accounts(result):
    required = ('group_exists','worker_exists','worker_enabled','admin_exists','admin_enabled','admin_authorized')
    if not isinstance(result, dict) or set(result) != set(required) or any(type(result[k]) is not bool for k in required):
        raise SetupError("Die Kontoprüfung lieferte kein gültiges Ergebnis.")
    messages = ('Gruppe nicht gefunden.', 'Worker-Benutzer nicht gefunden.', 'Worker-Benutzer ist deaktiviert.',
                'Administrator nicht gefunden.', 'Administrator ist deaktiviert.', 'Das Konto besitzt keine Administratorrechte.')
    for key, message in zip(required, messages):
        if not result[key]:
            raise SetupError(message + ' Bitte die Eingabe beziehungsweise die Rechte prüfen.')


def authenticate(base, uid, password):
    # Reuse established HTTPS origin and credential validation; no DAV request.
    try:
        dav = NextcloudDav(base, uid, password, 'AP15-Test')
        request = urllib.request.Request(dav.base + '/ocs/v2.php/cloud/user?format=json', headers={
            'Authorization': dav.authorization, 'OCS-APIRequest': 'true', 'Accept': 'application/json'})
        with urllib.request.build_opener(NoRedirect()).open(request, timeout=20) as response:
            raw = response.read(16385)
            if response.status != 200 or len(raw) > 16384:
                raise ValueError()
        obj = json.loads(raw)['ocs']
        if obj['meta']['statuscode'] not in (100, 200) or obj['data']['id'] != uid:
            raise ValueError()
    except Exception:
        raise SetupError('Die Anmeldung als Worker ist fehlgeschlagen. Konto, App-Passwort und Verbindung prüfen.') from None


def main(argv=None):
    p = argparse.ArgumentParser(description='Korbiva: Gruppe und Konten vor der Installation prüfen (nur lesend)')
    p.add_argument('--nextcloud-root', default='/var/www/nextcloud')
    args = p.parse_args(argv)
    print('Korbiva – Prüfung vor der Einrichtung\nEs werden noch keine Ordner, Rechte oder Dienste geändert.')
    try:
        base = input('Nextcloud-Adresse (https://…): ').strip()
        group = identifier(input('Nextcloud-Gruppe: '))
        worker = identifier(input('Worker-Benutzerkennung: '))
        admin = identifier(input('Administrator-Benutzerkennung: '))
        root = str(Path(args.nextcloud_root).resolve(strict=True))
        request = dict(root=root, group=group, worker=worker, admin=admin)
        helper = Path(__file__).with_name('ap15_accounts.php').resolve()
        result = subprocess.run(['sudo','-u','www-data','/usr/bin/php','-r',helper.read_text().removeprefix('<?php')],
            input=json.dumps(request), text=True, capture_output=True, timeout=60)
        if result.returncode or len(result.stdout) > 4096:
            raise SetupError('Die lokale Nextcloud-Prüfung konnte nicht ausgeführt werden. Pfad und Verwaltungszugriff prüfen.')
        check_accounts(json.loads(result.stdout))
        print('✓ Gruppe gefunden\n✓ Worker-Konto vorhanden und aktiv\n✓ Administratorkonto und Berechtigung geprüft')
        password = getpass.getpass('App-Passwort des Workers (verdeckt): ')
        authenticate(base, worker, password)
        print('✓ Anmeldung als Worker erfolgreich')
        print(f'\nGeprüfte Zuordnung:\n  Gruppe: {group}\n  Worker: {worker}\n  Administrator: {admin}')
        print('\nPrüfung abgeschlossen. Es wurden keine Änderungen vorgenommen.')
        return 0
    except (SetupError, ValueError, OSError, subprocess.SubprocessError) as error:
        message = str(error) if isinstance(error, SetupError) else 'Prüfung nicht abgeschlossen. Eingaben, Serverpfad und Verbindung prüfen.'
        print(message)
        return 1
    except (EOFError, KeyboardInterrupt):
        print('\nPrüfung abgebrochen. Keine Änderungen vorgenommen.')
        return 130


if __name__ == '__main__':
    raise SystemExit(main())
