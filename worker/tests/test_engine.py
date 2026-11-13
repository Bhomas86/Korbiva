"""Offline contract tests for Korbiva sync-v1 single-writer SQLite core."""
import json
import sqlite3
import tempfile
from pathlib import Path
import unittest
from unittest.mock import patch

import worker.engine as engine
from worker.engine import (
    ProtocolError, canonical, parse, process, receipt, sqlite_db, state
)

DEVICE_A = "aaaaaaaaaaaa4aaa8aaaaaaaaaaaaaaa"
DEVICE_B = "dddddddddddd4ddd8ddddddddddddddd"
ITEM = "bbbbbbbbbbbb4bbb8bbbbbbbbbbbbbbb"
ITEM_2 = "eeeeeeeeeeee4eee8eeeeeeeeeeeeeee"
PRODUCT = "ffffffffffff4fff8fffffffffffffff"
UNIT = "cccccccccccc4ccc8ccccccccccccccc"
STORE = "55555555555545558555555555555555"


def envelope(device, seq, operation, opid=None):
    opid = opid or ("%032x" % (1000 + seq + (1 if device == DEVICE_A else 100)))
    return opid, canonical({
        "schema_version": 1, "operation_id": opid, "device_id": device,
        "sequence": seq, "client_created_at": "2026-11-13T07:45:00Z",
        "base_state_version": 0, "operation": operation,
    })


def add(item=ITEM, scope="general", store=None, quantity="1", unit=UNIT):
    return {"type": "entry.add", "entry_id": item, "product_id": PRODUCT,
            "list_scope": scope, "store_id": store,
            "quantity": quantity, "unit_id": unit}


class CoreTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.path = Path(self.temp.name) / "sync.sqlite3"
        self.db = sqlite_db(self.path)
    def tearDown(self):
        self.db.close()
        self.temp.cleanup()
    def send(self, device, seq, operation, opid=None):
        opid, raw = envelope(device, seq, operation, opid=opid)
        return process(self.db, raw, device, seq, opid)
    def test_first_add_receipt_and_state(self):
        r, kind = self.send(DEVICE_A,1,add())
        self.assertEqual(kind,"NEW")
        self.assertEqual((r["status"],r["state_version"],r["object_revision"]),
                         ("applied",1,1))
        s=state(self.db)
        self.assertEqual(s["state_version"],1)
        self.assertEqual(s["processed_sequences"][DEVICE_A],1)
        self.assertEqual(s["data"]["entries"][0]["quantity"],"1")
    def test_replay_is_idempotent_even_after_new_connection(self):
        opid, raw = envelope(DEVICE_A,1,add())
        r1,k1=process(self.db,raw,DEVICE_A,1,opid)
        self.db.close()
        self.db=sqlite_db(self.path)
        r2,k2=process(self.db,raw,DEVICE_A,1,opid)
        self.assertEqual(k2,"DUPLICATE")
        self.assertEqual(r1,r2)
        self.assertEqual(state(self.db)["state_version"],1)
        self.assertEqual(len(state(self.db)["data"]["entries"]),1)
    def test_replay_changed_bytes_is_rejected_without_mutation(self):
        opid, raw = envelope(DEVICE_A,1,add())
        process(self.db,raw,DEVICE_A,1,opid)
        mutated=json.loads(raw)
        mutated["operation"]["quantity"]="500"
        with self.assertRaisesRegex(ProtocolError,"Replay"):
            process(self.db,canonical(mutated),DEVICE_A,1,opid)
        self.assertEqual(state(self.db)["data"]["entries"][0]["quantity"],"1")
    def test_gaps_are_retained_without_advancing_ack(self):
        opid, raw=envelope(DEVICE_A,2,add(ITEM_2, scope="store", store=STORE))
        result,kind=process(self.db,raw,DEVICE_A,2,opid)
        self.assertIsNone(result)
        self.assertEqual(kind,"GAP")
        self.assertEqual(state(self.db)["processed_sequences"],{})
        self.send(DEVICE_A,1,add())
        r,k=process(self.db,raw,DEVICE_A,2,opid)
        self.assertEqual(k,"NEW")
        self.assertEqual(r["status"],"applied")
    def test_two_devices_sequential_merge_same_list_without_lost_delta(self):
        self.send(DEVICE_A,1,add(quantity="1.5"))
        r,_=self.send(DEVICE_B,1,add(ITEM_2,quantity="2.25"))
        self.assertEqual(r["status"],"applied")
        s=state(self.db)
        self.assertEqual(len(s["data"]["entries"]),1)
        self.assertEqual(s["data"]["entries"][0]["quantity"],"3.75")
        self.assertEqual(s["data"]["entries"][0]["revision"],2)
    def test_general_and_store_never_silently_merge(self):
        self.send(DEVICE_A,1,add())
        self.send(DEVICE_B,1,add(ITEM_2,"store",STORE,quantity="2"))
        s=state(self.db)
        self.assertEqual(len(s["data"]["entries"]),2)
        self.assertEqual(set(x["list_scope"] for x in s["data"]["entries"]),
                         {"general","store"})
    def test_delta_after_merge_stays_exact_decimal(self):
        self.send(DEVICE_A,1,add(quantity="0.1"))
        delta={"type":"entry.quantity.adjust","entry_id":ITEM,
               "delta":"0.2","unit_id":UNIT}
        r,_=self.send(DEVICE_B,1,delta)
        self.assertEqual(r["status"],"applied")
        self.assertEqual(state(self.db)["data"]["entries"][0]["quantity"],"0.3")
    def test_set_old_revision_is_rejected_but_does_not_block_queue(self):
        self.send(DEVICE_A,1,add())
        command={"type":"entry.quantity.set","entry_id":ITEM,
                 "quantity":"5","unit_id":UNIT,"expected_revision":99}
        r,_=self.send(DEVICE_B,1,command)
        self.assertEqual(r["status"],"rejected")
        self.assertEqual(r["code"],"VERSION_CONFLICT")
        self.assertEqual(r["state_version"],1)
        self.assertEqual(state(self.db)["processed_sequences"][DEVICE_B],1)
        command["expected_revision"]=1
        r2,_=self.send(DEVICE_B,2,command)
        self.assertEqual(r2["status"],"applied")
        self.assertEqual(state(self.db)["state_version"],2)
    def test_removed_entry_produces_tombstone(self):
        self.send(DEVICE_A,1,add())
        command={"type":"entry.remove","entry_id":ITEM,"expected_revision":1}
        r,_=self.send(DEVICE_B,1,command)
        self.assertEqual(r["status"],"applied")
        entry=state(self.db)["data"]["entries"][0]
        self.assertTrue(entry["removed"])
        self.assertEqual(entry["revision"],2)
        r2,_=self.send(DEVICE_A,2,{"type":"entry.quantity.adjust","entry_id":ITEM,
                                  "delta":"2","unit_id":UNIT})
        self.assertEqual(r2["code"],"ENTITY_REMOVED")
    def test_unsupported_operation_is_rejected_without_lying_about_support(self):
        r,_=self.send(DEVICE_A,1,{"type":"trip.finish","trip_id":ITEM})
        self.assertEqual(r["status"],"rejected")
        self.assertEqual(r["code"],"UNSUPPORTED_OPERATION")
        self.assertEqual(state(self.db)["state_version"],0)
        self.assertEqual(state(self.db)["processed_sequences"][DEVICE_A],1)
    def test_mutation_schema_mismatch_is_protocol_error(self):
        opid, raw=envelope(DEVICE_A,1,add())
        obj=json.loads(raw)
        obj["schema_version"]=2
        with self.assertRaises(ProtocolError):
            process(self.db,canonical(obj),DEVICE_A,1,opid)
        self.assertEqual(state(self.db)["processed_sequences"],{})
    def test_json_duplicate_keys_rejected_as_ambiguous(self):
        with self.assertRaisesRegex(ProtocolError, "mehrdeutiges"):
            parse(b'{"schema_version":1,"schema_version":1}',
                  DEVICE_A,1,"11111111111141118111111111111111")

    def test_rejection_rolls_back_partial_business_changes(self):
        opid, raw = envelope(DEVICE_A,1,add())
        def broken_handler(db, operation):
            db.execute(
                "INSERT INTO entries(entry_id,product_id,list_scope,store_id,"
                "quantity,unit_id,revision) VALUES (?,?,?,?,?,?,1)",
                (ITEM,PRODUCT,"general",None,"999",UNIT)
            )
            raise engine.DomainRejection("TEST_REJECT")
        with patch("worker.engine.execute", broken_handler):
            result, kind = process(self.db,raw,DEVICE_A,1,opid)
        self.assertEqual((result["status"],result["code"]),
                         ("rejected","TEST_REJECT"))
        self.assertEqual(kind,"NEW")
        self.assertEqual(state(self.db)["data"]["entries"],[])
        self.assertEqual(state(self.db)["state_version"],0)
        self.assertEqual(state(self.db)["processed_sequences"][DEVICE_A],1)

    def test_wrong_schema_version_is_rejected_before_writes(self):
        self.db.execute("PRAGMA user_version=9")
        self.db.close()
        with self.assertRaisesRegex(ProtocolError,"Schemaversion"):
            sqlite_db(self.path)
        self.db=sqlite3.connect(self.path)

    def test_foreign_db_is_never_reused(self):
        with tempfile.TemporaryDirectory() as td:
            p=Path(td)/"other.sqlite3"
            with sqlite3.connect(p) as db:
                db.execute("CREATE TABLE private_personal_data(id int)")
            with self.assertRaisesRegex(ProtocolError,"Keine Korbiva"):
                sqlite_db(p)
            with sqlite3.connect(p) as db:
                rows=db.execute("SELECT name FROM sqlite_master WHERE name='private_personal_data'").fetchall()
                self.assertEqual(len(rows),1)
    def test_receipt_persists_with_sequence(self):
        opid,raw=envelope(DEVICE_A,1,add())
        r,_=process(self.db,raw,DEVICE_A,1,opid)
        self.assertEqual(receipt(self.db,DEVICE_A,1,opid),r)
        self.assertIsNone(receipt(self.db,DEVICE_A,1,ITEM))
    def test_invalid_negative_delta_does_not_mutate(self):
        self.send(DEVICE_A,1,add(quantity="1"))
        r,_=self.send(DEVICE_B,1,{"type":"entry.quantity.adjust","entry_id":ITEM,
                                 "delta":"-2","unit_id":UNIT})
        self.assertEqual(r["status"],"rejected")
        self.assertEqual(r["code"],"INVALID_QUANTITY")
        self.assertEqual(state(self.db)["data"]["entries"][0]["quantity"],"1")


if __name__=="__main__":
    unittest.main()
