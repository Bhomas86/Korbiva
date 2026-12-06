"""Local administrative enrollment loop; no public port, no Android credential."""
import argparse
import grp
import json
import os
import datetime
import re
from pathlib import Path
import signal
import threading
from tools.ap15_native import NativeAdapter
from tools.ap15_provision import Provisioner, ProvisionError
from tools.ap15_enrollment import EnrollmentPump
from worker.partitioned_service import read_config
from worker.partitioned_dav import PartitionedDav
from worker.service import load_password


def confirmed_snapshot(dav,device,uid):
    snapshot=dav.read_state()
    if not isinstance(snapshot,dict) or snapshot.get('schema_version')!=2:return None
    data=snapshot.get('data',{})
    for record in data.get('history',[]):
        if record.get('record_type')=='dataset' and record.get('device_owners',{}).get(device)==uid:
            version=snapshot.get('state_version')
            return version if type(version) is int and version>=0 else None
    return None


def failure_code(error):
    if isinstance(error,ProvisionError) and re.fullmatch(r'[a-z0-9:-]{1,128}',str(error)):
        return str(error)
    return type(error).__name__ if type(error).__name__ in ('PermissionError','FileNotFoundError','TimeoutExpired','JSONDecodeError','KeyError','TypeError','ValueError','OSError') else 'internal-error'


def main(argv=None):
    p=argparse.ArgumentParser(description='Korbiva – lokale automatische Geräteanmeldung')
    p.add_argument('--config',required=True)
    p.add_argument('--journal-directory',required=True)
    p.add_argument('--registry-file',required=True)
    p.add_argument('--worker-group',required=True)
    p.add_argument('--nextcloud-root',default='/var/www/nextcloud')
    p.add_argument('--once',action='store_true')
    p.add_argument('--managed-install',action='store_true')
    a=p.parse_args(argv)
    if os.geteuid()!=0:
        print('Die lokale Geräteverwaltung benötigt administrative Serverrechte.');return 1
    cfg=read_config(a.config,allow_empty_devices=True,managed=a.managed_install)
    group=grp.getgrnam(a.worker_group).gr_gid
    parent=Path(a.registry_file).parent
    if not parent.is_dir() or parent.is_symlink() or parent.stat().st_uid!=0 or parent.stat().st_mode & 0o022:
        raise ProvisionError('private-registry-parent-required')
    nc=cfg['nextcloud'];dav=PartitionedDav(nc['url'],nc['username'],load_password(cfg),mount=nc['mount'])
    provisioner=Provisioner(a.journal_directory,NativeAdapter(a.nextcloud_root))
    setup=json.loads((Path(a.journal_directory)/'provision.json').read_text())
    if setup['target']['mount']!=nc['mount'] or setup['target']['worker']!=nc['username']:
        raise ProvisionError('configuration-journal-mismatch')
    pump=EnrollmentPump(provisioner,a.registry_file,lambda d,u:confirmed_snapshot(dav,d,u),registry_gid=group)
    stop=threading.Event()
    signal.signal(signal.SIGTERM,lambda *_:stop.set());signal.signal(signal.SIGINT,lambda *_:stop.set())
    retry = 5
    while not stop.is_set():
        delay = 5
        try:
            count=pump.cycle()
            if count:print('Geräteanmeldung: bestätigter Stand verfügbar.',flush=True)
            retry = 5
        except Exception as error:
            # Registry freshness expires if native verification no longer works.
            pump.completed.clear()
            print(f'Geräteanmeldung unterbrochen. Prüfgrund: {failure_code(error)} · {datetime.datetime.now(datetime.timezone.utc).isoformat()}',flush=True)
            if a.once:return 1
            delay = retry
            retry = min(60, retry * 2)
        if a.once:return 0
        stop.wait(delay)
    return 0


if __name__=='__main__':
    try:raise SystemExit(main())
    except Exception:
        print('Die lokale Geräteanmeldung konnte nicht gestartet werden. Konfiguration, Dienstkonto und Zugriffsrechte prüfen.',flush=True)
        raise SystemExit(1)
