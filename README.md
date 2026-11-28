# SUCI Protection Schemes: Classical ECIES Baseline (Profile A and Profile B)

This project implements, validates and benchmarks the SUPI-to-SUCI concealment
mechanisms standardised in 3GPP TS 33.501 Annex C:

| Protection scheme | Identifier | Key agreement | Ephemeral key | KDF | Encryption | MAC |
|---|---|---|---|---|---|---|
| ECIES Profile A | 1 | X25519 (Curve25519) | 32 octets | ANSI X9.63, SHA-256 | AES-128-CTR | HMAC-SHA-256, 8-octet tag |
| ECIES Profile B | 2 | ECDH on secp256r1 | 33 octets (compressed) | ANSI X9.63, SHA-256 | AES-128-CTR | HMAC-SHA-256, 8-octet tag |

The null protection scheme is outside the scope of the study and cannot be
registered in the framework. The scheme interface is designed so that ML-KEM
(FIPS 203) and hybrid ECC/ML-KEM schemes can be added later without changes to
the SUCI encoding, SIDF, benchmarking or analysis code (see `pqc/README.md`).

## Status

| Component | Status | Evidence |
|---|---|---|
| Profile A and B implementation | complete | `src/suci5g/` |
| Official TS 33.501 Annex C.4 vectors (4 vectors, all intermediate values) | pass | `results/validation/validation_report.md` |
| Negative and robustness tests | pass (99 tests in total) | `tests/` |
| Cross-check with UERANSIM SUCI code (2 x 1,000 fresh SUCIs + official vectors) | pass | `results/validation/ueransim_interop.json` |
| Benchmark framework, statistics, figures | complete | `benchmarks/`, `results/` |
| Benchmark on the target laptop (i5-9300H, 5 x 10,000 iterations) | complete | `results/*/final/`, `documentation/results_and_discussion.md` |
| UERANSIM + Open5GS laboratory built on the laptop | complete | `scripts/network/install_lab.sh`, `environment/lab_versions.json` |
| Registration experiments (30 + 30, NGAP captures) | complete: 60/60 successful, 60/60 SUCIs cross-checked | `results/*/network/`, `documentation/network_integration.md` |

The benchmark results in `results/` were measured on the target laptop
(Intel Core i5-9300H, Ubuntu 26.04.1, Python 3.14.7, OpenSSL 4.0.2 via
`cryptography` 50.0.1); conditions of every run are recorded in
`results/raw/final/metadata.json`.

## Quick start

```bash
cd "$HOME/5gsuci"
bash scripts/run_all.sh setup validate          # environment + correctness gate
bash scripts/run_all.sh bench-smoke bench-preliminary bench-final analyze
bash scripts/run_all.sh references repositories interop   # specifications, sources, cross-check
bash scripts/run_all.sh network-check network-provision network-run network-analyze
bash scripts/run_all.sh audit
```

Stages are idempotent and recorded in `logs/progress.json`; completed stages are
skipped unless `--force` is given. Benchmark stages refuse to run until the
`validate` stage has passed. Stages that need privileges (`network-provision`,
possibly `network-run`) list the exact system changes and ask for confirmation
before using `sudo`; a backup of every modified Open5GS file is stored under
`configs/open5gs/backups/`.

## Layout

```text
src/suci5g/            library: encoding, KDF, schemes (ECIES A/B), SUCI, UE, SIDF, keys, NAS helper
tests/                 official-vector, negative, key-format and NAS tests
test_vectors/          TS 33.501 Annex C.4 data (JSON, with provenance)
benchmarks/            latency, throughput and resource benchmarks; statistics and figures; capture analysis
interop/               UERANSIM SUCI harness and cross-implementation check
scripts/               run_all.sh, reference/repository fetchers, audit, network scripts
configs/               experiment parameters; reference and generated UERANSIM/Open5GS configurations
keys/profile_a|b/      home-network keys generated locally (mode 0600, never committed)
results/               raw/ processed/ tables/ figures/ validation/
documentation/         methodology, mathematics, security analysis, results, limitations, work log
environment/           requirements, lock file, setup script, system information, repository pins
pqc/, hybrid/          extension points for post-quantum and hybrid schemes (not implemented)
```

## Library example

```python
from suci5g import UsimProfile, HomeNetworkKeyStore, Sidf, get_scheme, parse_imsi_supi

scheme = get_scheme(1)                                  # ECIES Profile A
hn_priv, hn_pub = scheme.generate_hn_keypair()
ue = UsimProfile(parse_imsi_supi("imsi-999700000000001", mnc_length=2),
                 routing_indicator="0000", protection_scheme_id=1,
                 hn_public_key_id=1, hn_public_key_bytes=hn_pub)
suci = ue.conceal()                                     # fresh ephemeral key per call
print(suci.to_string())                                 # suci-0-999-70-0000-1-1-<scheme output>
keystore = HomeNetworkKeyStore(); keystore.add(1, 1, hn_priv)
print(Sidf(keystore).deconceal(suci))                   # imsi-999700000000001
```

## Documentation

- `documentation/thesis_baseline_report.md` – consolidated baseline report
- `documentation/implementation_methodology.md`
- `documentation/mathematical_foundations.md`
- `documentation/standards_and_references.md`
- `documentation/experimental_methodology.md`
- `documentation/security_analysis.md`
- `documentation/network_integration.md`
- `documentation/results_and_discussion.md`
- `documentation/limitations.md`
- `documentation/work_log.md`

## Third-party software

The implementation uses the `cryptography` package (Apache-2.0/BSD) and its
bundled OpenSSL for all elliptic-curve, AES, SHA-256 and HMAC primitives.
UERANSIM (GPL-3.0) and Open5GS (AGPL-3.0) are used unmodified as external
systems; `interop/ueransim_suci_harness.cpp` is compiled against a UERANSIM
source tree and mirrors one UERANSIM function for testing purposes. Reference
configuration files under `configs/*/reference-*` are copied from those
projects at the commits listed in `environment/repositories.json`.
