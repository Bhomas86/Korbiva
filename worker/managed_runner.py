"""Supervised v2 entry point; managed deployment is an explicit protected mode."""
import argparse
import signal
from worker import service
from worker.enrollment_registry import Registry, RegistryUnavailable
from worker.maintenance import Maintenance, Publisher
from worker.partitioned_service import read_config, execute
from worker.webdav import TransientDavError


def main(argv=None):
    p = argparse.ArgumentParser(description="Korbiva-Dienst mit dauerhaftem Fehlerstatus")
    p.add_argument("--config", required=True)
    p.add_argument("--managed-install", action="store_true")
    p.add_argument("--status-file", required=True)
    p.add_argument("--version", required=True)
    p.add_argument("--registry-file")
    p.add_argument("--initialize-empty",action="store_true")
    p.add_argument("--enable-writes", action="store_true")
    args = p.parse_args(argv)
    try:
        status = Maintenance(args.status_file, args.version)
    except Exception:
        print("Wartungsstatus nicht verfügbar. Dateipfad, Rechte und Version prüfen.", flush=True)
        return 1
    publisher = None
    try:
        status.save()
        cfg = read_config(args.config, allow_empty_devices=bool(args.registry_file), managed=args.managed_install)
        if args.managed_install and not args.registry_file:
            raise service.ConfigError("Verwalteter Betrieb benötigt die administrative Geräteregistry")
        from worker.partitioned_dav import PartitionedDav
        nc = cfg["nextcloud"]
        dav = PartitionedDav(nc["url"], nc["username"], service.load_password(cfg), mount=nc["mount"])
        publisher = Publisher(status, dav)
        registry = Registry(args.registry_file,mount=cfg["nextcloud"]["mount"]) if args.registry_file else None
        service.STOP.clear()
        signal.signal(signal.SIGTERM, service._stop)
        signal.signal(signal.SIGINT, service._stop)
        retry = 5
        waiting_reason = None

        def report_cycle(result):
            nonlocal retry, waiting_reason
            if waiting_reason is not None:
                print("Korbiva: Workerzyklus nach Wartephase wieder bestätigt.", flush=True)
            retry, waiting_reason = 5, None
            publisher.cycle(result)

        while not service.STOP.is_set():
            try:
                execute(cfg, "run", enable_writes=args.enable_writes, transport=dav,
                        on_cycle=report_cycle, registry=registry, initialize_empty=args.initialize_empty)
                break
            except (TransientDavError, RegistryUnavailable) as error:
                reason = "Gerätefreigaben fehlen oder sind abgelaufen" if isinstance(error, RegistryUnavailable) else "Nextcloud/WebDAV vorübergehend nicht erreichbar"
                if reason != waiting_reason:
                    status.failure(error)
                    print(f"Korbiva wartet: {reason}.", flush=True)
                    waiting_reason = reason
                service.STOP.wait(retry)
                retry = min(60, retry * 2)
        status.stopped()
        publisher.publish(force=True)
        print("Korbiva wurde regulär beendet.", flush=True)
        return 0
    except Exception as error:
        try:
            status.failure(error)
            if publisher: publisher.publish(force=True)
        except Exception:
            print("Fehlerstatus konnte nicht gespeichert werden. Speicherplatz und Rechte prüfen.", flush=True)
        print("Korbiva wurde wegen eines Fehlers beendet. Zeitpunkt und Fehlerstelle stehen im Wartungsstatus.", flush=True)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
