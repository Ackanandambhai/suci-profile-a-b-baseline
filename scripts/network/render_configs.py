"""Generate home-network keys and render UERANSIM / Open5GS configuration files.

Outputs (all inside the project):
  keys/profile_a/curve25519-<id>.key, keys/profile_b/secp256r1-<id>.key   (mode 0600)
  configs/ueransim/generated/ue-profile-a.yaml, ue-profile-b.yaml
  configs/open5gs/generated/udm-hnet.yaml   (hnet section to merge into udm.yaml)
The UE files are the official UERANSIM open5gs-ue.yaml with only the SUPI and
SUCI-related fields replaced.
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
import yaml  # noqa: E402

from suci5g.keys import generate_and_store  # noqa: E402


def set_field(text: str, key: str, value: str) -> str:
    pat = re.compile(rf"^{re.escape(key)}:.*$", re.M)
    if not pat.search(text):
        raise SystemExit(f"field '{key}' not found in reference UE configuration")
    return pat.sub(f"{key}: {value}", text, count=1)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--experiment", type=Path, default=ROOT / "configs" / "experiment.yaml")
    args = ap.parse_args(argv)
    exp = yaml.safe_load(args.experiment.read_text())
    sub = exp["subscriber"]
    ref = (ROOT / "configs/ueransim/reference-open5gs-ue.yaml").read_text()
    out_ue = ROOT / "configs/ueransim/generated"
    out_ue.mkdir(parents=True, exist_ok=True)
    hnet = []
    for prof, sid, keydir in (("a", 1, "profile_a"), ("b", 2, "profile_b")):
        kid = exp["profiles"][prof.upper()]["hn_public_key_id"]
        path, pub = generate_and_store(sid, kid, ROOT / "keys" / keydir)
        t = ref
        for k, v in (("supi", f"'{sub['supi']}'"), ("mcc", f"'{sub['mcc']}'"), ("mnc", f"'{sub['mnc']}'"),
                     ("protectionScheme", str(sid)), ("homeNetworkPublicKey", f"'{pub.hex()}'"),
                     ("homeNetworkPublicKeyId", str(kid)), ("routingIndicator", f"'{sub['routing_indicator']}'")):
            t = set_field(t, k, v)
        (out_ue / f"ue-profile-{prof}.yaml").write_text(t)
        hnet.append({"id": kid, "scheme": sid, "key": f"/etc/open5gs/hnet/{path.name}"})
        print(f"profile {prof.upper()}: key id {kid}, public key {pub.hex()}, private key {path.relative_to(ROOT)}")
    out_c = ROOT / "configs/open5gs/generated"
    out_c.mkdir(parents=True, exist_ok=True)
    (out_c / "udm-hnet.yaml").write_text(yaml.safe_dump({"udm": {"hnet": hnet}}, sort_keys=False))
    print(f"rendered {out_ue.relative_to(ROOT)}/ue-profile-[ab].yaml and {out_c.relative_to(ROOT)}/udm-hnet.yaml")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
