"""Builds results/validation/validation_report.md from the pytest JUnit XML,
the official test-vector file and (if present) the UERANSIM interoperability result."""
import json
import xml.etree.ElementTree as ET
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
VAL = ROOT / "results" / "validation"


def main() -> int:
    tree = ET.parse(VAL / "pytest_junit.xml")
    cases = defaultdict(lambda: {"passed": 0, "failed": 0, "skipped": 0})
    failures = []
    for tc in tree.iter("testcase"):
        mod = tc.get("classname", "").split(".")[-1]
        if tc.find("failure") is not None or tc.find("error") is not None:
            cases[mod]["failed"] += 1
            failures.append(f"{tc.get('classname')}::{tc.get('name')}")
        elif tc.find("skipped") is not None:
            cases[mod]["skipped"] += 1
        else:
            cases[mod]["passed"] += 1
    vec = json.loads((ROOT / "test_vectors/ts33501_annex_c4_ecies.json").read_text())
    lines = [
        "# Correctness and security validation report", "",
        f"Generated: {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')}", "",
        "## Official test vectors", "",
        f"Source: {vec['source']['document']}, clauses {', '.join(vec['source']['clauses'])}.", "",
        "Each vector is checked for: home-network public key derived from the private key, ephemeral public key, "
        "shared secret computed on both the UE and the SIDF side, X9.63 KDF output (library and reference "
        "implementations), encryption key, ICB and MAC key partitioning, AES-128-CTR ciphertext and its inverse, "
        "truncated HMAC-SHA-256 tag, complete scheme output, de-concealment, and the recovered MSIN.", "",
        "## Test summary by module", "", "| Module | Passed | Failed | Skipped |", "|---|---|---|---|",
    ]
    for mod, c in sorted(cases.items()):
        lines.append(f"| {mod} | {c['passed']} | {c['failed']} | {c['skipped']} |")
    tot = {k: sum(c[k] for c in cases.values()) for k in ("passed", "failed", "skipped")}
    lines += [f"| **Total** | **{tot['passed']}** | **{tot['failed']}** | **{tot['skipped']}** |", ""]
    if failures:
        lines += ["## Failures", ""] + [f"- {f}" for f in failures] + [""]
    interop = VAL / "ueransim_interop.json"
    if interop.exists():
        r = json.loads(interop.read_text())
        lines += [
            "## Cross-implementation check (UERANSIM)", "",
            f"UERANSIM commit `{r['ueransim_commit']}`. With the official ephemeral private keys, UERANSIM reproduced the "
            f"Annex C.4.3.1 scheme output: {r['vector_match'].get('A')}; Annex C.4.4.1: {r['vector_match'].get('B')}.",
            f"Fresh UERANSIM concealments de-concealed by this implementation: Profile A {r['random']['A']['ok']}/"
            f"{r['count_per_profile']}, Profile B {r['random']['B']['ok']}/{r['count_per_profile']}. "
            f"Distinct ephemeral keys: A {r['distinct_ephemeral_keys']['A']}, B {r['distinct_ephemeral_keys']['B']}.", "",
        ]
    lines += ["## Verdict", "", "PASS" if tot["failed"] == 0 else "FAIL", ""]
    (VAL / "validation_report.md").write_text("\n".join(lines))
    print("\n".join(lines[-3:]))
    return 0 if tot["failed"] == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
