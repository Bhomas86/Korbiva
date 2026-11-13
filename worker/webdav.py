"""Bounded Nextcloud WebDAV transport for Korbiva Sync API v1.

This is an adapter, NOT an executable daemon. All directories must have been
provisioned by an administrator. Do not expose a listener or a public API.

The worker's account MUST be the sole state/receipt writer. Its credentials
must eventually come from a restricted service credential, not a repository.
"""
import base64
import json
import re
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET

from worker.processor import DEVICE, OPERATION_FILE, SyncError

DAV = "{DAV:}"
MAX_XML = 256 * 1024
MAX_GET = 1024 * 1024
MAX_COMMAND = 16384
PROPFIND = (
    b'<?xml version="1.0" encoding="utf-8"?>'
    b'<d:propfind xmlns:d="DAV:"><d:prop><d:resourcetype/>'
    b'<d:getcontentlength/><d:getetag/></d:prop></d:propfind>'
)
SEGMENT = re.compile(r"^[A-Za-z0-9_.-]{1,64}$")


class TransientDavError(SyncError):
    """Retryable transport failure; SQLite journal makes retries idempotent."""


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def _unique_json(data):
    def pairs_to_object(pairs):
        result = {}
        for k, v in pairs:
            if k in result:
                raise ValueError("Doppelter JSON-Schlüssel")
            result[k] = v
        return result
    try:
        return json.loads(data, object_pairs_hook=pairs_to_object)
    except (ValueError, UnicodeError) as exc:
        raise SyncError("Nicht lesbares oder mehrdeutiges Cloud-JSON") from exc


def _xml_entries(body):
    try:
        root = ET.fromstring(body)
    except ET.ParseError as exc:
        raise SyncError("Ungültige WebDAV-XML-Antwort") from exc
    if root.tag != DAV + "multistatus":
        raise SyncError("WebDAV liefert kein multistatus")
    entries = []
    for resp in root.findall(DAV + "response"):
        href = resp.findtext(DAV + "href")
        if not isinstance(href, str) or not href:
            raise SyncError("WebDAV-Eintrag ohne URL")
        good = []
        for propstat in resp.findall(DAV + "propstat"):
            status = propstat.findtext(DAV + "status", default="")
            if " 200 " in status:
                prop = propstat.find(DAV + "prop")
                if prop is not None:
                    good.append(prop)
        if len(good) != 1:
            raise SyncError("Mehrdeutige PROPFIND-Eigenschaften")
        prop = good[0]
        rt = prop.find(DAV + "resourcetype")
        if rt is None:
            raise SyncError("Unbekannter PROPFIND-Dateityp")
        folder = rt.find(DAV + "collection") is not None
        length = prop.findtext(DAV + "getcontentlength")
        if length is not None and not length.isdigit():
            raise SyncError("Ungültige Dateigröße")
        entries.append((href, folder, int(length) if length is not None else None))
    return entries


def _children(entries, root_path, required_folder):
    """Accept only exact parent and immediate children of requested DAV path."""
    root_path = root_path.rstrip("/")
    parent_seen = False
    names = []
    for href, is_folder, size in entries:
        if not href.startswith("/"):
            raise SyncError("PROPFIND mit unerwarteter URL")
        raw_path = urllib.parse.urlsplit(href).path.rstrip("/")
        path = urllib.parse.unquote(raw_path)
        if path == root_path:
            if parent_seen or not is_folder:
                raise SyncError("PROPFIND-Ordnerantwort nicht eindeutig")
            parent_seen = True
            continue
        if not path.startswith(root_path + "/"):
            raise SyncError("PROPFIND enthält fremde Pfade")
        name = path[len(root_path) + 1:]
        if not name or "/" in name or not SEGMENT.fullmatch(name):
            raise SyncError("Unzulässiger oder verschachtelter WebDAV-Eintrag")
        if is_folder != required_folder:
            raise SyncError("Unerwarteter Dateityp im Sync-Verzeichnis")
        if not is_folder and (size is None or size > MAX_COMMAND):
            raise SyncError("Auftragsdatei fehlt Größe oder ist zu groß")
        names.append(name)
    if not parent_seen:
        raise SyncError("PROPFIND ohne eigenen Zielordner")
    if len(names) != len(set(names)):
        raise SyncError("Mehrdeutige PROPFIND-Dateinamen")
    return sorted(names)


class NextcloudDav:
    def __init__(self, base_url, uid, app_password, mount="Korbiva/sync/v1"):
        parsed = urllib.parse.urlsplit(base_url)
        if (parsed.scheme != "https" or not parsed.netloc or parsed.username or
                parsed.password or parsed.query or parsed.fragment or
                parsed.path not in ("", "/")):
            raise SyncError("Eine reine HTTPS-Nextcloud-Basisadresse ist erforderlich")
        if not isinstance(uid, str) or not SEGMENT.fullmatch(uid):
            raise SyncError("Ungültige Nextcloud-Benutzerkennung")
        parts = mount.split("/")
        if not 1 <= len(parts) <= 5 or any(
                not SEGMENT.fullmatch(p) or p in (".", "..") for p in parts):
            raise SyncError("Ungültiger DAV-Mountpfad")
        if not isinstance(app_password, str) or not app_password:
            raise SyncError("App-Passwort fehlt")
        self.base = base_url.rstrip("/")
        self.mount = tuple(parts)
        self.uid = uid
        self.authorization = "Basic " + base64.b64encode(
            (uid + ":" + app_password).encode("utf-8")).decode("ascii")
        self.opener = urllib.request.build_opener(NoRedirect())
        # Read-only ETag cache: avoid re-downloading full state on idle polls.
        self._cached_state_raw = None
        self._cached_state_etag = None

    def _url(self, *parts):
        all_parts = (self.uid,) + self.mount + parts
        for part in all_parts:
            if (not isinstance(part, str) or not SEGMENT.fullmatch(part)
                    or part in (".", "..")):
                raise SyncError("Unsicherer DAV-Pfad")
        return self.base + "/remote.php/dav/files/" + "/".join(
            urllib.parse.quote(p, safe="") for p in all_parts)

    def _req(self, method, parts, data=None, headers=None, max_response=MAX_GET):
        url = self._url(*parts)
        h = {
            "Authorization": self.authorization,
            "User-Agent": "Korbiva-Worker-v1",
        }
        if headers:
            h.update(headers)
        if data is not None and method == "PUT":
            h["Content-Type"] = "application/json"
        if data is not None and method == "PROPFIND":
            h["Content-Type"] = "application/xml; charset=utf-8"
        req = urllib.request.Request(url, method=method, headers=h, data=data)
        try:
            with self.opener.open(req, timeout=15) as response:
                content = response.read(max_response + 1)
                if len(content) > max_response:
                    raise SyncError("WebDAV-Antwort überschreitet Größenlimit")
                return response.status, content, dict(response.headers.items())
        except urllib.error.HTTPError as exc:
            # Never read or log server-side response bodies containing private data.
            if exc.code in (408, 429, 500, 502, 503, 504):
                raise TransientDavError("Vorübergehender WebDAV HTTP-Fehler") from exc
            return exc.code, b"", {}
        except (OSError, urllib.error.URLError, TimeoutError) as exc:
            raise TransientDavError("WebDAV-Netzwerkfehler bei " + method) from exc

    def _list(self, parts, folders=False):
        status, body, _ = self._req(
            "PROPFIND", parts, PROPFIND,
            {"Depth": "1"}, max_response=MAX_XML)
        if status != 207:
            raise SyncError("WebDAV-Verzeichnis kann nicht geprüft werden, HTTP " +
                            str(status))
        expected = urllib.parse.urlsplit(self._url(*parts)).path
        return _children(_xml_entries(body), expected, required_folder=folders)

    def verify_folder(self, *parts):
        """Read-only Depth:0 check; never MKCOL or modify arbitrary folders."""
        status, payload, _ = self._req(
            "PROPFIND", parts, PROPFIND, {"Depth": "0"},
            max_response=MAX_XML)
        if status != 207:
            raise SyncError("Erforderlicher DAV-Ordner nicht erreichbar: HTTP " +
                            str(status))
        expected = urllib.parse.urlsplit(self._url(*parts)).path.rstrip("/")
        entries = _xml_entries(payload)
        if len(entries) != 1:
            raise SyncError("PROPFIND-Ordnerprüfung nicht eindeutig")
        href, folder, _ = entries[0]
        if (urllib.parse.unquote(urllib.parse.urlsplit(href).path.rstrip("/"))
                != expected or not folder):
            raise SyncError("Falscher Nextcloud-Ordner")
        return True

    def list_devices(self):
        devices = self._list(("inbox",), folders=True)
        if any(not DEVICE.fullmatch(x) for x in devices):
            raise SyncError("Unbekanntes Gerät in Inbox")
        return devices

    def list_operations(self, device):
        self._validate_device(device)
        names = self._list(("inbox", device), folders=False)
        if any(not OPERATION_FILE.fullmatch(x) for x in names):
            raise SyncError("Unbekannte Datei im Device-Eingang")
        return names

    @staticmethod
    def _validate_device(device):
        if not isinstance(device, str) or not DEVICE.fullmatch(device):
            raise SyncError("Ungültige Geräte-ID")

    @staticmethod
    def _validate_filename(filename):
        if not isinstance(filename, str) or not OPERATION_FILE.fullmatch(filename):
            raise SyncError("Ungültige Auftragsdatei")

    def read_operation(self, device, filename):
        self._validate_device(device)
        self._validate_filename(filename)
        status, body, _ = self._req(
            "GET", ("inbox", device, filename), max_response=MAX_COMMAND)
        if status != 200:
            raise SyncError("WebDAV-Auftrag nicht lesbar: HTTP " + str(status))
        return body

    def read_state(self):
        headers = {}
        if self._cached_state_raw is not None and self._cached_state_etag:
            headers["If-None-Match"] = self._cached_state_etag
        status, body, response_headers = self._req(
            "GET", ("state", "current.json"), headers=headers)
        if status == 304:
            if self._cached_state_raw is None:
                raise SyncError("HTTP 304 ohne verifizierten lokalen Zustand")
            return _unique_json(self._cached_state_raw)
        if status == 404:
            self._cached_state_raw = None
            self._cached_state_etag = None
            return None
        if status != 200:
            raise SyncError("Cloud-Snapshot nicht lesbar: HTTP " + str(status))
        parsed = _unique_json(body)
        etag = next((v for k, v in response_headers.items()
                     if k.lower() == "etag"), None)
        self._cached_state_raw = body
        self._cached_state_etag = (
            etag if isinstance(etag, str) and
            re.fullmatch(r'(?:W/)?"[^"]+"', etag) else None)
        return parsed

    def _publish_verified(self, parts, payload):
        if not isinstance(payload, bytes) or len(payload) > MAX_GET:
            raise SyncError("Publikationsdaten ungültig oder zu groß")
        status, _, _ = self._req(
            "PUT", parts, data=payload, max_response=0)
        if status not in (200, 201, 204):
            raise SyncError("WebDAV-Publikation fehlgeschlagen: HTTP " + str(status))
        code, received, _ = self._req("GET", parts)
        if code != 200 or received != payload:
            raise SyncError("WebDAV-Publikation nicht bytegenau verifiziert")

    def publish_state(self, data):
        self._publish_verified(("state", "current.json"), data)
        # A previous ETag is no longer valid after this worker's own PUT.
        self._cached_state_raw = None
        self._cached_state_etag = None

    def publish_receipt(self, device, filename, data):
        """Receipts are immutable. Safe repeated publishing after a crash."""
        self._validate_device(device)
        self._validate_filename(filename)
        if not isinstance(data, bytes) or len(data) > MAX_COMMAND:
            raise SyncError("Receipt zu groß")
        parts = ("receipts", device, filename)
        status, old, _ = self._req("GET", parts, max_response=MAX_COMMAND)
        if status == 200:
            if old != data:
                raise SyncError("Bereits vorhandenes Receipt stimmt nicht überein")
            return
        if status != 404:
            raise SyncError("Receipt-Status unklar: HTTP " + str(status))
        code, _, _ = self._req(
            "PUT", parts, data=data, headers={"If-None-Match": "*"},
            max_response=0)
        # HTTP 412 may be a competing/out-of-order publication. Verify it.
        if code not in (201, 412):
            raise SyncError("Receipt-Upload fehlgeschlagen: HTTP " + str(code))
        check, received, _ = self._req("GET", parts, max_response=MAX_COMMAND)
        if check != 200 or received != data:
            raise SyncError("Receipt wurde nicht bytegenau bestätigt")

    def delete_processed(self, device, filename, expected):
        """Delete only exact expected bytes, conditionally on strong DAV ETag."""
        self._validate_device(device)
        self._validate_filename(filename)
        if not isinstance(expected, bytes):
            raise SyncError("Ungültige erwartete Auftragsdaten")
        parts = ("inbox", device, filename)
        status, actual, headers = self._req(
            "GET", parts, max_response=MAX_COMMAND)
        if status == 404:
            # Unknown who deleted it; fail safely instead of claiming cleanup.
            return False
        if status != 200 or actual != expected:
            raise SyncError("Auftragsdatei wurde verändert: Löschen verboten")
        etag = next((v for k, v in headers.items()
                     if k.lower() == "etag"), None)
        if not isinstance(etag, str) or not re.fullmatch(r'"[^"]+"', etag):
            return False
        status, _, _ = self._req(
            "DELETE", parts, headers={"If-Match": etag}, max_response=0)
        return status == 204
