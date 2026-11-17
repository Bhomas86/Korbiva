"""AP13 resource checks; synthetic data only, no network or live database."""
import hashlib
import unittest

from worker import snapshot_resources as resources


class ResourceTests(unittest.TestCase):
    def test_reference_uses_exact_transferred_bytes(self):
        payload = '{"name":"Teststück"}'.encode("utf-8")
        reference = resources.describe("catalog/current.json", payload)
        self.assertEqual(reference["bytes"], len(payload))
        self.assertEqual(reference["sha256"], hashlib.sha256(payload).hexdigest())
        self.assertIs(resources.verify(reference, payload), payload)

    def test_same_length_changed_payload_is_rejected(self):
        reference = resources.describe("archive/2026-11.json", b'{"x":1}')
        with self.assertRaisesRegex(resources.ResourceError, "^resource-digest-mismatch$"):
            resources.verify(reference, b'{"x":2}')

    def test_truncated_payload_is_rejected(self):
        reference = resources.describe("archive/index.json", b'{"months":[]}')
        with self.assertRaisesRegex(resources.ResourceError, "^resource-size-mismatch$"):
            resources.verify(reference, b"{}")

    def test_paths_are_fixed_roles_or_valid_months(self):
        for path in ("catalog/current.json", "archive/index.json",
                     "archive/2026-11.json", "archive/2026-10.json"):
            self.assertEqual(resources.validate_path(path), path)
        for path in ("https://private.invalid/data", "../catalog/current.json",
                     "/catalog/current.json", "archive/2026-13.json",
                     "archive/2026-00.json", "archive/0000-01.json",
                     "archive/2026-1.json", "archive/2026-11.json?x=1",
                     "archive/2026-11.json\n", "archive/%2e%2e/x",
                     "archive\\2026-11.json", "inbox/device/file.json",
                     "state/current.json", None):
            with self.subTest(path=path), self.assertRaises(resources.ResourceError):
                resources.validate_path(path)

    def test_reference_shape_sizes_and_digest_are_strict(self):
        valid = resources.describe("catalog/current.json", b"{}")
        changes = ({"bytes": True}, {"bytes": 2.0}, {"bytes": 0},
                   {"bytes": resources.RESOURCE_MAX_BYTES + 1},
                   {"sha256": "f" * 63}, {"sha256": "F" * 64},
                   {"sha256": "f" * 64 + "\n"})
        for change in changes:
            with self.subTest(change=change), self.assertRaises(resources.ResourceError):
                resources.validate_reference(dict(valid, **change))
        with self.assertRaises(resources.ResourceError):
            resources.validate_reference(dict(valid, url="https://private.invalid"))
        with self.assertRaises(resources.ResourceError):
            resources.validate_reference({key: val for key, val in valid.items() if key != "bytes"})

    def test_resource_limit_is_bounded_at_exact_boundary(self):
        raw = b"x" * resources.RESOURCE_MAX_BYTES
        reference = resources.describe("archive/2026-11.json", raw)
        self.assertIs(resources.verify(reference, raw), raw)
        with self.assertRaisesRegex(resources.ResourceError, "^resource-size-limit$"):
            resources.describe("archive/2026-11.json", raw + b"x")
        with self.assertRaises(resources.ResourceError):
            resources.describe("archive/index.json", b"")

    def test_current_budget_counts_utf8_bytes(self):
        value = {"schema_version": 2, "text": "x"}
        empty = resources.encode_current(value)
        value["text"] = "x" * (resources.CURRENT_MAX_BYTES - len(empty) + 1)
        self.assertEqual(len(resources.encode_current(value)), resources.CURRENT_MAX_BYTES)
        value["text"] += "ä"
        with self.assertRaisesRegex(resources.ResourceError, "^current-size-limit$"):
            resources.encode_current(value)

    def test_versions_cannot_be_silently_downgraded(self):
        for version in (1, 3, True, 2.0, "2"):
            with self.subTest(version=version), self.assertRaises(resources.ResourceError):
                resources.encode_current({"schema_version": version})

    def test_error_text_does_not_echo_external_data(self):
        private = "https://private.invalid/secret"
        with self.assertRaises(resources.ResourceError) as raised:
            resources.describe(private, b"private-payload")
        self.assertNotIn(private, str(raised.exception))
        self.assertNotIn("private-payload", str(raised.exception))


    def test_size_baseline_reports_only_counts_and_bytes(self):
        kinds = ("stores", "products", "units", "entries", "trips",
                 "purchased_entries", "history", "presence")
        snapshot = {"data": {key: [] for key in kinds}}
        snapshot["data"]["products"] = [{"id": "private-id", "name": "private-name"}]
        measured = resources.measure_sections(snapshot)
        self.assertEqual(measured["snapshot_bytes"], len(resources.canonical(snapshot)))
        self.assertEqual(measured["sections"]["products"]["items"], 1)
        self.assertEqual(measured["sections"]["stores"]["bytes"], 2)
        self.assertNotIn("private-id", str(measured))
        self.assertNotIn("private-name", str(measured))

    def test_incomplete_size_baseline_is_rejected(self):
        with self.assertRaisesRegex(resources.ResourceError, "^invalid-size-baseline$"):
            resources.measure_sections({"data": {"products": []}})


if __name__ == "__main__":
    unittest.main()
