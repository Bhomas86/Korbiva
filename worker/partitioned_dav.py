"""AP13 DAV migration reader and bounded identical-request lock retries."""
import time
import re
from worker.webdav import NextcloudDav, TransientDavError, _unique_json
from worker.processor import SyncError
from worker.snapshot_resources import CURRENT_MAX_BYTES, RESOURCE_MAX_BYTES


class PartitionedDav(NextcloudDav):
    def _url(self, *parts):
        # Content-addressed AP14 logos are 73 characters, beyond the v1
        # segment limit. Only this exact resource shape gets an exception.
        if (len(parts) == 2 and parts[0] == "catalog" and
                isinstance(parts[1], str) and re.fullmatch(r"logo-[0-9a-f]{64}\.png", parts[1])):
            return super()._url("catalog") + "/" + parts[1]
        return super()._url(*parts)

    def _req(self, method, parts, data=None, headers=None, max_response=CURRENT_MAX_BYTES):
        for attempt in range(4):
            result = super()._req(method, parts, data, headers, max_response)
            if result[0] != 423:
                return result
            if attempt < 3:
                time.sleep((0.5, 1, 2)[attempt])
        raise TransientDavError("dav-locked-after-bounded-retry")

    def read_state(self):
        # Existing lab v1 can already exceed 1 MiB. The migration reader is
        # explicitly capped at 4 MiB; v2 must stay within the new 1 MiB limit.
        headers = {"If-None-Match": self._cached_state_etag} if self._cached_state_etag else {}
        code, raw, response_headers = self._req("GET", ("state", "current.json"), headers=headers, max_response=RESOURCE_MAX_BYTES)
        if code == 304 and self._cached_state_raw is not None:
            return _unique_json(self._cached_state_raw)
        if code == 404:
            self._cached_state_raw = self._cached_state_etag = None
            return None
        if code != 200:
            raise SyncError("current-read-failed")
        value = _unique_json(raw)
        if not isinstance(value, dict) or value.get("schema_version") == 2 and len(raw) > CURRENT_MAX_BYTES:
            raise SyncError("invalid-current-size-or-envelope")
        self._cached_state_raw = raw
        etag = next((v for k, v in response_headers.items() if k.lower() == "etag"), None)
        self._cached_state_etag = etag if isinstance(etag, str) and re.fullmatch(r'(?:W/)?"[^"\r\n]+"', etag) else None
        return value
