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

    def cycle(self, result):
        fields = ("state_version", "applied", "rejected", "duplicate", "gaps", "cleaned")
        values = {k: result[k] for k in fields if type(result.get(k)) is int and result[k] >= 0}
        self.state.update(status="running", last_cycle_at=now(), cycle=values)
        self.save()

    def failure(self, error):
        code = type(error).__name__
        if code not in {"SyncError", "ConfigError", "ResourceError", "ProtocolError", "OperationalError", "IntegrityError", "OSError", "ValueError"}:
            code = "unexpected-error"
        frames = traceback.extract_tb(error.__traceback__)[-6:]
        self.state.update(status="failed", last_error={
            "at": now(), "version": self.version, "code": code,
            "locations": [{"file": Path(f.filename).name, "line": f.lineno} for f in frames]})
        self.save()

    def stopped(self):
        self.state["status"] = "stopped"
        self.save()
