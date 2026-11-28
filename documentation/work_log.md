# Work Log

Times in UTC. Commands are given relative to the project root.

## 2026-11-27 16:30 – Environment inspection
- Objective: inventory target directory and development environment.
- Result: target project directory empty. Development environment: CPython
  3.13.18, cryptography 50.0.1 (OpenSSL 4.0.2 bundled), system OpenSSL 3.0.13.
- Limitation: 3gpp.org and etsi.org not reachable from the development shell.

## 16:33 – Reference acquisition
- Commands: `git clone` of UERANSIM, Open5GS (commits in `environment/repositories.json`).
- ETSI deliverable index consulted: latest TS 133 501 is V19.7.0 (2026-08);
  Annex C.3/C.4 text extracted and compared with Open5GS `tests/crypt/ecies-test.c`.
- Verification: all compared values identical.
- Files: `test_vectors/ts33501_annex_c4_ecies.json`.

## 16:36 – Source inspection
- UERANSIM: Profile A and B implemented; Profile A ephemeral key from a clock-seeded LCG.
- Open5GS: SIDF in `lib/sbi/conv.c`; tag compared with `memcmp`; expected tag logged on failure; key-file parsers require fixed DER layouts.

## 16:38 – Library implementation
- Files: `src/suci5g/{encoding,kdf,errors,suci,ue,sidf,keys}.py`, `src/suci5g/schemes/{base,ecies}.py`.
- Reference: TS 33.501 Annex C.3; TS 24.501 9.11.3.4; TS 23.003 2.2B.

## 16:41 – Validation
- Command: `python -m pytest -q`.
- First result: 87 passed, 4 failed. Causes: (i) test assumption that x = 0 is
  not on P-256 was wrong (x = 0 is a valid x-coordinate), replaced with x = 1
  (non-residue, verified by Euler's criterion); (ii) expected NAS octets for
  MNC 260 were miscalculated in the test; (iii) a malformed hex literal in a test.
  No implementation change was required.
- Final result: 99 passed (after adding key-format and NAS tests).

## 16:43 – Smoke and preliminary benchmarks
- Commands: `benchmarks/latency_benchmark.py --iterations 100 --runs 1 --label smoke`;
  `--iterations 1000 --runs 5 --label preliminary`; `resource_profile.py`; `analyze_results.py`.
- Verification: all outputs recovered; distinct ephemeral keys.

## 16:44 – Final benchmark (reference host)
- Command: `--iterations 10000 --runs 5 --warmup 100 --label final`, resource profiling, analysis.
- Duration ≈ 2 min. 0 correctness failures.
- Figures inspected; label collisions corrected (value labels above error bars, wrapped tick labels, increased headroom).

## 16:48 – UERANSIM interoperability
- Command: `interop/run_ueransim_interop.py --count 1000`.
- Result: UERANSIM reproduces C.4.3.1 and C.4.4.1 outputs; 1,000/1,000 per profile de-concealed.
- Network environment: kernel SCTP unavailable in the development environment → end-to-end experiments deferred to the laboratory host.

## 16:50 – Network scripts and configuration rendering
- Files: `scripts/network/*`, `configs/experiment.yaml`, `benchmarks/analyze_captures.py`, `src/suci5g/nas.py`.
- Verification: configuration rendering tested; keys generated during the test were deleted so that keys are created only on the target machine.

## 16:52 – Pipeline test from a clean copy
- Command: `scripts/run_all.sh setup validate bench-smoke analyze`.
- Error: pandas LaTeX export requires Jinja2 → added to requirements; re-run passed.
- Audit: absolute paths in benchmark logs → scripts changed to print project-relative paths; existing logs sanitised (paths only). Audit clean.

## 16:55 – Documentation
- Files: `README.md`, `documentation/*.md`, `pqc/README.md`, `hybrid/README.md`.

## 17:21 – Execution on the target laptop (i5-9300H, Ubuntu 26.04.1)
- Command: `bash scripts/run_all.sh all references repositories interop`.
- Error 1: `run_all.sh` invoked itself directly and the execute permission had been lost in transfer → the `all` stage now calls `bash "$0"`; permissions restored with `chmod +x`.
- Error 2: system Python 3.14 lacked `ensurepip` (Debian `python3.14-venv` not installed) → `setup_environment.sh` now selects only interpreters providing `venv` and `ensurepip`, and removes an incomplete `.venv`. No system package was installed.
- Result: environment with Python 3.14.7; validation 99 passed; smoke, preliminary and final benchmarks completed with 0 correctness failures; 18 figures per label regenerated.
- Error 3: audit flagged an absolute home path inside the log of the failed setup attempt → path replaced by `$PROJECT_ROOT`; setup errors are now written with project-relative paths.
- Documentation updated with the laptop measurements; the development-host run is superseded.

## 17:41 – Remaining stages on the target laptop
- Command: `bash scripts/run_all.sh audit references repositories interop`.
- Audit: no findings. References: 12 documents downloaded and hashed (`references/manifest.json`); TS 23.003 and TS 24.501 resolved to V20.1.0.
- Repositories: UERANSIM `4f45e18f`, Open5GS `00c0b10a4` checked out.
- Interop (laptop build): UERANSIM reproduces C.4.3.1 and C.4.4.1; 1,000/1,000 per profile de-concealed; passed.
- Test vectors re-verified against the text of `33501-j70.docx`: all printed values match.

## 17:48 – Network laboratory on the target laptop
- `network-check`: no Open5GS, UERANSIM, MongoDB or tshark present.
- `network-install`: apt build dependencies and tshark installed after confirmation; SCTP module loaded with `sudo modprobe sctp`; UERANSIM v3.3.0 and Open5GS v2.8.0-475-g00c0b10 built from the pinned commits into the project; MongoDB 9.0.8 (Ubuntu 26.04 build, SHA-256 verified) unpacked into `packages/mongodb`.
- Errors resolved: version check aborted the script under `pipefail` (SIGPIPE from `head`) → replaced; SCTP detection used `lsmod | grep -q` with the same problem → reads `/proc/modules`; a stale copy of two scripts had been transferred → all changed files compared and re-sent.
- `lab-start`: MongoDB, 9 Open5GS NFs and the gNB started without root; NG Setup successful. `network-subscriber`: subscriber provisioned with pymongo. `network-provision`: project keys installed into the project-local Open5GS (backup of default keys kept).

## 18:19 – Registration experiments
- Captures were initially not written because the root-owned tshark could not write into the project directory → capture to `/tmp`, then copy and hand back to the user; capture start is awaited before the UE is launched.
- Analysis: tshark could not open the capture files in the project directory (AppArmor confinement) → captures are streamed to tshark on standard input.
- 30 registrations per profile, alternating; 60/60 successful; 60/60 SUCIs de-concealed by the project SIDF.
- Results: SUCI IE 55/56 octets; Registration Request → Authentication Request 4.25/5.08 ms (median, A/B); Registration Complete about 219 ms for both (no significant difference).

## 18:42 – Final audit
- Findings only in logs (absolute paths printed by MongoDB, meson/ninja and the capture runner; apt repository listings) and in the Open5GS configuration backup.
- `audit_anonymity.py --sanitize` (run by the `audit` stage) now replaces the home directory, user and host name in `logs/` and removes apt repository lines; files written within the last two minutes are skipped. Configuration backups are excluded from the audit because they must remain exact copies for restoration (they are also excluded from version control). Measurement data and captures are not modified.
- 18:49 `lab-stop`: laboratory stopped. 18:51 `audit`: 3 log files sanitised; no findings. All stages of the classical baseline completed on the target laptop.
