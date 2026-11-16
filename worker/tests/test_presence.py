"""Real SQLite/journal and server-time leases; no network/Nextcloud changes."""
from datetime import datetime, timezone, timedelta
import unittest
from worker.tests import test_domain as scenarios
from worker.domain import configure_owners, expire_presence
from worker.engine import process, state


ident = scenarios.ident

class PresenceTests(unittest.TestCase):
    send = scenarios.DomainTests.send
    data = scenarios.DomainTests.data
    add = scenarios.DomainTests.add
    start = scenarios.DomainTests.start
    trip = scenarios.DomainTests.trip
    open = scenarios.DomainTests.open
    live = scenarios.DomainTests.live
    buy = scenarios.DomainTests.buy
    finish = scenarios.DomainTests.finish
    tearDown = scenarios.DomainTests.tearDown

    def setUp(self):
        scenarios.DomainTests.setUp(self)
        configure_owners(self.db, {ident(90): 'user-a', ident(91): 'user-b'})
        self.add(); self.t = self.start()

    def heartbeat(self, device=90, active=True, **kw):
        return self.send('presence.update', device=device, trip_id=self.t, active=active, initials='AB', **kw)

    def test_two_independent_leases_and_leave(self):
        self.assertEqual(self.heartbeat()['status'], 'applied')
        self.assertEqual(self.heartbeat(91)['status'], 'applied')
        self.assertEqual({p['actor_user_id'] for p in self.data('presence')}, {'user-a', 'user-b'})
        self.heartbeat(active=False)
        self.assertEqual([p['actor_user_id'] for p in self.data('presence')], ['user-b'])

    def test_unbound_actor_cannot_claim_identity(self):
        self.assertEqual(self.heartbeat(92)['code'], 'PERMISSION_DENIED')
        self.assertEqual(self.heartbeat(actor_user_id='user-b')['code'], 'INVALID_OPERATION')
        self.assertEqual(self.data('presence'), [])

    def test_replay_keeps_original_lease_and_expires_without_touching_ack(self):
        self.heartbeat(); first = self.data('presence')[0]
        original_receipt, disposition = process(self.db, *self.last)
        self.assertEqual(disposition, 'DUPLICATE')
        self.assertEqual(self.data('presence')[0], first)
        before = state(self.db)
        expiry = datetime.fromisoformat(first['expires_at'])
        self.assertEqual(expire_presence(self.db, expiry - timedelta(seconds=1)), 0)
        self.assertEqual(expire_presence(self.db, expiry), 1)
        self.assertEqual(expire_presence(self.db, expiry + timedelta(seconds=1)), 0)
        after = state(self.db)
        self.assertEqual(after['state_version'], before['state_version'] + 1)
        self.assertEqual(after['processed_sequences'], before['processed_sequences'])
        self.assertEqual(after['data']['history'], before['data']['history'])

    def test_heartbeat_is_not_a_learning_event_and_does_not_change_trip_revision(self):
        trip = self.trip(self.t); before = self.data('history')
        self.heartbeat(); self.heartbeat()
        self.assertEqual(len(self.data('presence')), 1)
        self.assertEqual(self.trip(self.t), trip)
        self.assertEqual(self.data('history'), before)

    def test_owner_publication_advances_version_once_and_is_immutable(self):
        before = state(self.db)
        configure_owners(self.db, {ident(90): 'user-a'})
        self.assertEqual(state(self.db), before)
        configure_owners(self.db, {ident(92): 'user-c'})
        self.assertEqual(state(self.db)['state_version'], before['state_version'] + 1)
        marker = next(p for p in self.data('history') if p['record_type']=='dataset')
        self.assertEqual(marker['device_owners'][ident(92)], 'user-c')
        with self.assertRaises(ValueError): configure_owners(self.db, {ident(90): 'user-c'})

    def test_close_removes_presence_without_reopening_or_affecting_purchase(self):
        self.heartbeat(); self.buy(self.t); self.finish(self.t)
        purchases = self.data('purchased_entries')
        expire_presence(self.db, datetime.now(timezone.utc))
        self.assertEqual(self.data('presence'), [])
        self.assertEqual(self.data('purchased_entries'), purchases)
        self.assertEqual(self.heartbeat()['code'], 'TRIP_NOT_ACTIVE')

    def test_binding_before_catalog_activation_is_published_in_same_commit(self):
        from worker.engine import sqlite_db, canonical
        from pathlib import Path
        db = sqlite_db(Path(self.tmp.name)/'preactivation.sqlite3')
        try:
            configure_owners(db, {ident(94): 'user-prebound'})
            self.assertEqual(state(db)['state_version'], 0)
            envelope = dict(schema_version=1, device_id=ident(94), sequence=1, operation_id=ident(9999),
                client_created_at='2026-11-15T00:00:00Z', base_state_version=0,
                operation=dict(type='catalog.activate', expected_state_version=0))
            receipt, _ = process(db, canonical(envelope), ident(94), 1, ident(9999))
            self.assertEqual(receipt['status'], 'applied')
            marker = next(r for r in state(db)['data']['history'] if r['record_type']=='dataset')
            self.assertEqual(marker['device_owners'][ident(94)], 'user-prebound')
            self.assertEqual(state(db)['state_version'], 1)
        finally: db.close()

    def test_learning_cohort_is_prospective_and_never_claims_complete_imported_history(self):
        marker = next(p for p in self.data('history') if p['record_type']=='dataset')
        self.assertIn('learning.cohort.v1', marker['capabilities'])
        self.assertGreater(marker['learning_since_version'], 0)
        self.assertFalse(marker['planning_complete'])
        self.assertFalse(marker['purchases_complete'])
        watermark = marker['learning_since_version']
        configure_owners(self.db, {ident(93): 'user-d'})
        after = next(p for p in self.data('history') if p['record_type']=='dataset')
        self.assertEqual(after['learning_since_version'], watermark)
