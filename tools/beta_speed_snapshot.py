"""A bounded snapshot allowance for the disposable lab, matching Android bytes."""
from worker.processor import SyncError
from worker.webdav import MAX_GET


MAX_SNAPSHOT = 4 * 1024 * 1024
STATE = ('state', 'current.json')


class SnapshotSizeError(SyncError):
    def __init__(self, size):
        super().__init__('Labor-Snapshot überschreitet Größenlimit')
        self.snapshot_bytes = size


def install(dav, emit):
    """Install only after validating the disposable lab binding.

    No global constants or bound worker sources are changed. The same adapter
    instance retains its URL/path validation, auth, retry and conditional logic.
    """
    original_request = dav._req

    def request(method, parts, data=None, headers=None, max_response=MAX_GET):
        if method == 'GET' and parts == STATE:
            max_response = MAX_SNAPSHOT if max_response == MAX_GET else min(max_response, MAX_SNAPSHOT)
        return original_request(method, parts, data=data, headers=headers, max_response=max_response)

    def publish_state(payload):
        if not isinstance(payload, bytes):
            raise SyncError('Labor-Snapshotdaten ungültig')
        emit(dict(snapshot_bytes=len(payload), snapshot_limit_bytes=MAX_SNAPSHOT,
                  within_limit=len(payload) <= MAX_SNAPSHOT))
        if len(payload) > MAX_SNAPSHOT:
            raise SnapshotSizeError(len(payload))
        status, _, _ = dav._req('PUT', STATE, data=payload, max_response=0)
        if status not in (200, 201, 204):
            raise SyncError('WebDAV-Publikation fehlgeschlagen: HTTP ' + str(status))
        code, received, _ = dav._req('GET', STATE)
        if code != 200 or received != payload:
            raise SyncError('WebDAV-Publikation nicht bytegenau verifiziert')
        dav._cached_state_raw = None
        dav._cached_state_etag = None

    dav._req = request
    dav.publish_state = publish_state
