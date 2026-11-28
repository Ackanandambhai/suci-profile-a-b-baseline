"""Provision the synthetic subscriber in the Open5GS database.

The document layout follows `misc/db/open5gs-dbctl add <imsi> <k> <opc>` of the
pinned Open5GS revision; it is written with pymongo so that mongosh is not
required. Existing entries for the same IMSI are replaced (idempotent).
"""
import argparse
import sys
from pathlib import Path

import yaml
from bson import ObjectId
from pymongo import MongoClient

ROOT = Path(__file__).resolve().parents[2]


def subscriber_doc(imsi: str, k: str, opc: str, amf: str) -> dict:
    ambr = {"downlink": {"value": 1000000000, "unit": 0}, "uplink": {"value": 1000000000, "unit": 0}}
    return {
        "_id": ObjectId(), "schema_version": 1, "imsi": imsi,
        "msisdn": [], "imeisv": [], "mme_host": [], "mm_realm": [], "purge_flag": [],
        "slice": [{
            "sst": 1, "default_indicator": True, "_id": ObjectId(),
            "session": [{
                "name": "internet", "type": 3, "_id": ObjectId(), "pcc_rule": [],
                "qos": {"index": 9, "arp": {"priority_level": 8, "pre_emption_capability": 1, "pre_emption_vulnerability": 2}},
                "ambr": ambr,
            }],
        }],
        "security": {"k": k, "op": None, "opc": opc, "amf": amf},
        "ambr": ambr,
        "access_restriction_data": 32, "network_access_mode": 0, "subscriber_status": 0,
        "operator_determined_barring": 0, "subscribed_rau_tau_timer": 12, "__v": 0,
    }


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--db-uri", default="mongodb://127.0.0.1/open5gs")
    args = ap.parse_args(argv)
    sub = yaml.safe_load((ROOT / "configs/experiment.yaml").read_text())["subscriber"]
    imsi = sub["supi"].removeprefix("imsi-")
    db = MongoClient(args.db_uri, serverSelectionTimeoutMS=3000).get_default_database()
    db.subscribers.delete_many({"imsi": imsi})
    db.subscribers.insert_one(subscriber_doc(imsi, sub["k"], sub["opc"], sub["amf"]))
    print(f"subscriber {imsi} provisioned ({db.subscribers.count_documents({'imsi': imsi})} entry)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
