"""AP13 opt-in test worker, separate from the source-bound AP12 activation.

Config/credentials and the existing writer lock remain authoritative. The explicit new
entry point selects wire v2 and validates a 1..300-second cycle pause. It never
creates cloud directories, changes ACLs, installs or starts a service.
"""
import argparse
import contextlib
import datetime
import json
import signal
import sqlite3
import tomllib
import time
from pathlib import Path

from worker import service
from worker.domain import configure_owners
from worker.engine import DomainRejection, ProtocolError, sqlite_db
from worker.partitioned_transport import PartitionedTransport
from worker.partitioned_dav import PartitionedDav
from worker.processor import MAX_DEVICES, SyncError, checked_devices, run_once, snapshot_for
from worker.partitioned_snapshot import project
from worker.service import ConfigError
from worker.snapshot_resources import ResourceError
from worker.webdav import TransientDavError


def read_config(path, *, allow_empty_devices=False, managed=False):
    config_path = Path(path).expanduser()
    if config_path.is_symlink() or not config_path.is_file():
        raise ConfigError("Konfiguration fehlt oder ist ein Symlink")
    if config_path.stat().st_size > 16384:
        raise ConfigError("Konfiguration ist zu groß")
    try:
        with config_path.open("rb") as fd:
            cfg = tomllib.load(fd)
    except (tomllib.TOMLDecodeError, OSError) as exc:
        raise ConfigError("Konfiguration nicht lesbar") from exc
    if not isinstance(cfg, dict) or set(cfg) != {"nextcloud", "worker", "safety"}:
        raise ConfigError("Unbekannte Konfigurationsbereiche")
    nc, wk, safety = cfg["nextcloud"], cfg["worker"], cfg["safety"]
    if not all(isinstance(x, dict) for x in (nc, wk, safety)):
        raise ConfigError("Ungültige Konfigurationsbereiche")
    if set(nc) not in ({"url", "username", "mount"},
                       {"url", "username", "mount", "password_file"}):
        raise ConfigError("Nextcloud-Konfiguration unvollständig")
    wk.setdefault("poll_seconds", 1)
    if set(wk) not in ({"database", "poll_seconds", "devices"}, {"database", "poll_seconds", "devices", "device_owners"}):
        raise ConfigError("Worker-Konfiguration unvollständig")
    if set(safety) != {"test_only", "allow_writes"}:
        raise ConfigError("Sicherheitskonfiguration unvollständig")
    if type(safety["test_only"]) is not bool or (not safety["test_only"] and not managed):
        raise ConfigError("Produktivbetrieb benötigt den expliziten verwalteten Einstieg")
    if managed:
        st = config_path.stat()
        if not config_path.is_absolute() or st.st_uid != 0 or st.st_mode & 0o022:
            raise ConfigError("Verwaltete Konfiguration muss administrativ geschützt sein")
    if type(safety["allow_writes"]) is not bool:
        raise ConfigError("allow_writes muss boolesch sein")
    mount = nc["mount"]
    if not isinstance(mount, str) or (not managed and not any(
            ("test" in segment.lower() or "pilot" in segment.lower())
            for segment in mount.split("/"))):
        raise ConfigError("Der Nextcloud-Mount muss ausdrücklich Test/Pilot heißen")
    if not isinstance(nc["url"], str) or not isinstance(nc["username"], str):
        raise ConfigError("Nextcloud-Zugang nicht angegeben")
    if not isinstance(wk["database"], str):
        raise ConfigError("SQLite-Pfad ungültig")
    if type(wk["poll_seconds"]) is not int or not 1 <= wk["poll_seconds"] <= 300:
        raise ConfigError("Pollingintervall muss 1–300 Sekunden betragen")
    owners = wk.get("device_owners", {})
    if not isinstance(wk.get("devices"), list) or not isinstance(owners, dict) or any(not isinstance(k,str) or k not in wk.get("devices", []) or not isinstance(v,str) or not v.strip() or len(v)>512 or any(ord(c)<32 for c in v) for k,v in owners.items()):
        raise ConfigError("Ungültige vertrauenswürdige Geräte-/UID-Zuordnung")
    devices = wk["devices"]
    if not isinstance(devices, list) or (not devices and not allow_empty_devices) or len(devices) > MAX_DEVICES:
        raise ConfigError("Feste Liste von 1–20 Geräte-UUIDs erforderlich")
    try:
        checked_devices(devices)
    except SyncError as exc:
        raise ConfigError("Doppelte oder ungültige Geräte-ID") from exc
    db = Path(wk["database"]).expanduser()
    if not db.is_absolute() or db.suffix != ".sqlite3" or db.is_symlink():
        raise ConfigError("SQLite benötigt einen absoluten .sqlite3-Pfad ohne Symlink")
    # Extra safeguard against sharing a DB file with Nextcloud Files/WebDAV.
    if any(part.lower() in ("nextcloud", "files", "webdav") for part in db.parts):
        raise ConfigError("SQLite-DB darf nicht im Nextcloud-Dateiordner liegen")
    return cfg



def interval(value):
    if type(value) is not int or not 1 <= value <= 300:
        raise service.ConfigError("Pollingintervall muss 1–300 Sekunden betragen")
    return value


def execute(cfg, mode, enable_writes=False, poll_seconds=None, transport=None, on_cycle=None, registry=None, initialize_empty=False):
    pause = interval(cfg["worker"].get("poll_seconds", 1) if poll_seconds is None else poll_seconds)
    nc = cfg["nextcloud"]
    dav = transport if transport is not None else PartitionedDav(nc["url"], nc["username"], service.load_password(cfg), mount=nc["mount"])
    if registry is not None:
        from worker.enrollment_registry import RegisteredTransport
        dav = RegisteredTransport(dav, registry)
        devices = sorted(dav.refresh())
    else:
        devices = cfg["worker"]["devices"]
    dav.verify_folder()
    for path in (("inbox",), ("state",), ("receipts",), ("catalog",), ("archive",)):
        dav.verify_folder(*path)
    allowed = service.AllowedTransport(dav, devices)
    allowed.list_devices()
    for device in devices:
        dav.verify_folder("inbox", device)
        dav.verify_folder("receipts", device)
    last_folder_check = time.monotonic()
    if mode == "check":
        result = dict(mode="check", wire_version=2, poll_seconds=pause,
                      devices=len(devices), database="fehlt")
        path = Path(cfg["worker"]["database"])
        if path.is_file():
            with contextlib.closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)) as db:
                db.execute("BEGIN")
                project(snapshot_for(db, lambda: datetime.datetime.now(datetime.timezone.utc)))
                PartitionedTransport(allowed, db).read_state()
            result["database"] = "lesend geprüft"
        return result
    if mode not in ("once", "run") or not enable_writes or not cfg["safety"]["allow_writes"]:
        raise service.ConfigError("Explizite Schreibfreigabe erforderlich")
    with service.WriterLock(cfg["worker"]["database"]):
        db = sqlite_db(cfg["worker"]["database"])
        previous_owners = dict(dav.active) if registry is not None else {}
        try:
            try:
                if initialize_empty:
                    from worker.bootstrap import initialize_empty as bootstrap
                    bootstrap(db)
                configure_owners(db, dav.active if registry is not None else cfg["worker"].get("device_owners", {}))
                from worker.store_logos import enable
                enable(db)
            except (ValueError, DomainRejection) as exc:
                raise service.ConfigError("Geräte-/UID-Zuordnung widersprüchlich") from exc
            partitioned = PartitionedTransport(allowed, db)
            count, retry = 0, pause
            while not service.STOP.is_set():
                try:
                    if registry is not None:
                        owners = dav.refresh()
                        checked_at = time.monotonic()
                        full_check = checked_at - last_folder_check >= 60
                        needs_check = owners if full_check else owners.keys() - previous_owners.keys()
                        for device in sorted(needs_check):
                            dav.verify_folder("inbox", device)
                            dav.verify_folder("receipts", device)
                        if full_check:
                            last_folder_check = checked_at
                        if owners != previous_owners:
                            configure_owners(db, owners)
                            previous_owners = dict(owners)
                        allowed.devices = set(owners)
                    result = run_once(db, partitioned)
                    count += 1
                    if on_cycle:
                        on_cycle(result)
                    if mode == "once":
                        return result
                    retry = pause
                    service.STOP.wait(pause)  # processing/HTTP is additional
                except TransientDavError:
                    if mode == "once":
                        raise
                    print(json.dumps(dict(event="ap13-worker-retry", retry_seconds=retry,
                                          reason="temporary_transport", journal_preserved=True)), flush=True)
                    service.STOP.wait(retry)
                    retry = min(300, retry * 2)
            return dict(mode=mode, iterations=count)
        finally:
            db.close()


def main(argv=None):
    parser = argparse.ArgumentParser(description="AP13 Test-Worker, explizites Wire-v2")
    parser.add_argument("--config", required=True)
    parser.add_argument("--enable-writes", action="store_true")
    parser.add_argument("--poll-seconds", type=int, default=None)
    parser.add_argument("mode", choices=("check", "once", "run"))
    args = parser.parse_args(argv)
    try:
        cfg = read_config(args.config)
        if args.mode == "check" and args.enable_writes:
            raise service.ConfigError("check ist ausschließlich lesend")
        service.STOP.clear()
        signal.signal(signal.SIGTERM, service._stop)
        signal.signal(signal.SIGINT, service._stop)
        last_report = [0.0]
        def report_cycle(result):
            now = time.monotonic()
            if result["snapshot_published"] or any(result[k] for k in ("applied", "rejected", "duplicate", "gaps", "cleaned")) or now - last_report[0] >= 60:
                print(json.dumps(dict(event="ap13-worker-cycle", at_utc=datetime.datetime.now(datetime.timezone.utc).isoformat(), **result)), flush=True)
                last_report[0] = now
        print("KORBIVA AP13", execute(cfg, args.mode, args.enable_writes, args.poll_seconds,
                                     on_cycle=report_cycle if args.mode == "run" else None), flush=True)
        return 0
    except TransientDavError:
        print("KORBIVA AP13: vorübergehender Transportfehler", flush=True)
        return 75
    except ResourceError as exc:
        print(json.dumps(dict(event="ap13-worker-stopped", error_code=str(exc), journal_preserved=True)), flush=True)
        return 78
    except (service.ConfigError, SyncError, ProtocolError, ResourceError, sqlite3.Error, OSError):
        print("KORBIVA AP13: Prüfung fehlgeschlagen; Journal und Inbox bleiben erhalten", flush=True)
        return 78


if __name__ == "__main__":
    raise SystemExit(main())
