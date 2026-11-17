"""The benchmark peer overrides base initialization and retains legacy FakeDav."""
import unittest
from tools.tests.beta_speed_peer import BenchPeer, A
from worker.processor import operation_filename


class PeerCompatibilityTests(unittest.TestCase):
    def test_legacy_benchmark_receipts_state_tick_and_restart_do_not_require_v2_resources(self):
        peer = BenchPeer()
        try:
            path = "receipts/" + A + "/" + operation_filename(1, "a" * 32)
            self.assertEqual(peer.handle(dict(action="http", method="GET", path=path, device=A))["status"], 404)
            before = peer.handle(dict(action="state"))
            self.assertEqual(before["resources"], {})
            self.assertEqual(before["cloud"]["schema_version"], 1)
            peer.handle(dict(action="tick"))
            peer.handle(dict(action="restart"))
            after = peer.handle(dict(action="state"))
            self.assertEqual(after["journal_count"], before["journal_count"])
            self.assertEqual(after["database"]["processed_sequences"], before["database"]["processed_sequences"])
        finally:
            peer.close()
