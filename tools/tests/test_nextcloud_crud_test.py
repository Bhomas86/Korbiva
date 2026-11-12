"""Offline tests: no requests against the user's Nextcloud."""
import io
import sys
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import nextcloud_crud_test as probe


class FakeClient:
    pass


class Backend:
    def __init__(self, block_update=False, block_delete=False):
        self.rows = {}
        self.number = 50
        self.block_update = block_update
        self.block_delete = block_delete
        self.operations = []

    def send(self, client, method, route, payload=None):
        self.operations.append((client, method, route))
        if route == "tables/3/rows" and method == "POST":
            self.number += 1
            self.rows[self.number] = payload["data"]["44"]
            return 200, {"id": self.number, "tableId": 3}
        if route.startswith("rows/"):
            rid = int(route[5:])
            if rid not in self.rows:
                return 404, None
            if method == "GET":
                return 200, {"id": rid, "tableId": 3,
                             "data": [{"columnId": 44, "value": self.rows[rid]}]}
            if method == "PUT":
                if self.block_update and client == "B":
                    return 403, None
                self.rows[rid] = payload["data"]["44"]
                return 200, None
            if method == "DELETE":
                if self.block_delete and client == "B":
                    return 403, None
                del self.rows[rid]
                return 200, None
        raise AssertionError("Unexpected request " + str((method, route)))


class TestCrudProbe(unittest.TestCase):
    def test_rejects_table_one_and_two(self):
        for route in ("tables/1/rows", "tables/2/columns", "rows/abc"):
            with self.assertRaises(ValueError):
                probe.do(None, "POST", route, {})
        self.assertEqual(probe.TABLE_ID, 3)

    def test_connect_initializes_route_before_first_request(self):
        class BareClient:
            def __init__(self, base, username, password):
                self.base = base

        observed = []
        def fake_do(client, method, route, payload=None):
            observed.append((client.prefix, method, route))
            return 200, [{"id": 3}]

        with patch.object(probe.core, "Client", BareClient):
            with patch.object(probe, "do", fake_do):
                result = probe.connect("https://cloud.invalid", "alice", "secret")
        self.assertEqual(result.prefix, "apps/tables/api/1")
        self.assertEqual(observed, [("apps/tables/api/1", "GET", "tables")])

    def test_connect_falls_back_only_on_404(self):
        class BareClient:
            def __init__(self, base, username, password):
                self.base = base

        observed = []
        def fake_do(client, method, route, payload=None):
            observed.append(client.prefix)
            if len(observed) == 1:
                return 404, None
            return 200, [{"id": 3}]

        with patch.object(probe.core, "Client", BareClient):
            with patch.object(probe, "do", fake_do):
                result = probe.connect("https://cloud.invalid", "alice", "secret")
        self.assertEqual(result.prefix, "index.php/apps/tables/api/1")
        self.assertEqual(len(observed), 2)

    def test_column_check(self):
        col = [{"id": 44, "tableId": 3, "technicalName": probe.FIELD,
                "type": "text", "subtype": "line"}]
        with patch.object(probe, "do", return_value=(200, col)):
            self.assertEqual(probe.columns(FakeClient()), 44)
        with patch.object(probe, "do", return_value=(200, [])):
            self.assertIsNone(probe.columns(FakeClient()))
        with patch.object(probe, "do", return_value=(200, [{"id": 44, "tableId": 1}])):
            with self.assertRaises(RuntimeError):
                probe.columns(FakeClient())

    def test_empty_required(self):
        with patch.object(probe, "do", return_value=(200, [])):
            probe.empty(FakeClient())
        with patch.object(probe, "do", return_value=(200, [{"id": 10}])):
            with self.assertRaises(RuntimeError):
                probe.empty(FakeClient())

    def test_two_accounts_success_and_cleanup(self):
        backend = Backend()
        with patch.object(probe, "do", backend.send):
            with redirect_stdout(io.StringIO()):
                result = probe.test_cross("A", "B", 44, "Fake")
        self.assertTrue(result)
        self.assertEqual(backend.rows, {})
        self.assertTrue(all("tables/3/" in route or route.startswith("rows/")
                            for _, _, route in backend.operations))

    def test_missing_update_still_cleans_up(self):
        backend = Backend(block_update=True, block_delete=True)
        with patch.object(probe, "do", backend.send):
            with redirect_stdout(io.StringIO()):
                result = probe.test_cross("A", "B", 44, "Fake")
        self.assertFalse(result)
        self.assertEqual(backend.rows, {})

    def test_refuses_foreign_content(self):
        backend = Backend()
        backend.rows[51] = "UNRELATED_CONTENT"
        with patch.object(probe, "do", backend.send):
            with redirect_stdout(io.StringIO()):
                result = probe.cleanup(51, 44, ("KORBIVA_API_PROBE_ABC",), ("A", "B"))
        self.assertFalse(result)
        self.assertEqual(backend.rows[51], "UNRELATED_CONTENT")
        self.assertFalse(any(method == "DELETE" for _, method, _ in backend.operations))


if __name__ == "__main__":
    unittest.main()
