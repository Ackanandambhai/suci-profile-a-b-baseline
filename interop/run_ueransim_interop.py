"""Cross-implementation validation against the UERANSIM SUCI generation code.

1. Builds interop/ueransim_suci_harness.cpp against a UERANSIM source tree.
2. Checks that UERANSIM reproduces the TS 33.501 Annex C.4.3.1 / C.4.4.1 scheme
   outputs when given the official ephemeral private keys.
3. De-conceals N fresh UERANSIM-generated scheme outputs per profile with this
   project's SIDF and checks the recovered MSIN.
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from suci5g import HomeNetworkKeyStore, Sidf, Suci  # noqa: E402
from suci5g.errors import SuciError  # noqa: E402

C_SOURCES = [
    "ext/compact25519/compact_x25519.c", "ext/compact25519/compact_wipe.c", "ext/crypt-ext/aes.c",
    "ext/crypt-ext/hmac-sha256.c", "ext/crypt-ext/sha256.c", "ext/crypt-ext/x963kdf.c", "ext/micro-ecc/uECC.c",
]
CXX_SOURCES = ["ue/nas/mm/ecies_profile_b.cpp", "utils/octet_string.cpp", "utils/common.cpp", "utils/random.cpp", "lib/nas/base.cpp"]


def build(ueransim: Path, build_dir: Path) -> Path:
    src = ueransim / "src"
    build_dir.mkdir(parents=True, exist_ok=True)
    objs = []
    c_files = C_SOURCES + [str(p.relative_to(src)) for p in sorted((src / "ext/compact25519/c25519").glob("*.c"))]
    for c in c_files:
        o = build_dir / (c.replace("/", "_") + ".o")
        subprocess.run(["gcc", "-O2", "-c", "-I.", c, "-o", str(o)], cwd=src, check=True)
        objs.append(str(o))
    exe = build_dir / "ueransim_suci_harness"
    subprocess.run(["g++", "-std=c++17", "-O2", "-I.", "-Iext", "-o", str(exe), str(ROOT / "interop/ueransim_suci_harness.cpp"),
                    *CXX_SOURCES, *objs], cwd=src, check=True)
    return exe


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--ueransim", type=Path, default=ROOT / "repositories" / "UERANSIM")
    ap.add_argument("--count", type=int, default=1000)
    ap.add_argument("--out", type=Path, default=ROOT / "results" / "validation")
    args = ap.parse_args(argv)

    vectors = {v["id"]: v for v in json.loads((ROOT / "test_vectors/ts33501_annex_c4_ecies.json").read_text())["vectors"]}
    va, vb = vectors["C.4.3.1"], vectors["C.4.4.1"]
    exe = build(args.ueransim, ROOT / "interop" / "build")
    commit = subprocess.run(["git", "-C", str(args.ueransim), "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
    lines = subprocess.run([str(exe), va["msin"], va["hn_public_key"], vb["hn_public_key"], va["eph_private_key"],
                            vb["eph_private_key"], str(args.count)], capture_output=True, text=True, check=True).stdout.split("\n")

    ks = HomeNetworkKeyStore()
    ks.add_raw(1, 1, bytes.fromhex(va["hn_private_key"]))
    ks.add_raw(2, 2, bytes.fromhex(vb["hn_private_key"]))
    sidf = Sidf(ks)
    report = {"ueransim_commit": commit, "timestamp_utc": datetime.now(timezone.utc).isoformat(), "count_per_profile": args.count,
              "vector_match": {}, "random": {"A": {"ok": 0, "fail": 0}, "B": {"ok": 0, "fail": 0}}, "distinct_ephemeral_keys": {}}
    eph = {"A": set(), "B": set()}
    for line in filter(None, lines):
        prof, mode, hexout = line.split()
        out = bytes.fromhex(hexout)
        if mode == "vector":
            expect = (va if prof == "A" else vb)["scheme_output"]
            report["vector_match"][prof] = out.hex() == expect
            continue
        sid = 1 if prof == "A" else 2
        eph[prof].add(out[: 32 if sid == 1 else 33])
        try:
            supi = sidf.deconceal(Suci("999", "70", "0000", sid, sid, out))
            report["random"][prof]["ok" if supi.msin == va["msin"] else "fail"] += 1
        except SuciError:
            report["random"][prof]["fail"] += 1
    report["distinct_ephemeral_keys"] = {k: len(v) for k, v in eph.items()}
    report["passed"] = all(report["vector_match"].values()) and all(r["fail"] == 0 and r["ok"] == args.count for r in report["random"].values())
    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / "ueransim_interop.json").write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report, indent=2))
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
