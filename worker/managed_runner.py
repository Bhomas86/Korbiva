"""Supervised v2 entry point. Existing test-only configuration gates retained."""
import argparse
import signal
from worker import service
from worker.maintenance import Maintenance
from worker.partitioned_service import read_config, execute


def main(argv=None):
    p = argparse.ArgumentParser(description="Korbiva-Dienst mit dauerhaftem Fehlerstatus")
    p.add_argument("--config", required=True)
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
    try:
        status.save()
        cfg = read_config(args.config, allow_empty_devices=bool(args.registry_file))
        from worker.enrollment_registry import Registry
        registry = Registry(args.registry_file,mount=cfg["nextcloud"]["mount"]) if args.registry_file else None
        service.STOP.clear()
        signal.signal(signal.SIGTERM, service._stop)
        signal.signal(signal.SIGINT, service._stop)
        execute(cfg, "run", enable_writes=args.enable_writes, on_cycle=status.cycle, registry=registry, initialize_empty=args.initialize_empty)
        status.stopped()
        print("Korbiva wurde regulär beendet.", flush=True)
        return 0
    except Exception as error:
        try:
            status.failure(error)
        except Exception:
            print("Fehlerstatus konnte nicht gespeichert werden. Speicherplatz und Rechte prüfen.", flush=True)
        print("Korbiva wurde wegen eines Fehlers beendet. Zeitpunkt und Fehlerstelle stehen im Wartungsstatus.", flush=True)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
