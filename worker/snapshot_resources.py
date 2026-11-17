"""Bounded resource references for the opt-in AP13 snapshot contract.

This module is a building block only. It does not enable wire v2, change SQLite,
publish files, replace the existing worker transport or migrate client outboxes.
"""
import hashlib
import hmac
import re

from worker.engine import canonical

CURRENT_MAX_BYTES = 1024 * 1024
RESOURCE_MAX_BYTES = 4 * 1024 * 1024
SHA256 = re.compile(r"[0-9a-f]{64}\Z")
MONTH = re.compile(r"archive/([0-9]{4})-(0[1-9]|1[0-2])\.json\Z")
FIXED_RESOURCES = frozenset(("catalog/current.json", "archive/index.json"))


class ResourceError(ValueError):
    """Fixed error codes only; never include private paths or payloads."""


def validate_path(path):
    if type(path) is not str:
        raise ResourceError("invalid-resource-path")
    if path in FIXED_RESOURCES:
        return path
    match = MONTH.fullmatch(path)
    if match and int(match.group(1)) >= 1:
        return path
    raise ResourceError("invalid-resource-path")


def validate_reference(reference):
    if type(reference) is not dict or set(reference) != {"path", "bytes", "sha256"}:
        raise ResourceError("invalid-resource-reference")
    validate_path(reference["path"])
    size = reference["bytes"]
    digest = reference["sha256"]
    if type(size) is not int or not 1 <= size <= RESOURCE_MAX_BYTES:
        raise ResourceError("invalid-resource-size")
    if type(digest) is not str or SHA256.fullmatch(digest) is None:
        raise ResourceError("invalid-resource-digest")
    return reference.copy()


def describe(path, payload):
    validate_path(path)
    if type(payload) is not bytes:
        raise ResourceError("invalid-resource-payload")
    if not 1 <= len(payload) <= RESOURCE_MAX_BYTES:
        raise ResourceError("resource-size-limit")
    return {"path": path, "bytes": len(payload),
            "sha256": hashlib.sha256(payload).hexdigest()}


def verify(reference, payload):
    checked = validate_reference(reference)
    if type(payload) is not bytes:
        raise ResourceError("invalid-resource-payload")
    if len(payload) != checked["bytes"]:
        raise ResourceError("resource-size-mismatch")
    if not hmac.compare_digest(hashlib.sha256(payload).hexdigest(), checked["sha256"]):
        raise ResourceError("resource-digest-mismatch")
    return payload


def encode_current(value):
    """Check only the envelope version/byte budget, not the full v2 schema."""
    if (type(value) is not dict or type(value.get("schema_version")) is not int
            or value["schema_version"] != 2):
        raise ResourceError("unsupported-current-version")
    result = canonical(value)
    if len(result) > CURRENT_MAX_BYTES:
        raise ResourceError("current-size-limit")
    return result


def measure_sections(snapshot):
    """Numeric-only size baseline; never include IDs, names or payload fragments."""
    sections = ("stores", "products", "units", "entries", "trips",
                "purchased_entries", "history", "presence")
    if (type(snapshot) is not dict or type(snapshot.get("data")) is not dict
            or any(type(snapshot["data"].get(key)) is not list for key in sections)):
        raise ResourceError("invalid-size-baseline")
    data = snapshot["data"]
    return {
        "snapshot_bytes": len(canonical(snapshot)),
        "sections": {
            key: {"bytes": len(canonical(data[key])), "items": len(data[key])}
            for key in sections
        },
    }
