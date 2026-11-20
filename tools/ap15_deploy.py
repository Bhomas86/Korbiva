"""Explicit local install/update of the two AP15 services. No remote shell or fetch.

Execute a reviewed checkout as root. Only immutable Git commit contents become
service code; runtime state is separate and never replaced during updates.
"""
import argparse
import datetime
import getpass
import grp
import io
import json
import os
from pathlib import Path
import pwd
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import time
from tools.ap15_native import NativeAdapter
from tools.ap15_preflight import check_server, identifier, authenticate, SetupError
from tools.ap15_provision import ProvisionError
from tools.ap15_setup import setup_message
from tools.ap15_provision import Provisioner
from worker.partitioned_service import read_config

USER = 'korbiva-ap15'
UNITS = ('korbiva-ap15-enrollment.service', 'korbiva-ap15-worker.service')
COMPATIBILITY = {'schema': 1, 'storage_contract': 1, 'wire_version': 2}


class DeployError(RuntimeError): pass


def command(args, *, data=None):
    result = subprocess.run(args, input=data, capture_output=True, timeout=120)
    if result.returncode:
        raise DeployError('Serverbefehl fehlgeschlagen: ' + Path(args[0]).name)
    return result.stdout


def safe_path(value):
    """systemd substitutes are unquoted; reject whitespace, percent expansions etc."""
    p = Path(value)
    if not p.is_absolute() or not re.fullmatch(r'/[A-Za-z0-9_./-]+', str(p)) or '..' in p.parts:
        raise DeployError('Serverpfad enthält nicht unterstützte Zeichen.')
    for part in [p, *p.parents]:
        if part.is_symlink(): raise DeployError('Unerwarteter symbolischer Serverpfad.')
    return p


def directory(path, uid=0, gid=0, mode=0o750):
    path = safe_path(str(path))
    if path.exists() and (not path.is_dir() or path.stat().st_uid != uid):
        raise DeployError('Vorhandenes Serververzeichnis gehört nicht zu dieser Einrichtung.')
    path.mkdir(mode=mode, parents=True, exist_ok=True)
    os.chown(path, uid, gid); os.chmod(path, mode)


def write(path, raw, gid=0, mode=0o640):
    if path.is_symlink(): raise DeployError('Symbolische Zieldatei nicht erlaubt.')
    fd, name = tempfile.mkstemp(prefix='.ap15-', dir=path.parent)
    try:
        with os.fdopen(fd, 'wb') as out:
            os.fchown(out.fileno(), 0, gid); os.fchmod(out.fileno(), mode)
            out.write(raw if isinstance(raw, bytes) else raw.encode());out.flush();os.fsync(out.fileno())
        os.replace(name, path)
    finally:
        if os.path.exists(name): os.unlink(name)


def source_archive(source, revision):
    if not re.fullmatch('[0-9a-f]{40}', revision): raise DeployError('Eine vollständige Git-Commit-ID ist erforderlich.')
    git = ['git', '-c', 'safe.directory=' + str(source), '-C', str(source)]
    actual = command(git + ['rev-parse', '--verify', revision + '^{commit}']).decode().strip()
    if actual != revision: raise DeployError('Git-Commit konnte nicht eindeutig geprüft werden.')
    # Do not package a working directory, hooks, credentials, caches or submodules.
    raw = command(git + ['archive', '--format=tar', revision, 'worker', 'tools', 'deploy/ap15'])
    files = {}
    with tarfile.open(fileobj=io.BytesIO(raw)) as archive:
        for entry in archive:
            parts = Path(entry.name).parts
            if entry.isdir(): continue
            if not entry.isfile() or entry.size > 2*1024*1024 or '..' in parts or entry.name.startswith('/'):
                raise DeployError('Nicht unterstützter Eintrag im Git-Release.')
            if entry.name.endswith(('.py', '.php', '.json', '.in')):
                files[entry.name] = archive.extractfile(entry).read()
    if json.loads(files.get('worker/deployment.json', b'null')) != COMPATIBILITY:
        raise DeployError('Release benötigt eine getrennte Datenmigration; Update abgebrochen.')
    for required in ('worker/managed_runner.py','tools/ap15_enrollment_service.py', 'deploy/ap15/korbiva-ap15-worker.service.in','deploy/ap15/korbiva-ap15-enrollment.service.in'):
        if required not in files: raise DeployError('Release ist unvollständig.')
    return files


def prepare_release(root, revision, files):
    destination = root/'releases'/revision
    if destination.exists():
        for name, raw in files.items():
            p = safe_path(str(destination/name))
            if not p.is_file() or p.stat().st_uid != 0 or p.read_bytes() != raw:
                raise DeployError('Vorhandenes Release wurde verändert.')
        return destination
    staging = Path(tempfile.mkdtemp(prefix='.release-', dir=root/'releases'))
    try:
        for name, raw in files.items():
            out = staging/name;out.parent.mkdir(parents=True, exist_ok=True);out.write_bytes(raw);out.chmod(0o644)
        for folder in [staging, *(p for p in staging.rglob('*') if p.is_dir())]: folder.chmod(0o755)
        command(['/usr/bin/python3','-B','-c',
                 'import pathlib,sys; root=pathlib.Path(sys.argv[1]); [compile(p.read_bytes(),str(p),"exec") for p in root.rglob("*.py")]',str(staging)])
        os.rename(staging, destination)
    finally:
        if staging.exists(): shutil.rmtree(staging)
    return destination


def render(raw, values):
    text = raw.decode()
    for key, value in values.items():
        if not re.fullmatch(r'[A-Za-z0-9_./-]+', str(value)) or '..' in Path(str(value)).parts:
            raise DeployError('Ungültiger Dienstparameter.')
        text = text.replace('@'+key+'@', str(value))
    if re.search('@[A-Z_]+@', text): raise DeployError('Unvollständige Dienstvorlage.')
    return text


def switch(root, release):
    link = root/'.next'
    if link.exists() or link.is_symlink(): link.unlink()
    link.symlink_to(release);os.replace(link, root/'current')


def systemctl(*args): return command(['/usr/bin/systemctl', *args])


def wait_ready(state, version, started, timeout=120):
    end = time.monotonic()+timeout
    while time.monotonic() < end:
        try:
            systemctl('is-active', '--quiet', *UNITS)
            value=json.loads((state/'maintenance.json').read_text())
            at=datetime.datetime.fromisoformat(value['last_cycle_at']).timestamp()
            if value.get('status')=='running' and value.get('version')==version and at>=started:return
        except (OSError,ValueError,KeyError,TypeError,DeployError): pass
        time.sleep(1)
    raise DeployError('Dienste gestartet, aber noch kein bestätigter Workerzyklus. Wartungsstatus prüfen.')


def copy_journal(source, destination):
    if source.is_symlink(): raise DeployError('Einrichtungsjournal darf kein Symlink sein.')
    setup=json.loads((source/'provision.json').read_text())
    if setup.get('steps',{}).get('verify') is not True: raise DeployError('Ordnerrechte wurden noch nicht bestätigt.')
    for file in source.iterdir():
        if file.name in ('provision.json',) or re.fullmatch('device-[0-9a-f]{32}.json',file.name):
            if file.is_symlink() or not file.is_file() or file.stat().st_size>16384:
                raise DeployError('Einrichtungsjournal ist ungültig.')
            target=destination/file.name
            if target.exists() and target.read_bytes()!=file.read_bytes(): raise DeployError('Abweichender vorhandener Einrichtungsstand.')
            write(target,file.read_bytes(),mode=0o600)
    return setup


def install(args, files):
    base = check_server(input('Nextcloud-Adresse (https://…): ').strip())
    print('✓ Nextcloud-Webadresse erreichbar')
    target={key:identifier(input(label)) for key,label in (
        ('group','Nextcloud-Gruppe: '),('worker','Worker-Benutzername: '),
        ('admin','Administrator-Benutzername: '),('mount','Name des gemeinsamen Ordners: '))}
    # Match actual DAV segment limits before creating any cloud directory.
    if any(not re.fullmatch('[A-Za-z0-9_.-]{1,64}',target[k]) or target[k] in ('.','..') for k in ('worker','mount')):
        raise DeployError('Workername und Ordnername benötigen 1–64 Buchstaben/Ziffern oder . _ - ohne Leerzeichen.')
    api=NativeAdapter(args.nextcloud_root)
    api('accounts',target)
    info=api('installation_info',target);data=safe_path(info['data_directory'])
    print('✓ Nextcloud-Version, Gruppe und Konten geprüft')
    password=getpass.getpass('App-Passwort des Workers (verdeckt): ')
    authenticate(base,target['worker'],password)
    from worker.service import _decode_password
    _decode_password(password.encode())
    print('✓ Anmeldung als Worker erfolgreich')
    if (args.etc/'install.json').exists(): raise DeployError('Installation besteht bereits. Bitte den Updatebefehl verwenden.')
    for unit in UNITS:
        if (args.units/unit).exists(): raise DeployError('Ein gleichnamiger Dienst besteht bereits. Keine Übernahme durchgeführt.')
    print(f'Einrichtung: Gruppe {target["group"]}, Worker {target["worker"]}, Ordner {target["mount"]}.')
    print('Zwei lokale Dienste werden installiert und beim Serverstart gestartet. Andere Dienste bleiben unverändert.')
    if input('Installation jetzt ausführen? [ja/NEIN]: ').strip().lower()!='ja':return
    try:
        account=pwd.getpwnam(USER)
    except KeyError:
        command(['/usr/sbin/useradd','--system','--user-group','--home-dir',str(args.state),'--no-create-home','--shell','/usr/sbin/nologin',USER])
        account=pwd.getpwnam(USER)
    if account.pw_uid==0 or account.pw_shell not in ('/usr/sbin/nologin','/bin/false') or account.pw_dir!=str(args.state):
        raise DeployError('Vorhandenes Linux-Dienstkonto passt nicht zur Einrichtung.')
    group=grp.getgrgid(account.pw_gid)
    if group.gr_name!=USER or group.gr_mem:raise DeployError('Dienstgruppe ist nicht ausschließlich dem Worker zugeordnet.')
    for path,uid,gid,mode in ((args.root,0,0,0o755),(args.root/'releases',0,0,0o755),(args.etc,0,account.pw_gid,0o750),(args.state,account.pw_uid,account.pw_gid,0o700),(args.admin,0,0,0o700),(args.registry,0,account.pw_gid,0o750)):
        directory(path,uid,gid,mode)
    journal=args.admin/'provision';directory(journal,mode=0o700)
    if args.journal_directory:
        copied=copy_journal(Path(args.journal_directory),journal)
        if copied['target']!=target: raise DeployError('Einrichtungsjournal gehört zu anderen Konten oder Ordnern.')
    provisioner=Provisioner(journal,api);provisioner.setup(target,apply=True)
    print('✓ Ordner und Rechte unabhängig geprüft')
    if (args.state/'worker.sqlite3').exists():
        raise DeployError('Lokale Datenbank besteht bereits, aber ohne abgeschlossenen Installationsstand. Keine automatische Übernahme.')
    from worker.partitioned_dav import PartitionedDav
    dav=PartitionedDav(base,target['worker'],password,mount=target['mount'])
    if dav.read_state() is not None:
        raise DeployError('Der Ordner enthält schon einen Datenbestand. Keine leere Datenbank darüber veröffentlichen; getrennte Übernahme erforderlich.')
    release=prepare_release(args.root,args.revision,files)
    config='[nextcloud]\nurl = '+json.dumps(base)+'\nusername = '+json.dumps(target['worker'])+'\nmount = '+json.dumps(target['mount'])+'\npassword_file = '+json.dumps(str(args.etc/'nextcloud-password'))+'\n\n[worker]\ndatabase = '+json.dumps(str(args.state/'worker.sqlite3'))+'\npoll_seconds = 1\ndevices = []\n\n[safety]\ntest_only = false\nallow_writes = true\n'
    write(args.etc/'worker.toml',config,gid=account.pw_gid)
    write(args.etc/'nextcloud-password',password,mode=0o600);del password
    read_config(args.etc/'worker.toml',allow_empty_devices=True,managed=True)
    values=dict(RELEASE_DIR=release,CONFIG_FILE=args.etc/'worker.toml',STATE_DIR=args.state,VERSION=args.revision,JOURNAL_DIR=journal,REGISTRY_DIR=args.registry,REGISTRY_FILE=args.registry/'devices.json',SERVICE_USER=USER,SERVICE_GROUP=USER,NEXTCLOUD_ROOT=args.nextcloud_root,NEXTCLOUD_DATA_DIR=data,PASSWORD_FILE=args.etc/'nextcloud-password')
    manifest=dict(schema=1,revision=args.revision,compatibility=COMPATIBILITY,values={k:str(v) for k,v in values.items()},phase='prepared')
    write(args.etc/'install.json',json.dumps(manifest),mode=0o600)
    activate(args, manifest)


def protected_file(path):
    return not path.is_symlink() and path.is_file() and path.stat().st_uid==0 and not path.stat().st_mode & 0o077 and path.stat().st_size<=16384


def installation(args):
    path=args.etc/'install.json'
    if not protected_file(path):
        raise DeployError('Geschützter Installationsstand fehlt.')
    manifest=json.loads(path.read_text())
    if manifest.get('schema')!=1 or manifest.get('compatibility')!=COMPATIBILITY or not re.fullmatch('[0-9a-f]{40}',manifest.get('revision','')):
        raise DeployError('Datenvertrag benötigt eine getrennte Migration.')
    return manifest


def activate(args, manifest, previous=None):
    values=manifest['values'];revision=manifest['revision']
    release=args.root/'releases'/revision
    if str(release)!=values['RELEASE_DIR']:raise DeployError('Releasepfad stimmt nicht mit der Installation überein.')
    for unit in UNITS:
        expected=render((release/'deploy/ap15'/(unit+'.in')).read_bytes(),values)
        current=args.units/unit
        allowed={expected}
        if previous is not None:
            oldrelease=args.root/'releases'/previous['revision']
            allowed.add(render((oldrelease/'deploy/ap15'/(unit+'.in')).read_bytes(),previous['values']))
        if current.is_symlink() or current.exists() and current.read_text() not in allowed:
            raise DeployError('Abweichende Dienstdatei; keine automatische Übernahme.')
        write(current,expected,mode=0o644)
    switch(args.root,release)
    systemctl('daemon-reload');systemctl('enable',*UNITS);systemctl('reset-failed',*UNITS)
    started=time.time();systemctl('start',UNITS[0])
    deadline=time.monotonic()+90
    while not (args.registry/'devices.json').is_file():
        if time.monotonic()>deadline: raise DeployError('Geräteverwaltung hat noch keine Freigabedatei angelegt.')
        time.sleep(1)
    systemctl('start',UNITS[1]);wait_ready(args.state,revision,started)
    manifest['phase']='active';write(args.etc/'install.json',json.dumps(manifest),mode=0o600)
    print('✓ Dienste aktiv, erster Workerzyklus bestätigt. Pause: eine Sekunde.')


def resume(args, files):
    manifest=installation(args)
    if (args.etc/'repair-pending.json').exists():return repair(args,files)
    if manifest['revision']!=args.revision:raise DeployError('Wiederaufnahme benötigt dieselbe Commit-ID.')
    prepare_release(args.root,args.revision,files)
    print('Vorhandene Installation fortsetzen; Kennwort und Daten werden erhalten.')
    if input('Dienste jetzt fortsetzen? [ja/NEIN]: ').strip().lower()=='ja':
        if (args.etc/'update-pending.json').exists():restore_update(args)
        else:activate(args,manifest)


def repair(args, files):
    """Replace code of an interrupted initial install, preserving its exact target."""
    current=installation(args)
    if (args.etc/'update-pending.json').exists():raise DeployError('Unterbrochenes reguläres Update zuerst mit resume klären.')
    journal=args.etc/'repair-pending.json'
    if journal.exists() or journal.is_symlink():
        if not protected_file(journal):raise DeployError('Reparaturjournal ist nicht administrativ geschützt.')
        previous=json.loads(journal.read_text())
        if previous.get('compatibility')!=COMPATIBILITY or previous.get('phase')!='prepared' or not re.fullmatch('[0-9a-f]{40}',previous.get('revision','')):
            raise DeployError('Reparaturjournal passt nicht zu einer vorbereiteten Installation.')
    else:
        if current.get('phase')!='prepared':raise DeployError('Aktive Installation bitte mit update aktualisieren.')
        previous=current
    stable=lambda v:{k:value for k,value in v.items() if k not in ('RELEASE_DIR','VERSION')}
    if stable(current['values'])!=stable(previous['values']):raise DeployError('Reparatur darf keine Ziele, Konten oder Datenpfade ändern.')
    if journal.exists() and current['revision'] not in (previous['revision'],args.revision):
        raise DeployError('Begonnene Reparatur mit derselben Zielrevision fortsetzen.')
    release=prepare_release(args.root,args.revision,files)
    for unit in UNITS:
        path=args.units/unit
        old=(args.root/'releases'/previous['revision']/'deploy/ap15'/(unit+'.in')).read_bytes()
        newvalues={**current['values'],'VERSION':args.revision,'RELEASE_DIR':str(release)}
        allowed={render(old,previous['values']),render(files['deploy/ap15/'+unit+'.in'],newvalues)}
        if path.is_symlink() or path.exists() and path.read_text() not in allowed:
            raise DeployError('Veränderten Dienst nicht automatisch reparieren.')
    print('Vorbereitete Dienstinstallation mit korrigiertem Code fortsetzen. Ordner, Rechte, Kennwort und Daten bleiben erhalten.')
    if input('Reparatur jetzt ausführen? [ja/NEIN]: ').strip().lower()!='ja':return
    if not journal.exists():write(journal,json.dumps(previous),mode=0o600)
    systemctl('stop',UNITS[1],UNITS[0])
    newmanifest={**current,'revision':args.revision,'phase':'prepared','values':newvalues}
    write(args.etc/'install.json',json.dumps(newmanifest),mode=0o600)
    activate(args,newmanifest,previous=previous)
    journal.unlink()


def update(args, files):
    manifest=installation(args);path=args.etc/'install.json'
    if (args.etc/'repair-pending.json').exists():raise DeployError('Begonnene Reparatur zuerst mit repair fortsetzen.')
    if (args.etc/'update-pending.json').exists():raise DeployError('Unterbrochenes Update zuerst mit resume klären.')
    if manifest.get('phase')!='active':raise DeployError('Zuerst die unvollständige Installation mit resume fortsetzen.')
    old=manifest['revision'];values=manifest['values']
    if old==args.revision:print('Diese Version ist bereits installiert.');return
    for unit in UNITS:
        current=args.units/unit
        expected=render((args.root/'releases'/old/'deploy/ap15'/ (unit+'.in')).read_bytes(),values)
        if current.is_symlink() or current.read_text()!=expected: raise DeployError('Dienstdatei wurde verändert. Update nicht automatisch übernommen.')
    release=prepare_release(args.root,args.revision,files)
    print(f'Workerupdate {old[:12]} → {args.revision[:12]}. Konfiguration, Kennwort und Daten bleiben erhalten.')
    if input('Update jetzt ausführen? [ja/NEIN]: ').strip().lower()!='ja':return
    write(args.etc/'update-pending.json',json.dumps(manifest),mode=0o600)
    try:
        systemctl('stop',UNITS[1],UNITS[0])
        values={**values,'RELEASE_DIR':str(release),'VERSION':args.revision}
        for unit in UNITS:write(args.units/unit,render(files['deploy/ap15/'+unit+'.in'],values),mode=0o644)
        switch(args.root,release);systemctl('daemon-reload')
        started=time.time();systemctl('reset-failed',*UNITS);systemctl('start',UNITS[0]);systemctl('start',UNITS[1])
        wait_ready(args.state,args.revision,started)
        manifest.update(revision=args.revision,values=values);write(path,json.dumps(manifest),mode=0o600)
        (args.etc/'update-pending.json').unlink()
        print('✓ Aktualisierung und erster Workerzyklus bestätigt.')
    except Exception:
        restore_update(args)
        raise DeployError('Update nicht bestätigt; vorheriger kompatibler Code wieder gestartet und geprüft. Daten wurden nicht zurückgesetzt.') from None


def restore_update(args):
    pending=args.etc/'update-pending.json'
    if not protected_file(pending):
        raise DeployError('Updatejournal ist nicht administrativ geschützt.')
    old=json.loads(pending.read_text())
    if old.get('compatibility')!=COMPATIBILITY:raise DeployError('Keine automatische Rückkehr über eine Datenmigration hinweg.')
    revision=old['revision'];previous=old['values']
    if not re.fullmatch('[0-9a-f]{40}',revision):raise DeployError('Ungültiger vorheriger Release.')
    systemctl('stop',UNITS[1],UNITS[0])
    for unit in UNITS:
        write(args.units/unit,render((args.root/'releases'/revision/'deploy/ap15'/(unit+'.in')).read_bytes(),previous),mode=0o644)
    switch(args.root,args.root/'releases'/revision);systemctl('daemon-reload');systemctl('reset-failed',*UNITS)
    started=time.time();systemctl('start',UNITS[0]);systemctl('start',UNITS[1])
    wait_ready(args.state,revision,started)
    write(args.etc/'install.json',json.dumps(old),mode=0o600);pending.unlink()


def main(argv=None):
    p=argparse.ArgumentParser(description='Korbiva – lokale Dienstinstallation und kontrolliertes Update')
    p.add_argument('action',choices=('install','resume','repair','update'))
    p.add_argument('--source',type=Path,default=Path.cwd())
    p.add_argument('--revision',required=True,help='Vollständige geprüfte Git-Commit-ID')
    p.add_argument('--nextcloud-root',default='/var/www/nextcloud')
    p.add_argument('--journal-directory',help='Vorhandenes, passendes Ordnerjournal übernehmen')
    args=p.parse_args(argv)
    try:
        if os.geteuid()!=0:raise DeployError('Bitte das Installationsskript mit sudo starten.')
        if sys.version_info<(3,11):raise DeployError('Python 3.11 oder neuer ist erforderlich.')
        if not Path('/run/systemd/system').is_dir():raise DeployError('Dieser Server benötigt systemd.')
        systemd=command(['/usr/bin/systemctl','--version']).decode().split()
        if len(systemd)<2 or not systemd[1].isdigit() or int(systemd[1])<247:
            raise DeployError('systemd 247 oder neuer für geschützte Dienst-Credentials erforderlich.')
        args.nextcloud_root=str(safe_path(args.nextcloud_root))
        args.root=Path('/opt/korbiva-ap15');args.etc=Path('/etc/korbiva-ap15');args.state=Path('/var/lib/korbiva-ap15');args.admin=Path('/var/lib/korbiva-ap15-admin');args.registry=Path('/var/lib/korbiva-ap15-registry');args.units=Path('/etc/systemd/system')
        for path in (args.root,args.etc,args.state,args.admin,args.registry,args.units):safe_path(str(path))
        # A root-owned global lock prevents two installers/updaters from racing.
        import fcntl
        fd=os.open('/run/lock/korbiva-ap15-deploy',os.O_CREAT|os.O_RDWR|os.O_NOFOLLOW,0o600)
        with os.fdopen(fd,'w') as lock:
            if os.fstat(lock.fileno()).st_uid!=0:raise DeployError('Installationssperre gehört nicht dem Administrator.')
            fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
            files=source_archive(args.source,args.revision)
            {'install':install,'resume':resume,'repair':repair,'update':update}[args.action](args,files)
        return 0
    except (Exception,KeyboardInterrupt) as error:
        if isinstance(error,(SetupError,ProvisionError)):print(setup_message(error))
        elif isinstance(error,DeployError):print(str(error))
        else:print('Einrichtung unterbrochen. Geschützten Installationsstand und Wartungsstatus prüfen; keine fremden Dienste wurden bereinigt.')
        return 1


if __name__=='__main__':raise SystemExit(main())
