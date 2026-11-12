"""Pure offline tests of the integrated Korbiva lock and Tables journal suite."""
import io
import sys
import threading
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import nextcloud_resilience_test as sut


class Client:
    def __init__(self, name):
        self.name = name


class LeaseFake:
    def __init__(self, client, url, label):
        self.client, self.url, self.label = client, url, label

    def __enter__(self):
        return self

    def verify(self):
        return True

    def __exit__(self, *args):
        return False


class TableBackend:
    def __init__(self):
        self.rows = {}
        self.counter = 60
        self.writes = []

    def request(self, client, method, route, payload=None):
        self.writes.append((client.name, method, route))
        if (method, route) == ("GET", "tables/3/rows?limit=100&offset=0"):
            return 200, [self.to_row(rid, val) for rid, val in self.rows.items()]
        if (method, route) == ("POST", "tables/3/rows"):
            self.counter += 1
            self.rows[self.counter] = payload["data"]["9"]
            return 200, self.to_row(self.counter, self.rows[self.counter])
        if route.startswith("rows/"):
            rid = int(route.split("/")[-1])
            if rid not in self.rows:
                return 404, None
            if method == "GET":
                return 200, self.to_row(rid, self.rows[rid])
            if method == "PUT":
                self.rows[rid] = payload["data"]["9"]
                return 200, self.to_row(rid, self.rows[rid])
            if method == "DELETE":
                del self.rows[rid]
                return 200, None
        raise AssertionError("Unexpected request: " + str((method, route)))

    @staticmethod
    def to_row(rid, value):
        return {"id": rid, "tableId": 3,
                "data": [{"columnId": 9, "value": value}]}


class ResilienceTests(unittest.TestCase):
    def test_lock_diagnostics_type_and_owner_masking(self):
        payload = b'''<d:multistatus xmlns:d="DAV:" xmlns:nc="http://nextcloud.org/ns">
        <d:response><d:propstat><d:prop>
          <nc:lock>true</nc:lock>
          <nc:lock-owner-type>1</nc:lock-owner-type>
          <nc:lock-owner>private-user-name</nc:lock-owner>
          <nc:lock-owner-editor>text</nc:lock-owner-editor>
          <nc:lock-timeout>0</nc:lock-timeout>
          <nc:lock-token>SENSITIVE_NEVER_LOG</nc:lock-token>
        </d:prop><d:status>HTTP/1.1 200 OK</d:status>
        </d:propstat></d:response></d:multistatus>'''
        with patch.object(sut.dav, "request",
                          return_value=sut.dav.Result(207, {}, payload)):
            output = sut.lock_diagnostics(Client("A"), "safe-url", "private-user-name")
        self.assertIn("App-/Editor-Sperre", output)
        self.assertIn("eigenes Konto", output)
        self.assertIn("unbefristet", output)
        self.assertNotIn("SENSITIVE_NEVER_LOG", output)
        self.assertNotIn("private-user-name", output)

    def test_empty_nc_lock_is_reported_as_unlocked(self):
        payload = b'''<d:multistatus xmlns:d="DAV:" xmlns:nc="http://nextcloud.org/ns">
          <d:response><d:propstat>
          <d:prop><nc:lock/><nc:lock-owner-type/><nc:lock-owner/>
             <nc:lock-timeout/></d:prop>
          <d:status>HTTP/1.1 200 OK</d:status>
          </d:propstat></d:response></d:multistatus>'''
        with patch.object(sut.dav, "request",
                          return_value=sut.dav.Result(207, {}, payload)):
            output = sut.lock_diagnostics(Client("A"), "safe-url", "owner-A")
        self.assertIn("Sperre=nein", output)
        self.assertIn("Typ=entfällt", output)

    def test_missing_nc_lock_is_not_assumed_unlocked(self):
        payload = b'''<d:multistatus xmlns:d="DAV:" xmlns:nc="http://nextcloud.org/ns">
          <d:response><d:propstat>
          <d:prop><nc:lock-owner/></d:prop>
          <d:status>HTTP/1.1 200 OK</d:status>
          </d:propstat></d:response></d:multistatus>'''
        with patch.object(sut.dav, "request",
                          return_value=sut.dav.Result(207, {}, payload)):
            output = sut.lock_diagnostics(Client("A"), "safe-url", "owner-A")
        self.assertIn("Sperre=unbekannt", output)

    def test_lock_diagnostics_unavailable_response(self):
        with patch.object(sut.dav, "request",
                          return_value=sut.dav.Result(403, {}, b"")):
            self.assertIn("HTTP 403", sut.lock_diagnostics(Client("A"), "safe-url", "own"))

    def test_401_reports_exact_account_without_touching_files(self):
        with patch.object(sut.dav, "current_uid",
                          side_effect=RuntimeError(
                              "Nextcloud-Benutzer-ID nicht abrufbar: HTTP 401")):
            with self.assertRaisesRegex(RuntimeError, "Thomas: HTTP 401"):
                sut.confirmed_uid(Client("A"), "Thomas")
            with self.assertRaisesRegex(RuntimeError, "Test-User: HTTP 401"):
                sut.confirmed_uid(Client("B"), "Test-User")

    def test_confirmed_uid_returns_actual_uid(self):
        with patch.object(sut.dav, "current_uid", return_value="Thomas"):
            self.assertEqual(sut.confirmed_uid(Client("A"), "Thomas"),
                             "Thomas")

    def test_write_mode_refuses_to_start_after_live_double_lock(self):
        with patch.object(sys, "argv", ["probe.py", "--execute"]):
            with patch("builtins.input", side_effect=AssertionError("No credentials requested")):
                with redirect_stdout(io.StringIO()):
                    with self.assertRaisesRegex(RuntimeError, "Schreibtests vorläufig gesperrt"):
                        sut.main()

    def test_only_approved_table_and_rows(self):
        for method, route in (
            ("POST", "tables/1/rows"),
            ("GET", "tables/2/rows"),
            ("POST", "tables/3/columns"),
            ("DELETE", "tables/3/rows"),
            ("POST", "rows/5"),
            ("GET", "rows/not-an-id"),
        ):
            with self.subTest(method=method, route=route):
                with self.assertRaises(RuntimeError):
                    sut.safe_table_request(None, method, route)
        self.assertEqual(sut.TABLE_ID, 3)

    def test_wrong_column_fails_closed(self):
        values = [
            [{"id": 9, "tableId": 3, "type": "text", "technicalName": "other"}],
            [{"id": 9, "tableId": 1, "type": "text", "technicalName": sut.FIELD}],
            [],
            [{"id": 9, "tableId": 3, "type": "text",
              "technicalName": sut.FIELD}] * 2
        ]
        for v in values:
            with patch.object(sut, "safe_table_request", return_value=(200, v)):
                with self.assertRaises(RuntimeError):
                    sut.column_id(Client("A"))
        good = [{"id": 9, "tableId": 3, "type": "text", "technicalName": sut.FIELD}]
        with patch.object(sut, "safe_table_request", return_value=(200, good)):
            self.assertEqual(sut.column_id(Client("A")), 9)

    def test_other_rows_prevent_journal_and_cleanup(self):
        backend = TableBackend()
        backend.rows[99] = "PRIVATE_DATA"
        with patch.object(sut, "safe_table_request", backend.request):
            with self.assertRaises(RuntimeError):
                sut.classify_rows(Client("A"), 9, "KORBIVA_RESILIENCE_test")
            with patch.object(sut, "Lease", LeaseFake):
                with self.assertRaises(RuntimeError):
                    sut.clean_op(Client("A"), "url", 9, "KORBIVA_RESILIENCE_test")
        self.assertEqual(backend.rows[99], "PRIVATE_DATA")
        self.assertFalse(any(method == "DELETE" for _, method, _ in backend.writes))

    def test_duplicate_rows_are_detected(self):
        backend = TableBackend()
        marker = "KORBIVA_RESILIENCE_test"
        backend.rows[50] = marker + ":D"
        backend.rows[51] = marker + ":D"
        with patch.object(sut, "safe_table_request", backend.request):
            with self.assertRaisesRegex(RuntimeError, "Doppelte"):
                sut.classify_rows(Client("A"), 9, marker)

    def test_refresh_failure_blocks_creating_test_row(self):
        c = Client("A")
        lease = sut.Lease(c, "url", "Test")
        lease.token = "<valid>"
        with patch.object(sut, "refresh", return_value=423):
            with patch.object(sut, "safe_table_request") as req:
                with self.assertRaisesRegex(RuntimeError, "Fail-closed"):
                    sut.create_owned_row(c, 9, "MARK", lease)
                req.assert_not_called()

    def test_unlock_error_is_hard_failure(self):
        c = Client("A")
        with patch.object(sut.dav, "acquire", return_value=(200, "<secret>")):
            with patch.object(sut.dav, "release", return_value=500):
                with self.assertRaisesRegex(RuntimeError, "UNLOCK"):
                    with sut.Lease(c, "url", "Test"):
                        pass

    def test_races_only_one_wins(self):
        state = {"locked": False}
        mutex = threading.Lock()
        def fake_acquire(client, url):
            with mutex:
                if state["locked"]:
                    return 423, None
                state["locked"] = True
                return 200, "<token>"
        def fake_release(client, url, token):
            with mutex:
                state["locked"] = False
            return 204
        with patch.object(sut.dav, "acquire", fake_acquire), \
             patch.object(sut.dav, "release", fake_release), \
             patch.object(sut.dav, "props", return_value=(1060270, False)), \
             redirect_stdout(io.StringIO()):
            sut.lock_race(Client("A"), Client("B"), "a", "b", 10)
        self.assertFalse(state["locked"])

    def test_two_concurrent_winners_fail_and_unlock(self):
        unlocked = []
        def fake_acquire(client, url):
            return 200, "<token-" + client.name + ">"
        def fake_release(client, url, token):
            unlocked.append(token)
            return 204
        with patch.object(sut.dav, "acquire", fake_acquire), \
             patch.object(sut.dav, "release", fake_release), \
             patch.object(sut.dav, "current_uid", return_value="mock-user"), \
             patch.object(sut, "lock_diagnostics", return_value="mock status"), \
             redirect_stdout(io.StringIO()):
            with self.assertRaisesRegex(RuntimeError, "Exklusivität"):
                sut.lock_race(Client("A"), Client("B"), "a", "b", 1)
        self.assertEqual(set(unlocked), {"<token-A>", "<token-B>"})

    def test_failed_race_unlock_reports_http_without_printing_token(self):
        stream = io.StringIO()
        with patch.object(sut.dav, "acquire", side_effect=[
                (200, "<secret-123>"), (423, None)]):
            with patch.object(sut.dav, "release", return_value=400):
                with patch.object(sut.dav, "current_uid", return_value="mock-user"):
                    with patch.object(sut, "lock_diagnostics",
                                      return_value="Typ=2, Besitzer=eigenes Konto"):
                        with redirect_stdout(stream):
                            with self.assertRaisesRegex(
                                    RuntimeError, "UNLOCK HTTP 400"):
                                sut.lock_race(Client("A"), Client("B"), "a", "b", 1)
        out = stream.getvalue()
        self.assertIn("HTTP 400", out)
        self.assertIn("Runde 1", out)
        self.assertNotIn("secret-123", out)

    def test_race_reports_stale_lock_even_after_204(self):
        stream = io.StringIO()
        with patch.object(sut.dav, "acquire", side_effect=[
                (200, "<secret>"), (423, None)]):
            with patch.object(sut.dav, "release", return_value=204):
                with patch.object(sut.dav, "props", return_value=(1060270, True)):
                    with patch.object(sut.dav, "current_uid",
                                      return_value="mock-user"):
                        with patch.object(sut, "lock_diagnostics",
                                          return_value="Sperre=true"):
                            with redirect_stdout(stream):
                                with self.assertRaisesRegex(
                                        RuntimeError, "weiterhin gesperrt"):
                                    sut.lock_race(Client("A"), Client("B"),
                                                  "a", "b", 1)
        self.assertNotIn("<secret>", stream.getvalue())

    def test_refresh_and_exclusive_lock_both_directions(self):
        release = []
        with patch.object(sut.dav, "acquire", side_effect=[
              (200, "<tA>"), (423, None), (200, "<tB>"), (423, None)]):
            with patch.object(sut.dav, "release", side_effect=
                              lambda client, url, token: release.append(token) or 204):
                with patch.object(sut, "refresh", return_value=200):
                    with redirect_stdout(io.StringIO()):
                        sut.refresh_test(Client("A"), Client("B"), "a", "b")
        self.assertEqual(release, ["<tA>", "<tB>"])

    def test_infinite_expiry_is_skip_not_success(self):
        released = []
        with patch.object(sut.dav, "request", return_value=
                          sut.dav.Result(200, {"Lock-Token": "<token>"}, b"")):
            with patch.object(sut, "get_lock_timeout", return_value=0):
                with patch.object(sut.dav, "release", side_effect=lambda *args:
                                  released.append(True) or 204):
                    with redirect_stdout(io.StringIO()):
                        self.assertEqual(
                            sut.expiry_test(Client("A"), Client("B"), "a", "b", 40),
                            "SKIP")
        self.assertEqual(released, [True])

    def test_finite_expiry_can_be_reacquired(self):
        released = []
        with patch.object(sut.dav, "request", return_value=
                          sut.dav.Result(200, {"Lock-Token": "<first>"}, b"")):
            with patch.object(sut, "get_lock_timeout", return_value=3):
                with patch.object(sut.time, "sleep"):
                    with patch.object(sut.dav, "acquire", return_value=(200, "<second>")):
                        with patch.object(sut.dav, "release", side_effect=lambda *args:
                                          released.append(args[-1]) or 204):
                            with redirect_stdout(io.StringIO()):
                                self.assertEqual(sut.expiry_test(
                                    Client("A"), Client("B"), "a", "b", 40), "PASS")
        self.assertEqual(released, ["<second>"])

    def test_journal_recovery_and_idempotency_all_scenarios(self):
        backend = TableBackend()
        a, b = Client("A"), Client("B")
        with patch.object(sut, "safe_table_request", backend.request):
            with patch.object(sut, "Lease", LeaseFake):
                with redirect_stdout(io.StringIO()):
                    sut.journal_test(a, b, "a", "b", 9, "mocks")
        self.assertEqual(backend.rows, {})
        creates = [x for x in backend.writes if x[1] == "POST"]
        self.assertEqual(len(creates), 6)  # exactly one intent + one data per scenario
        self.assertEqual(len([x for x in backend.writes if x[1] == "DELETE"]), 6)

    def test_terminated_process_lock_token_rescued_without_leak(self):
        class FakeRecv:
            def poll(self, timeout):
                return True
            def recv(self):
                return (200, "<worker-secret>")
            def close(self):
                pass
        class FakeSend:
            def close(self):
                pass
        class FakeChild:
            def __init__(self, **kwargs):
                self.alive = True
            def start(self):
                pass
            def terminate(self):
                self.alive = False
            def join(self, timeout=None):
                pass
            def is_alive(self):
                return self.alive
        class FakeCtx:
            def Pipe(self, duplex):
                self.duplex = duplex
                return FakeRecv(), FakeSend()
            def Process(self, **kwargs):
                return FakeChild(**kwargs)
        class ParentClient:
            base = "https://example.invalid"
            auth = "Basic local-test-only"
        released = []
        with patch.object(sut.multiprocessing, "get_context", return_value=FakeCtx()):
            with patch.object(sut.dav, "acquire", side_effect=[
                  (423, None), (200, "<new-lock>")]):
                with patch.object(sut.dav, "release", side_effect=lambda c, u, t:
                                  released.append(t) or 204):
                    with redirect_stdout(io.StringIO()):
                        self.assertEqual(sut.killed_process_test(
                            ParentClient(), Client("B"), "urlA", "urlB"), "PASS")
        self.assertEqual(released, ["<worker-secret>", "<new-lock>"])

    def test_simultaneous_same_operation_is_deduplicated(self):
        backend = TableBackend()
        lock = threading.Lock()

        class ExclusiveLease:
            def __init__(self, client, url, label):
                self.client = client
            def __enter__(self):
                if not lock.acquire(blocking=False):
                    raise RuntimeError("Transaktion: LOCK fehlgeschlagen HTTP 423")
                return self
            def verify(self):
                return True
            def __exit__(self, *args):
                lock.release()
                return False

        with patch.object(sut, "safe_table_request", backend.request):
            with patch.object(sut, "Lease", ExclusiveLease):
                with redirect_stdout(io.StringIO()):
                    sut.concurrent_journal_test(Client("A"), Client("B"),
                                                "a", "b", 9, "simulated")
        self.assertEqual(backend.rows, {})
        self.assertEqual(len([x for x in backend.writes if x[1] == "POST"]), 2)
        self.assertEqual(len([x for x in backend.writes if x[1] == "DELETE"]), 2)

    def test_simulated_abandoned_owner_is_labelled_and_cleaned(self):
        with patch.object(sut.dav, "acquire", side_effect=[
              (200, "<A>"), (423, None), (200, "<B>")]):
            with patch.object(sut.dav, "release", return_value=204):
                with redirect_stdout(io.StringIO()):
                    sut.abandoned_owner_test(Client("A"), Client("B"), "a", "b")

    def test_wrong_row_marker_rejects_delete(self):
        backend = TableBackend()
        backend.rows[45] = "NOT_MINE"
        item = backend.to_row(45, "NOT_MINE")
        with patch.object(sut, "safe_table_request", backend.request):
            with self.assertRaisesRegex(RuntimeError, "Fremde"):
                sut.safe_delete_row(Client("A"), 9, item, LeaseFake(None, "", ""),
                                    sut.PREFIX)
        self.assertIn(45, backend.rows)


if __name__ == "__main__":
    unittest.main()
