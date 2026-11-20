"""Interactive groupfolder bootstrap. Does not install/start the worker service."""
import argparse
import getpass
from pathlib import Path
from tools.ap15_native import NativeAdapter
from tools.ap15_preflight import identifier, authenticate, check_server, SetupError
from tools.ap15_provision import Provisioner, ProvisionError


def setup_message(error):
    messages={
        'nextcloud-config-not-writable':'Nextcloud hat den Start wegen schreibgeschützter Konfiguration abgebrochen. Die lokale Dienstanbindung muss geprüft werden.',
        'native-provisioning-failed':'Die interne Nextcloud-Prüfung ist fehlgeschlagen. Das ist kein nachgewiesener Eingabefehler; bitte die technische Diagnose prüfen.',
        'nextcloud-root-invalid':'Nextcloud wurde im angegebenen Serververzeichnis nicht gefunden.',
        'group-not-found':'Die Nextcloud-Gruppe wurde nicht gefunden. Bitte den genauen Gruppennamen prüfen.',
        'worker-not-found':'Der Worker-Benutzername wurde nicht gefunden.',
        'worker-disabled':'Das Worker-Konto ist deaktiviert.',
        'admin-not-found':'Der Administrator-Benutzername wurde nicht gefunden.',
        'admin-disabled':'Das Administratorkonto ist deaktiviert.',
        'admin-not-authorized':'Das angegebene Konto besitzt keine Administratorrechte.',
        'unowned-existing-folder':'Ein gleichnamiger Ordner existiert bereits und gehört nicht zu dieser Einrichtung. Bitte einen anderen Namen wählen.',
        'unsupported-nextcloud-version':'Diese Nextcloud-Version wird noch nicht unterstützt.',
        'unsupported-groupfolders-version':'Diese Team-Folders-Version wird noch nicht unterstützt.',
        'accounts-not-authorized':'Gruppe oder Konten fehlen, sind deaktiviert oder besitzen nicht die erforderlichen Rechte.',
        'journal-target-mismatch':'Das Einrichtungsjournal gehört zu einer anderen Zuordnung. Bitte das passende Journal verwenden.',
        'worker-permissions-not-confirmed':'Die Worker-Rechte konnten nicht unabhängig bestätigt werden.',
        'member-permissions-not-confirmed':'Die Leserechte der Gruppenmitglieder konnten nicht bestätigt werden.'}
    return str(error) if isinstance(error,SetupError) else messages.get(str(error),'Bitte Konten, Zielordner, Verwaltungszugriff und den privaten Einrichtungsstand prüfen.')


def main(argv=None):
    p=argparse.ArgumentParser(description='Korbiva – gemeinsame Ordnerstruktur einrichten')
    p.add_argument('--preview',action='store_true',help='Nur lesend prüfen; keine Ordner oder Rechte ändern')
    p.add_argument('--nextcloud-root',default='/var/www/nextcloud')
    p.add_argument('--journal-directory',required=True)
    args=p.parse_args(argv)
    print('Korbiva – Ordner einrichten\nVor Änderungen werden Konten, Gruppe und Anmeldung geprüft.')
    try:
        base=check_server(input('Nextcloud-Adresse (https://…): ').strip())
        print('✓ Nextcloud-Webadresse erreichbar')
        target={k:identifier(input(label)) for k,label in (
            ('group','Nextcloud-Gruppe: '),('worker','Worker-Benutzername: '),
            ('admin','Administrator-Benutzername: '),('mount','Name des gemeinsamen Ordners: '))}
        adapter=NativeAdapter(args.nextcloud_root)
        provisioner=Provisioner(args.journal_directory,adapter)
        provisioner.setup(target,apply=False)
        print('✓ Nextcloud-Version, Gruppe und Konten geprüft')
        password=getpass.getpass('App-Passwort des Workers (verdeckt): ')
        authenticate(base,target['worker'],password)
        del password
        print('✓ Anmeldung als Worker erfolgreich\n\nVorgesehene Einrichtung:')
        for key,label in [('group','Gruppe'),('worker','Worker'),('admin','Administrator'),('mount','Gemeinsamer Ordner')]:
            print(f'  {label}: {target[key]}')
        print('Der gemeinsame Ordner und die Unterordner erhalten eingeschränkte Rechte.\nDer Worker-Dienst wird hier noch nicht installiert oder gestartet.')
        if args.preview:
            print('Vorschau beendet. Es wurden keine Änderungen vorgenommen.');return 0
        if input('Ordnerstruktur jetzt einrichten? [ja/NEIN]: ').strip().lower()!='ja':
            print('Abgebrochen. Keine Änderungen vorgenommen.');return 0
        directory=Path(args.journal_directory)
        if not directory.exists(): directory.mkdir(mode=0o700,parents=False)
        result=provisioner.setup(target,apply=True)
        print('✓ Gemeinsamer Ordner und Unterordner eingerichtet\n✓ Rechte unabhängig nachgeprüft')
        print('Die Geräteanmeldung und Dienstinstallation sind separate, noch folgende Schritte.')
        return 0
    except (SetupError,ProvisionError,ValueError,OSError,RuntimeError) as error:
        print('Einrichtung nicht abgeschlossen. Vorhandene Daten bleiben erhalten.')
        print(setup_message(error))
        return 1
    except (KeyboardInterrupt,EOFError):
        print('\nAbgebrochen. Eine bereits begonnene Einrichtung kann mit demselben Journal fortgesetzt werden.')
        return 130


if __name__=='__main__': raise SystemExit(main())
