"""Bounded secret-free local status; publication needs separate authorization."""
import datetime
import json
import os
import re
from pathlib import Path
import tempfile
import traceback


def now():
    return datetime.datetime.now(datetime.timezone.utc).isoformat()


class Maintenance:
    def __init__(self, path, version):
        self.path = Path(path)
        if not re.fullmatch(r"[A-Za-z0-9._-]{1,128}", version):
            raise ValueError("invalid-version")
        self.version = version
        self.state = {"schema": 1, "status": "starting", "last_error": None}
        if self.path.is_symlink():
            raise ValueError("status-symlink")
        if self.path.is_file():
            if self.path.stat().st_size > 32768:
                raise ValueError("status-too-large")
            old = json.loads(self.path.read_text())
            error = old.get("last_error")
            if self.valid_error(error):
                self.state["last_error"] = error

    @staticmethod
    def valid_error(error):
        if not isinstance(error, dict) or set(error) != {"at", "code", "version", "locations"}:
            return False
        for key in ("code", "version"):
            if not isinstance(error[key], str) or not re.fullmatch(r"[A-Za-z0-9._-]{1,128}", error[key]):
                return False
        try:
            if not datetime.datetime.fromisoformat(error["at"]).tzinfo:
                return False
        except (TypeError, ValueError):
            return False
        return isinstance(error["locations"], list) and len(error["locations"]) <= 6 and all(
            isinstance(f, dict) and set(f) == {"file", "line"} and isinstance(f["file"], str)
            and re.fullmatch(r"[A-Za-z0-9_.<>-]{1,128}", f["file"])
            and type(f["line"]) is int and f["line"] >= 0 for f in error["locations"])

    def save(self):
        self.state.update(updated_at=now(), version=self.version)
        raw = json.dumps(self.state, ensure_ascii=False).encode()
        if len(raw) > 32768:
            raise ValueError("status-too-large")
        fd, name = tempfile.mkstemp(prefix=".maintenance-", dir=self.path.parent)
        try:
            with os.fdopen(fd, "wb") as out:
                out.write(raw)
                out.flush()
                os.fsync(out.fileno())
            os.replace(name, self.path)
        finally:
            if os.path.exists(name):
                os.unlink(name)

    def cycle(self, result, *, persist=True):
        fields = ("state_version", "applied", "rejected", "duplicate", "gaps", "cleaned")
        values = {k: result[k] for k in fields if type(result.get(k)) is int and result[k] >= 0}
        self.state.update(status="running", last_cycle_at=now(), cycle=values)
        if persist:
            self.save()

    def failure(self, error):
        code = type(error).__name__
        if code not in {"SyncError", "RegistryUnavailable", "TransientDavError", "ConfigError", "ResourceError", "ProtocolError", "OperationalError", "IntegrityError", "OSError", "ValueError"}:
            code = "unexpected-error"
        frames = traceback.extract_tb(error.__traceback__)[-6:]
        self.state.update(status="failed", last_error={
            "at": now(), "version": self.version, "code": code,
            "locations": [{"file": Path(f.filename).name, "line": f.lineno} for f in frames]})
        self.save()
        self.append_error()

    def append_error(self):
        """Bounded persistent crash history, independent of journald storage mode."""
        path=self.path.with_name("maintenance-errors.jsonl")
        previous=self.path.with_name("maintenance-errors.previous.jsonl")
        if path.is_symlink() or previous.is_symlink():raise ValueError("error-log-symlink")
        if path.exists() and path.stat().st_size>=262144:
            os.replace(path,previous)
        fd=os.open(path,os.O_WRONLY|os.O_APPEND|os.O_CREAT|os.O_NOFOLLOW,0o600)
        with os.fdopen(fd,"ab") as out:
            out.write(json.dumps(self.state["last_error"]).encode()+b"\n")
            out.flush();os.fsync(out.fileno())

    def stopped(self):
        self.state["status"] = "stopped"
        self.save()


class Publisher:
    """Best-effort, at most one public heartbeat per minute; never blocks commits."""
    def __init__(self, status, dav, monotonic=None):
        import time
        self.status, self.dav = status, dav
        self.clock = monotonic or time.monotonic
        self.attempted = None

    def publish(self, force=False):
        at = self.clock()
        if not force and self.attempted is not None and at-self.attempted < 60:
            return False
        self.attempted = at
        state = self.status.state
        error = state.get('last_error')
        value = dict(schema=1, status=state['status'], version=state['version'],
                     updated_at=state['updated_at'], last_cycle_at=state.get('last_cycle_at'),
                     state_version=state.get('cycle', {}).get('state_version'),
                     last_error={k:error[k] for k in ('at','code')} if error else None)
        try:
            self.dav._publish_verified(('state', 'maintenance.json'), json.dumps(value).encode())
            return True
        except Exception:
            # Local status is authoritative when DAV is not reachable. No raw error.
            return False

    def cycle(self, result):
        # Update live cycle data every time. Persist the first successful cycle
        # immediately for deployment readiness, then at heartbeat cadence.
        due = (self.attempted is None or self.clock() - self.attempted >= 60
               or self.status.state["status"] != "running")
        self.status.cycle(result, persist=due)
        if due:
            self.publish(force=True)
