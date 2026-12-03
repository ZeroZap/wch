"""Exercise the receiver against a running loopback MQTT 3.1.1 broker."""
import argparse
from contextlib import closing
import json
from pathlib import Path
import queue
import sqlite3
import subprocess
import sys
import tempfile
import threading

import paho.mqtt.client as mqtt

from test_receiver import batch


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=1883)
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    owner = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id="multi-sim-fixture",
                        protocol=mqtt.MQTTv311)
    subscribed = threading.Event()
    replies = queue.Queue()
    owner.on_connect = lambda client, *_: client.subscribe("sim/evt-01/acks", qos=1)
    owner.on_subscribe = lambda *_: subscribed.set()
    owner.on_message = lambda client, userdata, message: replies.put(
        json.loads(message.payload)["batch_id"])

    def send(row):
        for _ in range(12):
            info = owner.publish("sim/evt-01/batches", json.dumps(row), qos=1)
            info.wait_for_publish(timeout=2)
            try:
                if replies.get(timeout=0.5) == row["batch_id"]:
                    return
            except queue.Empty:
                pass
        raise AssertionError(f"ACK missing for lane {row['lane']}")

    with tempfile.TemporaryDirectory() as temp:
        database = Path(temp) / "batches.sqlite3"
        receiver = subprocess.Popen([sys.executable, str(root / "tools" / "receiver.py"),
                                     "--port", str(args.port), "--db", str(database)])
        try:
            owner.connect("127.0.0.1", args.port, keepalive=30)
            owner.loop_start()
            if not subscribed.wait(5):
                raise AssertionError("No SUBACK from local broker")
            for lane, count in enumerate((16, 64, 128)):
                row = batch(count)
                row["lane"] = lane
                row["batch_id"] = f"{row['device_id']}-{row['scan_id']}-{lane}"
                send(row)
            send(row)
            with closing(sqlite3.connect(database)) as conn:
                counts = conn.execute("SELECT count FROM batches ORDER BY lane").fetchall()
            if counts != [(16,), (64,), (128,)]:
                raise AssertionError(f"Unexpected batch row counts: {counts}")
        finally:
            owner.disconnect()
            owner.loop_stop()
            receiver.terminate()
            receiver.wait(timeout=10)
    print("MQTT loopback passed: 16/64/128, QoS 1 application ACK and deduplication")


if __name__ == "__main__":
    main()
