"""Receive Multi_SIM MQTT batches and acknowledge durable SQLite inserts."""
import argparse
import json
import logging
import os
import re
import sqlite3

DEVICE = re.compile(r"[A-Za-z0-9_-]{1,32}")
SCAN = re.compile(r"[0-9a-f]{32}")
STATES = {"ok", "no_atr", "unsupported", "transport", "iccid_error", "imsi_error"}


def decode(topic, payload):
    if not 0 < len(payload) < 14 * 1024:
        raise ValueError("payload length")
    parts = topic.split("/")
    if len(parts) != 3 or parts[0] != "sim" or parts[2] != "batches" or not DEVICE.fullmatch(parts[1]):
        raise ValueError("topic")
    row = json.loads(payload)
    if not isinstance(row, dict) or set(row) != {
        "schema_version", "device_id", "scan_id", "batch_id", "lane", "count", "cards"
    }:
        raise ValueError("batch schema")
    if type(row["schema_version"]) is not int or row["schema_version"] != 1:
        raise ValueError("schema version")
    lane, count, scan = row["lane"], row["count"], row["scan_id"]
    if type(lane) is not int or not 0 <= lane < 8:
        raise ValueError("lane")
    if type(count) is not int or count not in (16, 64, 128):
        raise ValueError("count")
    if row["device_id"] != parts[1] or not isinstance(scan, str) or not SCAN.fullmatch(scan):
        raise ValueError("device or scan ID")
    if row["batch_id"] != f"{parts[1]}-{scan}-{lane}":
        raise ValueError("batch ID")
    cards = row["cards"]
    if not isinstance(cards, list) or len(cards) != count:
        raise ValueError("card count")
    for slot, card in enumerate(cards):
        if not isinstance(card, dict) or set(card) != {"slot", "status", "iccid", "imsi"}:
            raise ValueError("card schema")
        if type(card["slot"]) is not int or card["slot"] != slot:
            raise ValueError("slot order")
        status = card["status"]
        if not isinstance(status, str) or status not in STATES:
            raise ValueError("card status")
        for name, pattern in (("iccid", r"[0-9]{18,20}"), ("imsi", r"[0-9]{5,15}")):
            number = card[name]
            if number is None and status != "ok":
                continue
            if not isinstance(number, str) or not re.fullmatch(pattern, number):
                raise ValueError(name)
    return row


def open_db(path):
    conn = sqlite3.connect(path)
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA synchronous=FULL")
    conn.execute("""
        CREATE TABLE IF NOT EXISTS batches (
            batch_id TEXT PRIMARY KEY, device_id TEXT NOT NULL,
            scan_id TEXT NOT NULL, lane INTEGER NOT NULL, count INTEGER NOT NULL,
            payload TEXT NOT NULL, received_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        )
    """)
    return conn


def store_batch(conn, row):
    data = json.dumps(row, sort_keys=True, separators=(",", ":"))
    with conn:
        changes = conn.execute(
            """INSERT INTO batches (batch_id, device_id, scan_id, lane, count, payload)
               VALUES (?, ?, ?, ?, ?, ?) ON CONFLICT(batch_id) DO NOTHING""",
            (row["batch_id"], row["device_id"], row["scan_id"], row["lane"], row["count"], data),
        )
        if changes.rowcount == 0:
            prior = conn.execute("SELECT payload FROM batches WHERE batch_id=?",
                                 (row["batch_id"],)).fetchone()
            if prior is None or prior[0] != data:
                raise ValueError("batch ID reused with different content")
    return changes.rowcount == 1


def main():
    import paho.mqtt.client as mqtt

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--broker", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=1883)
    parser.add_argument("--db", default="sim-batches.sqlite3")
    parser.add_argument("--user")
    parser.add_argument("--client-id", default="multi-sim-receiver")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    conn = open_db(args.db)
    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=args.client_id,
                         protocol=mqtt.MQTTv311)
    if args.user:
        client.username_pw_set(args.user, os.getenv("SIM_RECEIVER_PASSWORD"))

    def connected(c, userdata, flags, reason, props):
        if reason.is_failure:
            logging.error("Broker rejected connection: %s", reason)
        else:
            c.subscribe("sim/+/batches", qos=1)

    def received(c, userdata, message):
        try:
            row = decode(message.topic, message.payload)
            inserted = store_batch(conn, row)
        except (ValueError, sqlite3.Error) as exc:
            logging.warning("Batch rejected: %s", exc.__class__.__name__)
            return
        ack = json.dumps({"batch_id": row["batch_id"]}, separators=(",", ":"))
        info = c.publish(f"sim/{row['device_id']}/acks", ack, qos=1, retain=False)
        if info.rc != mqtt.MQTT_ERR_SUCCESS:
            logging.warning("ACK enqueue failed; device will retry")
        else:
            logging.info("Lane %d, %d rows, %s", row["lane"], row["count"],
                         "stored" if inserted else "duplicate acknowledged")

    client.on_connect = connected
    client.on_message = received
    client.reconnect_delay_set(min_delay=1, max_delay=60)
    client.connect_async(args.broker, args.port, keepalive=30)
    try:
        client.loop_forever(retry_first_connection=True)
    except KeyboardInterrupt:
        client.disconnect()
    finally:
        conn.close()


if __name__ == "__main__":
    main()
