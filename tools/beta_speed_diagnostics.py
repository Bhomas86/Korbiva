"""Bounded, data-free diagnostics for the disposable speed lab only."""
import time
import urllib.error

from worker.processor import SyncError
from worker.webdav import TransientDavError
from tools.beta_speed_snapshot import SnapshotSizeError, MAX_SNAPSHOT


# Match complete static messages only. Never export arbitrary exception text.
REASONS = {
    'Snapshot-Konflikt bei gleicher Version': 'snapshot-same-version-conflict',
    'Cloud ist neuer als lokale SQLite; Backup wiederherstellen': 'cloud-ahead-of-database',
    'Bereits vorhandenes Receipt stimmt nicht überein': 'receipt-content-conflict',
    'Receipt wurde nicht bytegenau bestätigt': 'receipt-verification-failed',
    'WebDAV-Publikation nicht bytegenau verifiziert': 'publication-verification-failed',
    'Auftragsdatei wurde verändert: Löschen verboten': 'inbox-content-changed',
    'Nicht lesbares oder mehrdeutiges Cloud-JSON': 'invalid-cloud-json',
    'Ungültige WebDAV-XML-Antwort': 'invalid-dav-xml',
    'WebDAV-Antwort überschreitet Größenlimit': 'response-size-limit',
    'Unerwarteter Geräteordner – Sicherheitsstopp': 'unexpected-device',
    'Publikationsdaten ungültig oder zu groß': 'publication-invalid-or-too-large',
    'Labor-Snapshotdaten ungültig': 'invalid-snapshot-payload',
}
STAGES = frozenset(('owner_check', 'preflight', 'control_read', 'control_validate',
                    'profile_update', 'process_cycle', 'stats_publish',
                    'list_devices', 'list_operations', 'read_operation', 'read_state',
                    'publish_state', 'publish_receipt', 'delete_processed'))


def resource(parts):
    """Return fixed roles, never a device ID, filename, URL or mount."""
    if parts == ():
        return 'lab_root'
    if parts == ('state', 'current.json'):
        return 'snapshot'
    if len(parts) in (1, 2, 3) and parts[0] in ('inbox', 'receipts'):
        return parts[0]
    return {('benchmark-owner.json',): 'owner', ('benchmark-control.json',): 'control',
            ('benchmark-stats.json',): 'stats', ('benchmark.json',): 'manifest'}.get(parts, 'other')


class Diagnostics:
    def __init__(self):
        self.failure = None
        self.last_http = None
        self.last_completed_version = None

    def request(self, original, method, parts, *args, **kwargs):
        before = time.monotonic()
        self.last_http = dict(method=method if method in ('GET', 'PUT', 'DELETE', 'PROPFIND', 'MKCOL') else 'other',
                              resource=resource(parts), status=None)
        try:
            result = original(method, parts, *args, **kwargs)
            status = result[0]
            if type(status) is int and 100 <= status <= 599:
                self.last_http['status'] = status
            return result
        except Exception as exc:
            # The DAV adapter wraps retryable HTTP errors; inspect only the code.
            cause = exc.__cause__
            if isinstance(cause, urllib.error.HTTPError) and type(cause.code) is int and 100 <= cause.code <= 599:
                self.last_http['status'] = cause.code
            raise
        finally:
            self.last_http['elapsed_ms'] = round((time.monotonic() - before) * 1000)

    def call(self, stage, function, *args, **kwargs):
        self.last_http = None
        try:
            return function(*args, **kwargs)
        except Exception as exc:
            if self.failure is None:
                reason = REASONS.get(str(exc)) if type(exc) is SyncError else None
                status = self.last_http['status'] if self.last_http else None
                if isinstance(exc, SnapshotSizeError):
                    reason = 'snapshot-size-limit'
                elif status == 423:
                    reason = 'dav-locked'
                elif reason is None:
                    if status is not None and status >= 400:
                        reason = 'dav-http-error'
                    elif isinstance(exc, TransientDavError):
                        reason = 'dav-transient-error'
                    elif isinstance(exc, SyncError):
                        reason = 'sync-validation-failed'
                    else:
                        reason = 'operation-failed'
                self.failure = dict(stage=stage if stage in STAGES else 'other', reason=reason,
                                    last_http=dict(self.last_http) if self.last_http else None,
                                    last_completed_cycle_version=self.last_completed_version)
                if isinstance(exc, SnapshotSizeError):
                    self.failure.update(snapshot_bytes=exc.snapshot_bytes, snapshot_limit_bytes=MAX_SNAPSHOT)
            raise


class DiagnosticTransport:
    def __init__(self, adapter, diagnostics):
        self.adapter = adapter
        self.diagnostics = diagnostics

    def __getattr__(self, name):
        target = getattr(self.adapter, name)
        if name not in STAGES or not callable(target):
            return target
        return lambda *args, **kwargs: self.diagnostics.call(name, target, *args, **kwargs)
