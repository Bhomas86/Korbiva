"""Synthetic AP13 projection, migration, crash and replay coverage."""
import copy
import json
import unittest
from datetime import datetime, timezone

from worker.engine import canonical
from worker.partitioned_snapshot import month_of, project
from worker.partitioned_transport import PartitionedTransport
from worker.partitioned_service import interval
from worker.processor import SyncError, operation_filename, run_once, snapshot_for
from worker.snapshot_resources import ResourceError, verify
from worker.tests import test_domain
from worker.tests.test_domain import ident
from worker.tests.test_processor import FakeDav

CLOCK = lambda: datetime(2026, 11, 17, tzinfo=timezone.utc)


class ResourceDav(FakeDav):
    def __init__(self):
        super().__init__()
        self.inbox = {ident(90): {}}
        self.resources = {}

    def _req(self, method, parts, data=None, headers=None, max_response=None):
        path = "/".join(parts)
        self.events.append(method + " " + path)
        if method == "GET":
            return (200, self.resources[path], {}) if path in self.resources else (404, b"", {})
        assert method == "PUT"
        self.resources[path] = data
        self.fail("resource-put")
        return 204, b"", {}


class PartitionedTests(unittest.TestCase):
    def setUp(self):
        self.lab = test_domain.DomainTests()
        self.lab.setUp()
        self.db = self.lab.db
        self.dav = ResourceDav()

    def tearDown(self):
        self.lab.tearDown()

    def projection(self):
        return project(snapshot_for(self.db, CLOCK))

    def test_retains_only_three_closed_and_all_active_with_purchase_sources(self):
        closed = []
        for _ in range(6):
            self.lab.add(); trip = self.lab.start(); self.lab.buy(trip); self.lab.finish(trip)
            closed.append(trip)
        self.lab.add(); active = self.lab.start(); self.lab.buy(active)
        current, resources = self.projection()
        self.assertEqual({t["id"] for t in current["data"]["trips"]}, set(closed[-3:] + [active]))
        archived_ids = {t["id"] for p, raw in resources.items()
                        if p.startswith("archive/") and p != "archive/index.json"
                        for t in json.loads(raw)["data"]["trips"]}
        self.assertEqual(archived_ids, set(closed))
        sources = {e["entry_id"] for e in current["data"]["entries"]}
        self.assertTrue(all(p["source_entry_id"] in sources for p in current["data"]["purchased_entries"]))
        self.assertEqual(len(self.lab.data("trips")), 7)  # DB remains complete

    def test_large_history_does_not_enlarge_current_and_old_month_hash_stays_stable(self):
        self.lab.add()
        full = snapshot_for(self.db, CLOCK)
        event = next(e for e in full["data"]["history"] if e.get("record_type") == "operation")
        for n in range(3600):
            e = copy.deepcopy(event)
            e.update(id=ident(100000+n), at="2026-05-01T00:00:00Z", state_version=n+100)
            full["data"]["history"].append(e)
        self.assertGreater(len(canonical(full)), 1024*1024)
        full["state_version"] = max(e.get("state_version", 0) for e in full["data"]["history"])
        current, resources = project(full)
        self.assertLess(len(canonical(current)), 1024*1024)
        other = copy.deepcopy(full); other["state_version"] += 1
        _, again = project(other)
        self.assertEqual(resources["archive/2026-05.json"], again["archive/2026-05.json"])
        for ref in json.loads(resources["archive/index.json"])["months"]:
            verify(ref, resources[ref["path"]])

    def test_bad_dates_block_instead_of_silently_losing_data(self):
        self.lab.add()
        full = snapshot_for(self.db, CLOCK)
        full["data"]["history"][-1]["at"] = None
        with self.assertRaisesRegex(ResourceError, "archive-date-required"):
            project(full)
        self.assertEqual(month_of("2026-11-01T00:30:00+02:00"), "2026-10")

    def test_initial_v1_upgrade_and_idle_poll_do_not_rewrite_resources(self):
        self.dav.snapshot = canonical(snapshot_for(self.db, CLOCK))
        adapter = PartitionedTransport(self.dav, self.db, CLOCK)
        self.assertTrue(run_once(self.db, adapter, CLOCK)["snapshot_published"])
        self.assertEqual(json.loads(self.dav.snapshot)["schema_version"], 2)
        before = list(self.dav.events)
        self.assertFalse(run_once(self.db, adapter, CLOCK)["snapshot_published"])
        self.assertEqual(self.dav.events, before)

    def test_crash_after_resource_put_retains_inbox_and_replays_same_journal(self):
        self.lab.add()
        raw, device, sequence, opid = self.lab.last
        filename = operation_filename(sequence, opid)
        self.dav.inbox[device][filename] = raw
        self.dav.fail_on = "resource-put"
        adapter = PartitionedTransport(self.dav, self.db, CLOCK)
        with self.assertRaises(SyncError):
            run_once(self.db, adapter, CLOCK)
        self.assertIn(filename, self.dav.inbox[device]); self.assertFalse(self.dav.receipts)
        result = run_once(self.db, PartitionedTransport(self.dav, self.db, CLOCK), CLOCK)
        self.assertEqual(result["duplicate"], 1); self.assertEqual(result["cleaned"], 1)
        state_at = self.dav.events.index("state")
        self.assertLess(state_at, self.dav.events.index("receipt"))
        self.assertLess(self.dav.events.index("receipt"), self.dav.events.index("delete"))

    def test_same_version_tamper_newer_cloud_and_ack_are_rejected(self):
        current, _ = self.projection()
        for change in (lambda x: x.update(state_version=x["state_version"]+1),
                       lambda x: x["processed_sequences"].update({ident(90): 999}),
                       lambda x: x["data"]["entries"].append({}),
                       lambda x: x.update(dataset=ident(555))):
            bad = copy.deepcopy(current); change(bad); self.dav.snapshot = canonical(bad)
            with self.assertRaises(SyncError):
                PartitionedTransport(self.dav, self.db, CLOCK).read_state()

    def test_restore_removes_final_archive_count_and_invalidates_learning(self):
        self.lab.add(); trip = self.lab.start(); self.lab.buy(trip); self.lab.finish(trip)
        self.lab.send("trip.restore", trip_id=trip, expected_revision=self.lab.trip(trip)["revision"])
        current, resources = self.projection()
        self.assertEqual(current["data"]["trips"][0]["state"], "active")
        index = json.loads(resources["archive/index.json"])
        self.assertGreater(index["invalidated_at_version"], 0)
        self.assertTrue(all(not json.loads(resources[r["path"]])["data"]["trips"] for r in index["months"]))

    def test_new_interval_accepts_one_second_rejects_bool_and_zero(self):
        self.assertEqual(interval(1), 1)
        for bad in (True, 0, 301, 0.5):
            with self.assertRaises(Exception): interval(bad)

    def test_rename_does_not_force_learning_but_new_planning_does(self):
        _, resources = self.projection()
        before = json.loads(resources["archive/index.json"])["learning_generation"]
        self.lab.send("store.rename", id=self.lab.store, expected_revision=1, name="Neuer Name")
        _, resources = self.projection()
        self.assertEqual(json.loads(resources["archive/index.json"])["learning_generation"], before)
        self.lab.add()
        _, resources = self.projection()
        self.assertNotEqual(json.loads(resources["archive/index.json"])["learning_generation"], before)

    def test_preflight_checks_existing_database_readonly_in_a_consistent_transaction(self):
        from worker.partitioned_service import execute
        self.dav.verify_folder = lambda *parts: True
        before = self.db.execute("SELECT count(*) FROM operations").fetchone()[0]
        cfg = dict(nextcloud={}, worker=dict(database=str(self.lab.path), devices=[ident(90)]),
                   safety=dict(test_only=True, allow_writes=False))
        result = execute(cfg, "check", transport=self.dav)
        self.assertEqual(result["database"], "lesend geprüft")
        self.assertEqual(self.db.execute("SELECT count(*) FROM operations").fetchone()[0], before)
        self.assertFalse(self.dav.events)

    def test_oversized_active_state_stops_before_any_resource_write(self):
        self.lab.add()
        full = snapshot_for(self.db, CLOCK)
        entry = full["data"]["entries"][0]
        full["data"]["entries"] = [dict(entry, entry_id=ident(100000+n)) for n in range(10000)]
        with self.assertRaisesRegex(ResourceError, "current-size-limit"):
            PartitionedTransport(self.dav, self.db, CLOCK).publish_state(canonical(full))
        self.assertFalse(self.dav.events)

    def test_conflicting_owner_config_stops_without_rebinding_or_publishing(self):
        from worker.partitioned_service import execute
        from worker.service import ConfigError
        from worker.domain import configure_owners
        device = ident(90)
        configure_owners(self.db, {device: "synthetic-original"})
        self.dav.verify_folder = lambda *parts: True
        cfg = dict(nextcloud={}, worker=dict(database=str(self.lab.path), devices=[device],
                                            device_owners={device: "synthetic-other"}),
                   safety=dict(test_only=True, allow_writes=True))
        with self.assertRaises(ConfigError):
            execute(cfg, "once", enable_writes=True, transport=self.dav)
        self.assertEqual(dict(self.db.execute("SELECT device_id,uid FROM device_owners")), {device: "synthetic-original"})
        self.assertFalse(self.dav.events)


if __name__ == "__main__":
    unittest.main()
