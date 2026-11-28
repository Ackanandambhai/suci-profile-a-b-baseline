"""Resource profiling (CPU time, utilisation, memory), separate from latency runs.

Each (profile, workload, run) executes in a fresh interpreter process so that
peak-memory figures are not contaminated by earlier work. Measurements:
  * cpu_time_s      : user + system CPU time of the process for the workload
  * wall_time_s     : wall-clock duration of the workload
  * cpu_utilisation : cpu_time_s / wall_time_s (single-threaded upper bound 1.0)
  * rss_delta_kib   : peak resident set size increase over the pre-workload baseline
  * py_peak_kib     : peak Python-heap allocation (tracemalloc), measured in a
                      second pass because tracemalloc perturbs timing
"""
from __future__ import annotations

import argparse
import json
import resource
import subprocess
import sys
import time
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]

CHILD = r"""
import json, os, resource, sys, time, tracemalloc
sys.path.insert(0, {src!r})
from suci5g import get_scheme, parse_imsi_supi
sid, workload, n = {sid}, {workload!r}, {n}
s = get_scheme(sid)
x = parse_imsi_supi("imsi-999700000000001", 2).scheme_input()
priv, pubb = s.generate_hn_keypair(); pub = s.load_hn_public_key(pubb)
outs = [s.conceal(x, pub) for _ in range(n)] if workload == "deconceal" else None
def work():
    if workload == "conceal":
        for _ in range(n): s.conceal(x, pub)
    elif workload == "deconceal":
        for o in outs: s.deconceal(o, priv)
    else:
        for _ in range(n): s.generate_hn_keypair()
for _ in range(min(100, n)): s.deconceal(s.conceal(x, pub), priv)
base_rss = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
r0 = resource.getrusage(resource.RUSAGE_SELF); w0 = time.perf_counter()
work()
w1 = time.perf_counter(); r1 = resource.getrusage(resource.RUSAGE_SELF)
cpu = (r1.ru_utime - r0.ru_utime) + (r1.ru_stime - r0.ru_stime)
tracemalloc.start(); work(); _, peak = tracemalloc.get_traced_memory(); tracemalloc.stop()
print(json.dumps(dict(cpu_time_s=cpu, wall_time_s=w1 - w0, cpu_utilisation=cpu / (w1 - w0),
      rss_delta_kib=r1.ru_maxrss - base_rss, peak_rss_kib=r1.ru_maxrss, py_peak_kib=peak / 1024,
      voluntary_ctx_switches=r1.ru_nvcsw - r0.ru_nvcsw, involuntary_ctx_switches=r1.ru_nivcsw - r0.ru_nivcsw)))
"""


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--iterations", type=int, default=10_000)
    ap.add_argument("--runs", type=int, default=5)
    ap.add_argument("--label", default="final")
    ap.add_argument("--out", type=Path, default=ROOT / "results" / "raw")
    args = ap.parse_args(argv)
    rows = []
    for run in range(1, args.runs + 1):
        order = [("A", 1), ("B", 2)] if run % 2 else [("B", 2), ("A", 1)]  # alternate order
        for prof, sid in order:
            for workload in ("conceal", "deconceal", "hn_keygen"):
                code = CHILD.format(src=str(ROOT / "src"), sid=sid, workload=workload, n=args.iterations)
                res = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, check=True)
                r = json.loads(res.stdout)
                rows.append({"run": run, "profile": prof, "workload": workload, "iterations": args.iterations, **r})
                print(f"run {run} {prof} {workload}: cpu {r['cpu_time_s']:.3f}s util {r['cpu_utilisation']:.3f} "
                      f"rss+{r['rss_delta_kib']} KiB py_peak {r['py_peak_kib']:.1f} KiB", flush=True)
    out = args.out / args.label
    out.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(rows).to_csv(out / "resources.csv", index=False)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
