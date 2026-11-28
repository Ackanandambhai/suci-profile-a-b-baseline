"""Latency and throughput benchmarks for SUCI protection schemes.

Methodology (see documentation/experimental_methodology.md):
  * Each independent run benchmarks every profile; profile order is shuffled per
    run with a recorded seed to reduce systematic ordering bias.
  * Per profile and run: warm-up iterations (discarded), then N measured
    iterations of (a) end-to-end concealment and de-concealment and (b) the
    phase-instrumented variants that time each cryptographic operation.
  * Every concealment uses a fresh ephemeral key; the provisioned home-network
    key pair is reused, as in operational SUCI generation.
  * Home-network key generation and batch throughput are measured separately.
  * Timers: time.perf_counter_ns (monotonic, highest available resolution).
    The cyclic garbage collector is disabled inside timed loops; correctness of
    every de-concealed output is checked outside the timed region.
  * Raw per-iteration samples are written as gzip-compressed CSV.
"""
from __future__ import annotations

import argparse
import gc
import json
import random
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "benchmarks"))

from suci5g import get_scheme, parse_imsi_supi  # noqa: E402
import sysinfo  # noqa: E402

try:
    from tqdm import tqdm
except ImportError:  # pragma: no cover
    def tqdm(it, **_):
        return it

PROFILES = {"A": 1, "B": 2}
clock = time.perf_counter_ns


def bench_profile(sid: int, scheme_input: bytes, n: int, warmup: int):
    s = get_scheme(sid)
    priv, pub_bytes = s.generate_hn_keypair()
    pub = s.load_hn_public_key(pub_bytes)

    for _ in range(warmup):  # warm-up: caches, branch predictors, lazy imports
        s.deconceal(s.conceal(scheme_input, pub), priv)
        s.deconceal_instrumented(s.conceal_instrumented(scheme_input, pub)[0], priv)

    e2e_c = np.empty(n, dtype=np.int64)
    e2e_d = np.empty(n, dtype=np.int64)
    outputs = [None] * n
    recovered_ok = 0
    gc.disable()
    try:
        for i in range(n):
            t0 = clock()
            out = s.conceal(scheme_input, pub)
            t1 = clock()
            p = s.deconceal(out, priv)
            t2 = clock()
            e2e_c[i], e2e_d[i] = t1 - t0, t2 - t1
            outputs[i] = out
            recovered_ok += p == scheme_input
    finally:
        gc.enable()

    phases_c = {k: np.empty(n, dtype=np.int64) for k in s.conceal_phases}
    phases_d = {k: np.empty(n, dtype=np.int64) for k in s.deconceal_phases}
    gc.disable()
    try:
        for i in range(n):
            out, tc = s.conceal_instrumented(scheme_input, pub, clock)
            p, td = s.deconceal_instrumented(out, priv, clock)
            for k, v in tc.items():
                phases_c[k][i] = v
            for k, v in td.items():
                phases_d[k][i] = v
            recovered_ok += p == scheme_input
    finally:
        gc.enable()

    e_len = s.sizes.ephemeral_public_key
    distinct_eph = len({o[:e_len] for o in outputs})
    sizes = {len(o) for o in outputs}
    return e2e_c, e2e_d, phases_c, phases_d, {
        "recovered_ok": int(recovered_ok),
        "expected_ok": 2 * n,
        "distinct_ephemeral_keys": distinct_eph,
        "scheme_output_sizes": sorted(sizes),
    }


def bench_keygen(sid: int, n: int, warmup: int) -> np.ndarray:
    s = get_scheme(sid)
    for _ in range(warmup):
        s.generate_hn_keypair()
    out = np.empty(n, dtype=np.int64)
    gc.disable()
    try:
        for i in range(n):
            t0 = clock()
            s.generate_hn_keypair()
            out[i] = clock() - t0
    finally:
        gc.enable()
    return out


def bench_throughput(sid: int, scheme_input: bytes, n: int) -> dict:
    s = get_scheme(sid)
    priv, pub_bytes = s.generate_hn_keypair()
    pub = s.load_hn_public_key(pub_bytes)
    outs = [None] * n
    gc.disable()
    try:
        t0 = clock()
        for i in range(n):
            outs[i] = s.conceal(scheme_input, pub)
        t1 = clock()
        for o in outs:
            s.deconceal(o, priv)
        t2 = clock()
    finally:
        gc.enable()
    return {
        "conceal_ops_per_s": n / ((t1 - t0) / 1e9),
        "deconceal_ops_per_s": n / ((t2 - t1) / 1e9),
        "conceal_batch_ns": t1 - t0,
        "deconceal_batch_ns": t2 - t1,
    }


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--iterations", type=int, default=10_000)
    ap.add_argument("--runs", type=int, default=5)
    ap.add_argument("--warmup", type=int, default=100)
    ap.add_argument("--seed", type=int, default=20261127)
    ap.add_argument("--label", default="final")
    ap.add_argument("--supi", default="imsi-999700000000001")
    ap.add_argument("--mnc-length", type=int, default=2)
    ap.add_argument("--out", type=Path, default=ROOT / "results" / "raw")
    args = ap.parse_args(argv)

    supi = parse_imsi_supi(args.supi, args.mnc_length)
    scheme_input = supi.scheme_input()
    out_dir = args.out / args.label
    out_dir.mkdir(parents=True, exist_ok=True)
    rng = random.Random(args.seed)

    meta = {
        "experiment": "suci_latency",
        "label": args.label,
        "parameters": {
            "iterations": args.iterations, "runs": args.runs, "warmup": args.warmup, "seed": args.seed,
            "supi": str(supi), "scheme_input_hex": scheme_input.hex(), "timer": "time.perf_counter_ns",
            "timer_resolution_s": time.get_clock_info("perf_counter").resolution,
            "gc_disabled_in_timed_loops": True,
        },
        **sysinfo.collect(),
        "runs": [],
    }

    e2e_rows, phase_frames, keygen_frames, thr_rows = [], [], [], []
    for run in range(1, args.runs + 1):
        order = list(PROFILES)
        rng.shuffle(order)
        run_meta = {"run": run, "profile_order": order, "conditions_start": sysinfo.run_conditions(), "profiles": {}}
        for prof in order:
            sid = PROFILES[prof]
            c, d, pc, pd_, checks = bench_profile(sid, scheme_input, args.iterations, args.warmup)
            kg = bench_keygen(sid, args.iterations, args.warmup)
            thr = bench_throughput(sid, scheme_input, args.iterations)
            run_meta["profiles"][prof] = checks
            it = np.arange(args.iterations)
            for op, arr in (("conceal_total", c), ("deconceal_total", d)):
                e2e_rows.append(pd.DataFrame({"run": run, "profile": prof, "iteration": it, "operation": op, "ns": arr}))
            for side, dct in (("conceal", pc), ("deconceal", pd_)):
                for ph, arr in dct.items():
                    phase_frames.append(pd.DataFrame({"run": run, "profile": prof, "iteration": it, "side": side, "phase": ph, "ns": arr}))
            keygen_frames.append(pd.DataFrame({"run": run, "profile": prof, "iteration": it, "ns": kg}))
            thr_rows.append({"run": run, "profile": prof, **thr})
            print(f"run {run} profile {prof}: conceal median {np.median(c)/1e3:.1f} us, "
                  f"deconceal median {np.median(d)/1e3:.1f} us, checks {checks}", flush=True)
            if checks["recovered_ok"] != checks["expected_ok"]:
                raise SystemExit("correctness check failed during benchmark")
        run_meta["conditions_end"] = sysinfo.run_conditions()
        meta["runs"].append(run_meta)

    pd.concat(e2e_rows).to_csv(out_dir / "latency_end_to_end.csv.gz", index=False)
    pd.concat(phase_frames).to_csv(out_dir / "latency_phases.csv.gz", index=False)
    pd.concat(keygen_frames).to_csv(out_dir / "hn_keygen.csv.gz", index=False)
    pd.DataFrame(thr_rows).to_csv(out_dir / "throughput.csv", index=False)
    (out_dir / "metadata.json").write_text(json.dumps(meta, indent=2) + "\n")
    print(f"wrote {out_dir.relative_to(ROOT) if out_dir.is_relative_to(ROOT) else out_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
