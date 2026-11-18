"""AP13 wire-v2 projection. SQLite remains complete; nothing is deleted.

Resources contain no publication timestamps: unchanged months keep their hash.
An undated legacy record blocks migration rather than being silently misplaced.
"""
from copy import deepcopy
from datetime import datetime, timezone
import hashlib

from worker.engine import canonical
from worker.snapshot_resources import ResourceError, describe, encode_current

CATALOG = ("stores", "products", "units")


def month_of(value):
    try:
        when = datetime.fromisoformat(value.replace("Z", "+00:00"))
        if when.tzinfo is None or when.utcoffset() is None:
            raise ValueError()
        when = when.astimezone(timezone.utc)
        return f"{when.year:04d}-{when.month:02d}"
    except (AttributeError, TypeError, ValueError, OverflowError) as exc:
        raise ResourceError("archive-date-required") from exc


def project(snapshot):
    """Return (compact current dict, ordered resource bytes), without I/O."""
    data = snapshot["data"]
    markers = [r for r in data["history"] if r.get("record_type") == "dataset"]
    if len(markers) != 1 or markers[0].get("model_version") != 1:
        raise ResourceError("active-dataset-required")
    dataset = markers[0]["id"]
    envelope = dict(schema_version=2, dataset=dataset)
    resources = {}
    catalog = dict(envelope, data={k: data[k] for k in CATALOG})
    resources["catalog/current.json"] = canonical(catalog)
    months = {}

    def bucket(month):
        return months.setdefault(month, dict(entries=[], trips=[], purchased_entries=[], history=[]))

    # Archive all dated historical events, including planning, renames and undo.
    for event in data["history"]:
        if event.get("record_type") != "dataset":
            bucket(month_of(event.get("at")))["history"].append(event)
    closed = [t for t in data["trips"] if t["state"] == "closed"]
    recent = sorted(closed, key=lambda t: (t["first_completion_ordinal"] or 0, t["id"]), reverse=True)[:3]
    current_ids = {t["id"] for t in data["trips"] if t["state"] == "active"} | {t["id"] for t in recent}
    # Ended-empty sessions have no final purchase, but retain their dated record.
    for trip in data["trips"]:
        if trip["state"] != "active":
            month = month_of(trip.get("finished_at") or trip.get("started_at"))
            bucket(month)["trips"].append(trip)
    entries = {e["entry_id"]: e for e in data["entries"]}
    trip_month = {t["id"]: m for m, b in months.items() for t in b["trips"]}
    for purchase in data["purchased_entries"]:
        if purchase["trip_id"] in trip_month:
            bucket(trip_month[purchase["trip_id"]])["purchased_entries"].append(purchase)
        elif purchase["trip_id"] not in current_ids:
            raise ResourceError("purchase-trip-required")
    archived_sources = {p["source_entry_id"] for b in months.values() for p in b["purchased_entries"]}
    visible_sources = {p["source_entry_id"] for p in data["purchased_entries"] if p["trip_id"] in current_ids}
    event_dates = {}
    for event in sorted((e for e in data["history"] if e.get("record_type") == "operation"), key=lambda e: e["state_version"]):
        for e in event.get("after_entries", []) + event.get("before_entries", []):
            event_dates[e["entry_id"]] = event.get("at")
    for entry in entries.values():
        if entry["removed"] and entry["entry_id"] not in archived_sources | visible_sources:
            bucket(month_of(event_dates.get(entry["entry_id"])))["entries"].append(entry)
    for month, b in sorted(months.items()):
        needed = {p["source_entry_id"] for p in b["purchased_entries"]}
        if not needed <= entries.keys():
            raise ResourceError("purchase-source-required")
        needed.update(e["entry_id"] for e in b["entries"])
        b["entries"] = [entries[k] for k in sorted(needed)]
        path = "archive/" + month + ".json"
        resources[path] = canonical(dict(envelope, month=month, data=b))
    refs = [describe(p, raw) for p, raw in resources.items() if p.startswith("archive/")]
    # The index digest is the history generation; dataset marker changes also
    # invalidate learning (ownership/cohort/completeness).
    events = [e for e in data["history"] if e.get("record_type") == "operation"]
    corrections = [e["state_version"] for e in events if e.get("operation", {}).get("type") in
                   ("planning.undo", "trip.restore", "trip.undo_group", "trip.return_partial")]
    learning_events = [e for e in events if e.get("planning_capture") is True or
                       e.get("operation", {}).get("type") in ("planning.undo", "trip.start")]
    final_ids = {t["id"] for t in closed}
    learning_marker = deepcopy(markers[0])
    # Logo support changes neither the learning cohort nor purchase history.
    if 'store.logo.v1' in learning_marker.get('capabilities', []):
        learning_marker['capabilities'] = [c for c in learning_marker['capabilities'] if c != 'store.logo.v1']
        if not learning_marker['capabilities']: learning_marker.pop('capabilities')
    learning = dict(marker=learning_marker, history=learning_events, trips=closed,
                    purchased_entries=[p for p in data["purchased_entries"] if p["trip_id"] in final_ids])
    index = dict(envelope, marker=markers[0], months=refs,
                 learning_generation=hashlib.sha256(canonical(learning)).hexdigest(),
                 invalidated_at_version=max(corrections, default=0))
    resources["archive/index.json"] = canonical(index)
    purchases = [p for p in data["purchased_entries"] if p["trip_id"] in current_ids]
    needed = {p["source_entry_id"] for p in purchases}
    needed.update(e["entry_id"] for e in data["entries"] if not e["removed"])
    if not needed <= entries.keys():
        raise ResourceError("purchase-source-required")
    latest_planning = {}
    for event in sorted(events, key=lambda e: e["state_version"]):
        if event.get("operation", {}).get("type", "").startswith("entry."):
            latest_planning[event.get("actor_user_id") or event["device_id"]] = event
    current_data = dict(entries=[entries[k] for k in sorted(needed)],
                        trips=[t for t in data["trips"] if t["id"] in current_ids],
                        purchased_entries=purchases, history=markers + list(latest_planning.values()),
                        presence=[p for p in data["presence"] if p["trip_id"] in current_ids])
    current = dict(envelope, state_version=snapshot["state_version"],
                   generated_at=snapshot["generated_at"],
                   processed_sequences=deepcopy(snapshot["processed_sequences"]),
                   data=current_data,
                   resources={"catalog": describe("catalog/current.json", resources["catalog/current.json"]),
                              "archive_index": describe("archive/index.json", resources["archive/index.json"])})
    encode_current(current)
    return current, resources
