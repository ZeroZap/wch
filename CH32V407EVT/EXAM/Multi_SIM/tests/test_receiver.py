import json
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from receiver import decode, open_db, store_batch


def batch(count):
    return {
        "schema_version": 1, "device_id": "evt-01", "scan_id": "c" * 32,
        "batch_id": "evt-01-" + "c" * 32 + "-0", "lane": 0, "count": count,
        "cards": [{"slot": i, "status": "ok", "iccid": "09876543210987654321",
                   "imsi": "012345678901234"} for i in range(count)],
    }


class ReceiverTests(unittest.TestCase):
    def test_profiles(self):
        for count in (16, 64, 128):
            row = batch(count)
            self.assertEqual(decode("sim/evt-01/batches", json.dumps(row).encode()), row)

    def test_unexpected_card_fields_and_wrong_slot_order(self):
        row = batch(16)
        row["cards"][0]["extra"] = "ignored"
        with self.assertRaises(ValueError):
            decode("sim/evt-01/batches", json.dumps(row).encode())
        row["cards"][0].pop("extra")
        row["cards"][0]["slot"] = 1
        with self.assertRaises(ValueError):
            decode("sim/evt-01/batches", json.dumps(row).encode())

    def test_ack_after_commit_and_dedup_across_restarts(self):
        with tempfile.TemporaryDirectory() as folder:
            db = Path(folder) / "test.sqlite3"
            row = batch(64)
            conn = open_db(db)
            self.assertTrue(store_batch(conn, row))
            conn.close()
            conn = open_db(db)
            self.assertFalse(store_batch(conn, row))
            row["cards"][0]["imsi"] = "512345678901234"
            with self.assertRaises(ValueError):
                store_batch(conn, row)
            self.assertEqual(conn.execute("SELECT count(*) FROM batches").fetchone()[0], 1)
            conn.close()

    def test_reboot_uses_new_id(self):
        with tempfile.TemporaryDirectory() as folder:
            conn = open_db(Path(folder) / "test.sqlite3")
            row = batch(128)
            self.assertTrue(store_batch(conn, row))
            row["scan_id"] = "d" * 32
            row["batch_id"] = "evt-01-" + "d" * 32 + "-0"
            self.assertTrue(store_batch(conn, row))
            self.assertEqual(conn.execute("SELECT count(*) FROM batches").fetchone()[0], 2)
            conn.close()


if __name__ == "__main__":
    unittest.main()
