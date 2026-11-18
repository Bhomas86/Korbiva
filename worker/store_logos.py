"""Bounded PNG logo mutations. No website fetches or cloud I/O in a commit."""
import base64
import hashlib
import json
import re
import struct
import urllib.parse
import zlib

from worker.engine import DomainRejection, require_keys

MAX_BYTES = 8192
PATH = re.compile(r"catalog/logo-[0-9a-f]{64}\.png\Z")


def png(raw):
    if not isinstance(raw, bytes) or not 45 <= len(raw) <= MAX_BYTES or raw[:8] != b'\x89PNG\r\n\x1a\n':
        raise DomainRejection('INVALID_LOGO')
    pos, compressed, dimensions, ended = 8, b'', None, False
    while pos < len(raw):
        if pos + 12 > len(raw): raise DomainRejection('INVALID_LOGO')
        size, = struct.unpack('>I', raw[pos:pos+4])
        kind = raw[pos+4:pos+8]; data = raw[pos+8:pos+8+size]
        if size > MAX_BYTES or pos+12+size > len(raw): raise DomainRejection('INVALID_LOGO')
        crc, = struct.unpack('>I', raw[pos+8+size:pos+12+size])
        if zlib.crc32(kind+data) & 0xffffffff != crc: raise DomainRejection('INVALID_LOGO')
        if dimensions is None and kind != b'IHDR': raise DomainRejection('INVALID_LOGO')
        if kind == b'IHDR':
            if dimensions is not None or size != 13: raise DomainRejection('INVALID_LOGO')
            w,h,depth,color,compression,filtration,interlace = struct.unpack('>IIBBBBB', data)
            if not (1 <= w <= 64 and 1 <= h <= 64 and w == h and depth == 8 and color in (2,6)
                    and compression == filtration == interlace == 0): raise DomainRejection('INVALID_LOGO')
            dimensions = w,h,3 if color == 2 else 4
        elif kind == b'IDAT': compressed += data
        elif kind == b'IEND':
            if size or pos+12 != len(raw): raise DomainRejection('INVALID_LOGO')
            ended = True
        elif kind[0] & 32 == 0: raise DomainRejection('INVALID_LOGO')
        pos += size+12
    if not ended or not compressed: raise DomainRejection('INVALID_LOGO')
    w,h,channels = dimensions
    limit = h*(1+w*channels)
    try:
        decoder = zlib.decompressobj()
        decoded = decoder.decompress(compressed, limit+1)
        if len(decoded) != limit or not decoder.eof or decoder.unused_data or decoder.unconsumed_tail:
            raise ValueError()
        if any(decoded[row*(1+w*channels)] > 4 for row in range(h)): raise ValueError()
    except (ValueError, zlib.error) as exc: raise DomainRejection('INVALID_LOGO') from exc
    return raw


def website(value):
    if value is None: return None
    if not isinstance(value, str) or len(value) > 512 or any(ord(c) < 33 for c in value):
        raise DomainRejection('INVALID_WEBSITE')
    try:
        url = urllib.parse.urlsplit(value)
        if (url.scheme != 'https' or not url.hostname or url.username or url.password or url.fragment or url.port not in (None,443)
                or '.' not in url.hostname or ':' in url.hostname or re.fullmatch(r'[0-9.]+',url.hostname)
                or not re.fullmatch(r'[A-Za-z0-9.-]+', url.hostname)):
            raise ValueError()
    except ValueError as exc: raise DomainRejection('INVALID_WEBSITE') from exc
    return value


def execute(db, op):
    from worker import domain
    require_keys(op, 'id', 'expected_revision', 'website', 'png_base64')
    store = domain.get(db, 'stores', op['id']); domain.revision(store, op['expected_revision'])
    url = website(op['website'])
    ref = None
    if op['png_base64'] is not None:
        if not isinstance(op['png_base64'], str) or len(op['png_base64']) > 10924:
            raise DomainRejection('INVALID_LOGO')
        try: raw = png(base64.b64decode(op['png_base64'], validate=True))
        except (ValueError, TypeError) as exc: raise DomainRejection('INVALID_LOGO') from exc
        digest = hashlib.sha256(raw).hexdigest()
        ref = dict(path='catalog/logo-'+digest+'.png', bytes=len(raw), sha256=digest)
        domain.put(db, 'logo_assets', dict(id=digest, png_base64=base64.b64encode(raw).decode()))
    store.update(website=url, logo=ref, revision=store['revision']+1)
    domain.put(db, 'stores', store)
    return store['revision']


def enable(db):
    from worker import domain
    if not domain.active(db): return
    marker = domain.objects(db, 'metadata')[0]
    capabilities = marker.get('capabilities', [])
    if 'store.logo.v1' in capabilities: return
    db.execute('BEGIN IMMEDIATE')
    try:
        marker['capabilities'] = list(dict.fromkeys(capabilities + ['store.logo.v1']))
        domain.put(db, 'metadata', marker)
        db.execute('UPDATE metadata SET state_version=state_version+1 WHERE singleton=1')
        db.execute('COMMIT')
    except Exception:
        db.execute('ROLLBACK')
        raise


def publish(db, adapter):
    from worker import domain
    # Only referenced immutable images. Metadata cannot precede verified bytes.
    for store in domain.objects(db, 'stores'):
        ref = store.get('logo')
        if ref is None: continue
        if not PATH.fullmatch(ref['path']): raise DomainRejection('INVALID_LOGO')
        row = db.execute("SELECT body FROM domain_objects WHERE kind='logo_assets' AND id=?", (ref['sha256'],)).fetchone()
        if row is None: raise DomainRejection('INVALID_LOGO')
        blob = json.loads(row[0])
        raw = png(base64.b64decode(blob['png_base64'], validate=True))
        if len(raw) != ref['bytes'] or hashlib.sha256(raw).hexdigest() != ref['sha256']:
            raise DomainRejection('INVALID_LOGO')
        parts = tuple(ref['path'].split('/'))
        from worker.processor import SyncError
        code, old, _ = adapter._req('GET', parts, max_response=MAX_BYTES)
        if code == 200 and old == raw: continue
        if code not in (200,404): raise SyncError('logo-read-failed')
        code, _, _ = adapter._req('PUT', parts, data=raw, max_response=0)
        if code not in (200,201,204): raise SyncError('logo-publish-failed')
        code, check, _ = adapter._req('GET', parts, max_response=MAX_BYTES)
        if code != 200 or check != raw: raise SyncError('logo-readback-failed')
