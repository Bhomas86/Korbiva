"""Staging-only Korbiva v1 worker; check, once, and long-running run modes.

No installation is performed by this module. The default check mode is
read-only. Writing requires an explicit CLI flag, a second config flag,
and a test/pilot-named Nextcloud mount. Production use is disabled.
"""
import argparse
import fcntl
import os
from pathlib import Path
import signal
import sqlite3
import stat
import sys
import threading
import tomllib

from worker.engine import ProtocolError, DomainRejection, sqlite_db
from worker.processor import MAX_DEVICES, SyncError, checked_devices, run_once
from worker.webdav import NextcloudDav, TransientDavError

STOP = threading.Event()


class ConfigError(Exception):
    pass


def read_config(path):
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
    if set(wk) not in ({"database", "poll_seconds", "devices"}, {"database", "poll_seconds", "devices", "device_owners"}):
        raise ConfigError("Worker-Konfiguration unvollständig")
    if set(safety) != {"test_only", "allow_writes"}:
        raise ConfigError("Sicherheitskonfiguration unvollständig")
    if type(safety["test_only"]) is not bool or not safety["test_only"]:
        raise ConfigError("Nur Testbetrieb ist aktuell freigegeben")
    if type(safety["allow_writes"]) is not bool:
        raise ConfigError("allow_writes muss boolesch sein")
    mount = nc["mount"]
    if not isinstance(mount, str) or not any(
            ("test" in segment.lower() or "pilot" in segment.lower())
            for segment in mount.split("/")):
        raise ConfigError("Der Nextcloud-Mount muss ausdrücklich Test/Pilot heißen")
    if not isinstance(nc["url"], str) or not isinstance(nc["username"], str):
        raise ConfigError("Nextcloud-Zugang nicht angegeben")
    if not isinstance(wk["database"], str):
        raise ConfigError("SQLite-Pfad ungültig")
    if type(wk["poll_seconds"]) is not int or not 3 <= wk["poll_seconds"] <= 300:
        raise ConfigError("Pollingintervall muss 3–300 Sekunden betragen")
    owners = wk.get("device_owners", {})
    if not isinstance(wk.get("devices"), list) or not isinstance(owners, dict) or any(not isinstance(k,str) or k not in wk.get("devices", []) or not isinstance(v,str) or not v.strip() or len(v)>512 or any(ord(c)<32 for c in v) for k,v in owners.items()):
        raise ConfigError("Ungültige vertrauenswürdige Geräte-/UID-Zuordnung")
    devices = wk["devices"]
    if not isinstance(devices, list) or not devices or len(devices) > MAX_DEVICES:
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


def _decode_password(raw):
    if not isinstance(raw, bytes) or not 1 <= len(raw) <= 514:
        raise ConfigError("Ungültige App-Passwort-Datei")
    try:
        secret = raw.decode("utf-8").rstrip("\r\n")
    except UnicodeError as exc:
        raise ConfigError("App-Passwort ist kein UTF-8") from exc
    if not secret or any(x in secret for x in ("\r", "\n", "\x00")):
        raise ConfigError("Unzulässiger Inhalt der Passwortdatei")
    return secret


def load_password(cfg):
    """Prefer systemd LoadCredential; fallback requires mode 0600."""
    directory = os.environ.get("CREDENTIALS_DIRECTORY")
    if directory:
        path = Path(directory) / "nextcloud-password"
        if not path.is_file() or path.is_symlink():
            raise ConfigError("systemd Credential nextcloud-password fehlt")
        return _decode_password(path.read_bytes())
    source = cfg["nextcloud"].get("password_file")
    if not isinstance(source, str):
        raise ConfigError("password_file ist außerhalb von systemd erforderlich")
    path = Path(source).expanduser()
    if not path.is_absolute() or not path.is_file() or path.is_symlink():
        raise ConfigError("App-Passwort-Datei nicht gefunden")
    if stat.S_IMODE(path.stat().st_mode) & 0o077:
        raise ConfigError("App-Passwort-Datei muss 0600 sein")
    if path.stat().st_size > 514:
        raise ConfigError("App-Passwort-Datei zu groß")
    return _decode_password(path.read_bytes())


def transport_for(cfg):
    nc = cfg["nextcloud"]
    return NextcloudDav(nc["url"], nc["username"], load_password(cfg),
                        mount=nc["mount"])


def preflight(transport, expected):
    """Read-only: only DAV PROPFIND and GET, never MKCOL or PUT."""
    transport.verify_folder()
    for path in (("inbox",), ("state",), ("receipts",)):
        transport.verify_folder(*path)
    found = transport.list_devices()
    if sorted(found) != sorted(expected):
        raise SyncError("Device-Ordner weichen von der Freigabeliste ab")
    for device in expected:
        transport.verify_folder("inbox", device)
        transport.verify_folder("receipts", device)
    snapshot = transport.read_state()
    if snapshot is not None and (
            not isinstance(snapshot, dict) or
            type(snapshot.get("schema_version")) is not int or
            snapshot["schema_version"] != 1):
        raise SyncError("Nicht unterstütztes Cloud-Schema")
    return {"devices": len(expected),
            "snapshot": "vorhanden" if snapshot is not None else "fehlt (Teststart)"}


class AllowedTransport:
    """Reject any unexpected inbox devices during service runtime."""
    def __init__(self, adapter, devices):
        self.adapter = adapter
        self.devices = set(devices)

    def list_devices(self):
        found = self.adapter.list_devices()
        if set(found) != self.devices:
            raise SyncError("Unerwarteter Geräteordner – Sicherheitsstopp")
        return found

    def __getattr__(self, name):
        return getattr(self.adapter, name)


class WriterLock:
    """Advisory single-host lock held across ALL DB and cloud publication."""
    def __init__(self, dbpath):
        # Canonical path avoids multiple lockfiles for the same SQLite file
        # when two process configs use different ../ or symlinked parents.
        self.path = Path(str(Path(dbpath).expanduser().resolve()) + ".worker-lock")
        self.handle = None

    def __enter__(self):
        self.path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        if self.path.is_symlink():
            raise ConfigError("Worker-Lock darf kein Symlink sein")
        flags = os.O_CREAT | os.O_RDWR | getattr(os, "O_NOFOLLOW", 0)
        fd = os.open(self.path, flags, 0o600)
        self.handle = os.fdopen(fd, "rb+")
        try:
            fcntl.flock(self.handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as exc:
            self.handle.close()
            self.handle = None
            raise ConfigError("Bereits ein Worker für diese SQLite-Datenbank aktiv") from exc
        return self

    def __exit__(self, exc_type, exc, tb):
        if self.handle is not None:
            fcntl.flock(self.handle.fileno(), fcntl.LOCK_UN)
            self.handle.close()
            self.handle = None


def _stop(signum, frame):
    STOP.set()


def execute(cfg, mode, enable_writes=False, transport=None, on_cycle=None):
    dav = transport if transport is not None else transport_for(cfg)
    overview = preflight(dav, cfg["worker"]["devices"])
    if mode == "check":
        return {"mode": "check", **overview}
    if not enable_writes or not cfg["safety"]["allow_writes"]:
        raise ConfigError("Schreibzugriff nur mit --enable-writes UND allow_writes=true")
    with WriterLock(cfg["worker"]["database"]):
        db = sqlite_db(cfg["worker"]["database"])
        try:
            from worker.domain import configure_owners
            try:
                configure_owners(db, cfg["worker"].get("device_owners", {}))
            except (ValueError, DomainRejection) as exc:
                raise ConfigError("Geräte-/UID-Zuordnung widersprüchlich") from exc
            allowed = AllowedTransport(dav, cfg["worker"]["devices"])
            if mode == "once":
                return run_once(db, allowed)
            if mode != "run":
                raise ConfigError("Unbekannter Betriebsmodus")
            interval = cfg["worker"]["poll_seconds"]
            retry = interval
            count = 0
            while not STOP.is_set():
                try:
                    result = run_once(db, allowed)
                    count += 1
                    retry = interval
                    if on_cycle is not None:
                        on_cycle(result)
                    if result["snapshot_published"] or any(
                            result[key] for key in
                            ("applied", "rejected", "duplicate", "cleaned", "gaps")):
                        print("KORBIVA version={state_version} neu={applied} "
                              "abgelehnt={rejected} wiederholt={duplicate} "
                              "Lücken={gaps} bereinigt={cleaned}".format(**result),
                              flush=True)
                    STOP.wait(interval)
                except TransientDavError:
                    print("KORBIVA Netzwerk vorübergehend nicht erreichbar; "
                          "erneuter Versuch in", retry, "Sekunden", flush=True)
                    STOP.wait(retry)
                    retry = min(300, retry * 2)
            return {"mode": "run", "iterations": count}
        finally:
            db.close()


def main(argv=None):
    parser = argparse.ArgumentParser(description="Korbiva v1 Test-Worker")
    parser.add_argument("--config", required=True)
    parser.add_argument("--enable-writes", action="store_true")
    parser.add_argument("mode", choices=("check", "once", "run"))
    args = parser.parse_args(argv)
    try:
        cfg = read_config(args.config)
        if args.mode == "check" and args.enable_writes:
            raise ConfigError("check ist ausschließlich lesend")
        if args.mode != "check" and not args.enable_writes:
            raise ConfigError("Schreibmodus nicht ausdrücklich freigegeben")
        if args.mode == "run":
            STOP.clear()
            signal.signal(signal.SIGTERM, _stop)
            signal.signal(signal.SIGINT, _stop)
        result = execute(cfg, args.mode, enable_writes=args.enable_writes)
        print("KORBIVA", result, flush=True)
        return 0
    except TransientDavError:
        # systemd restarts exit 75 after RestartSec; never busy-loop at startup.
        print("KORBIVA: Nextcloud vorübergehend nicht erreichbar",
              file=sys.stderr, flush=True)
        return 75
    except (ConfigError, SyncError, ProtocolError, sqlite3.Error, OSError) as exc:
        print("KORBIVA Sicherheitsstopp:", str(exc), file=sys.stderr, flush=True)
        return 78


if __name__ == "__main__":
    raise SystemExit(main())
