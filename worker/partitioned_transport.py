"""Explicit opt-in adapter around the unchanged journal/receipt processor.

All remote-vs-SQLite guards run before the adapter reconstructs the legacy
processor view. Resources -> index -> current -> receipts -> conditional cleanup.
"""
from copy import deepcopy
import datetime
import hmac

from worker.engine import canonical
from worker.processor import SyncError, cloud_state_is_not_newer, snapshot_for
from worker.partitioned_snapshot import project
from worker.snapshot_resources import RESOURCE_MAX_BYTES, encode_current, validate_path
from worker.webdav import _unique_json


class PartitionedTransport:
    def __init__(self, adapter, db, clock=lambda: datetime.datetime.now(datetime.timezone.utc)):
        self.adapter, self.db, self.clock = adapter, db, clock
        self.verified = {}  # bounded by actual dataset resources, bytes not retained
        self._projection_key = None
        self._expected = None

    def __getattr__(self, name):
        return getattr(self.adapter, name)

    def read_state(self):
        remote = self.adapter.read_state()
        local = snapshot_for(self.db, self.clock)
        if remote is not None and type(remote) is not dict:
            raise SyncError("invalid-current-envelope")
        if remote is None or remote.get("schema_version") == 1:
            cloud_state_is_not_newer(self.adapter, self.db, remote)
            # Deliberately force the first v2 publication even on an idle v1 DB.
            return None
        if type(remote.get("schema_version")) is not int or remote["schema_version"] != 2:
            raise SyncError("unsupported-current-version")
        version = remote.get("state_version")
        if type(version) is not int or not 0 <= version <= local["state_version"]:
            raise SyncError("cloud-version-newer-or-invalid")
        # Reuse only the local projection, never the remote answer. SQLite's
        # counters invalidate on writes here and commits from another connection.
        key = (self.db.total_changes, self.db.execute("PRAGMA data_version").fetchone()[0])
        if self._expected is None or self._projection_key != key or self._expected["state_version"] != local["state_version"]:
            self._expected, _ = project(local)
            self._projection_key = key
        expected = self._expected
        if remote.get("dataset") != expected["dataset"]:
            raise SyncError("cloud-dataset-conflict")
        acks = remote.get("processed_sequences")
        if type(acks) is not dict or any(type(n) is not int or n < 0 or n > local["processed_sequences"].get(d, -1) for d, n in acks.items()):
            raise SyncError("cloud-ack-conflict")
        if version < local["state_version"]:
            # Original processor will republish before exposing any receipts.
            return None
        normalized = deepcopy(remote)
        normalized["generated_at"] = expected["generated_at"]
        normalized["processed_sequences"] = expected["processed_sequences"]
        if normalized != expected:
            raise SyncError("cloud-projection-conflict")
        # Same business version can have older ACKs after a rejected mutation.
        local["processed_sequences"] = acks
        return local

    def _publish_resource(self, path, payload):
        validate_path(path)
        import hashlib
        digest = hashlib.sha256(payload).digest()
        if self.verified.get(path) == digest:
            return
        parts = tuple(path.split("/"))
        code, old, _ = self.adapter._req("GET", parts, max_response=RESOURCE_MAX_BYTES)
        if code == 200 and hmac.compare_digest(old, payload):
            self.verified[path] = digest
            return
        if code not in (200, 404):
            raise SyncError("resource-read-failed")
        code, _, _ = self.adapter._req("PUT", parts, data=payload, max_response=0)
        if code not in (200, 201, 204):
            raise SyncError("resource-publish-failed")
        code, received, _ = self.adapter._req("GET", parts, max_response=RESOURCE_MAX_BYTES)
        if code != 200 or not hmac.compare_digest(received, payload):
            raise SyncError("resource-readback-failed")
        self.verified[path] = digest

    def publish_state(self, payload):
        current, resources = project(_unique_json(payload))
        # Check every size BEFORE the first cloud mutation.
        encoded = encode_current(current)
        from worker.store_logos import publish
        publish(self.db, self.adapter)
        for path, raw in resources.items():
            self._publish_resource(path, raw)
        self.adapter.publish_state(encoded)
