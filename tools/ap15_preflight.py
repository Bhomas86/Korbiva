"""Interactive read-only account/password check; performs no installation."""
import argparse
import getpass
import json
from pathlib import Path
import subprocess
import urllib.request
import urllib.error
import urllib.parse
import ssl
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


def validate_address(base):
    try:
        uri=urllib.parse.urlsplit(base)
        if uri.scheme.lower()=='http':
            raise SetupError('HTTP ist nicht erlaubt. Bitte die Webadresse mit https:// eingeben.')
        if uri.scheme!='https' or not uri.hostname or uri.username is not None or uri.password is not None or uri.query or uri.fragment or uri.path not in ('','/') or any(ord(c)<33 for c in base):
            raise ValueError()
        uri.port
    except SetupError:
        raise
    except ValueError:
        raise SetupError('Ungültige Webadresse. Bitte die HTTPS-Adresse von Nextcloud ohne Pfad oder Zugangsdaten eingeben.') from None
    return base.rstrip('/')


def connection_error(error):
    reason=getattr(error,'reason',error)
    if isinstance(reason,ssl.SSLCertVerificationError):
        return 'Das HTTPS-Zertifikat konnte nicht bestätigt werden. Bitte Zertifikat und Serveradresse prüfen.'
    if isinstance(reason,TimeoutError):
        return 'Die Webadresse antwortet nicht rechtzeitig. Bitte Verbindung und Server prüfen.'
    return 'Die Webadresse ist nicht erreichbar. Bitte Serveradresse, Netzwerk und Namensauflösung prüfen.'


def check_server(base):
    base=validate_address(base)
    try:
        with urllib.request.build_opener(NoRedirect()).open(base+'/status.php',timeout=20) as response:
            raw=response.read(16385)
            if response.status!=200 or len(raw)>16384: raise ValueError()
        status=json.loads(raw)
        if not isinstance(status,dict) or type(status.get('installed')) is not bool: raise ValueError()
        if not status['installed']: raise SetupError('Nextcloud ist auf dieser Webadresse noch nicht eingerichtet.')
        if status.get('maintenance') is True: raise SetupError('Nextcloud befindet sich im Wartungsmodus. Bitte später erneut versuchen.')
        if status.get('needsDbUpgrade') is True: raise SetupError('Nextcloud benötigt zuerst ein Datenbankupgrade.')
    except urllib.error.HTTPError as error:
        if 300<=error.code<400:
            raise SetupError('Die Webadresse leitet weiter. Bitte die endgültige HTTPS-Adresse eingeben.') from None
        raise SetupError('Die Nextcloud-Statusseite ist nicht verfügbar. Bitte Webadresse und Server prüfen.') from None
    except (urllib.error.URLError,OSError) as error:
        raise SetupError(connection_error(error)) from None
    except (ValueError,KeyError,TypeError):
        raise SetupError('Unter dieser Webadresse wurde keine gültige Nextcloud-Statusseite gefunden.') from None
    return base


def authenticate(base, uid, password):
    # Reuse established HTTPS origin and credential validation; no DAV request.
    try:
        base=validate_address(base)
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
    except SetupError:
        raise
    except urllib.error.HTTPError as error:
        if error.code in (401,403):
            raise SetupError('Die Worker-Anmeldung wurde abgewiesen. Bitte Benutzername und App-Passwort prüfen.') from None
        raise SetupError('Die Nextcloud-Anmeldeschnittstelle ist nicht verfügbar. Bitte Webadresse und Server prüfen.') from None
    except (urllib.error.URLError,OSError) as error:
        raise SetupError(connection_error(error)) from None
    except Exception:
        raise SetupError('Die Anmeldung konnte nicht als das angegebene Worker-Konto bestätigt werden.') from None


def main(argv=None):
    p = argparse.ArgumentParser(description='Korbiva: Gruppe und Konten vor der Installation prüfen (nur lesend)')
    p.add_argument('--nextcloud-root', default='/var/www/nextcloud')
    args = p.parse_args(argv)
    print('Korbiva – Prüfung vor der Einrichtung\nEs werden noch keine Ordner, Rechte oder Dienste geändert.')
    try:
        base = check_server(input('Nextcloud-Adresse (https://…): ').strip())
        print('✓ Nextcloud-Webadresse erreichbar')
        group = identifier(input('Nextcloud-Gruppe: '))
        worker = identifier(input('Worker-Benutzername: '))
        admin = identifier(input('Administrator-Benutzername: '))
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
