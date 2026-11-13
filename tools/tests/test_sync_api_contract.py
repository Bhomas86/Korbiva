"""Korbiva sync-v1 fixture contract checks; no network and no real credentials."""
import json
from pathlib import Path
import re
import unittest

ROOT = Path(__file__).resolve().parents[2]
FIX = ROOT / "contracts" / "sync-v1"
HEX32 = re.compile(r"^[0-9a-f]{32}$")
DECIMAL = re.compile(r"^-?(?:0|[1-9][0-9]*)(?:\.[0-9]+)?$")


def read(name):
    return json.loads((FIX / name).read_text(encoding="utf-8"))


class ContractTests(unittest.TestCase):
    def test_fixtures_present(self):
        self.assertTrue((FIX / "mutation.entry-quantity-adjust.json").is_file())
        self.assertTrue((FIX / "snapshot.current.json").is_file())
        self.assertTrue((FIX / "receipt.applied.json").is_file())
        self.assertTrue((FIX / "receipt.rejected.json").is_file())

    def test_version_one_across_all_fixtures(self):
        for f in FIX.glob("*.json"):
            with self.subTest(fixture=f.name):
                self.assertEqual(json.loads(f.read_text(encoding="utf-8"))["schema_version"], 1)

    def test_mutation_has_stable_uuid_and_integer_sequence(self):
        p = read("mutation.entry-quantity-adjust.json")
        self.assertEqual(set(p), {
            "schema_version", "operation_id", "device_id", "sequence",
            "client_created_at", "base_state_version", "operation",
        })
        self.assertRegex(p["device_id"], HEX32)
        self.assertRegex(p["operation_id"], HEX32)
        self.assertEqual(type(p["sequence"]), int)
        self.assertGreater(p["sequence"], 0)
        self.assertEqual(p["base_state_version"], 112)
        self.assertRegex(p["operation"]["entry_id"], HEX32)
        self.assertRegex(p["operation"]["unit_id"], HEX32)
        self.assertEqual(p["operation"]["type"], "entry.quantity.adjust")
        self.assertRegex(p["operation"]["delta"], DECIMAL)
        self.assertNotIsInstance(p["operation"]["delta"], (float, int))

    def test_snapshot_is_fully_confirmed_projection(self):
        s = read("snapshot.current.json")
        self.assertEqual(type(s["state_version"]), int)
        self.assertEqual(s["state_version"], 113)
        self.assertEqual(set(s["data"]), {
            "stores", "products", "units", "entries", "trips",
            "purchased_entries", "history", "presence",
        })
        self.assertTrue(all(isinstance(rows, list) for rows in s["data"].values()))
        self.assertTrue(all(HEX32.fullmatch(k)
                            and type(v) is int and v >= 0
                            for k, v in s["processed_sequences"].items()))

    def test_applied_receipt_matches_mutation_and_snapshot(self):
        m = read("mutation.entry-quantity-adjust.json")
        s = read("snapshot.current.json")
        r = read("receipt.applied.json")
        self.assertEqual((r["device_id"], r["sequence"], r["operation_id"]),
                         (m["device_id"], m["sequence"], m["operation_id"]))
        self.assertEqual(r["status"], "applied")
        self.assertEqual(r["state_version"], s["state_version"])
        self.assertGreaterEqual(s["processed_sequences"][m["device_id"]], m["sequence"])
        self.assertIsNone(r["code"])
        self.assertGreater(r["object_revision"], 0)

    def test_rejected_receipt_carries_conflict_and_never_means_success(self):
        r = read("receipt.rejected.json")
        m = read("mutation.entry-quantity-adjust.json")
        self.assertEqual(r["operation_id"], m["operation_id"])
        self.assertEqual(r["status"], "rejected")
        self.assertEqual(r["code"], "VERSION_CONFLICT")
        self.assertTrue(r["message"])
        self.assertIsNone(r["object_revision"])

    def test_codex_entrypoints_refer_to_new_contract(self):
        for name in ("AGENTS.md", "README.md", "docs/ARCHITEKTUR.md",
                     "docs/SYNCHRONISIERUNG.md"):
            with self.subTest(name=name):
                self.assertIn("SYNC-API-V1.md", (ROOT / name).read_text(encoding="utf-8"))

    def test_fixtures_have_no_private_urls_or_plaintext_credentials(self):
        data = "\n".join(x.read_text(encoding="utf-8") for x in FIX.glob("*.json"))
        self.assertNotIn("mywire.org", data)
        self.assertNotIn("appPassword", data)
        self.assertNotIn("password", data.lower())
        self.assertNotIn("http://", data)


if __name__ == "__main__":
    unittest.main()
