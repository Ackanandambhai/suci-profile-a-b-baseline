# Results and Discussion

## 1. Experimental platform and scope

All values in this document were measured on the target laptop
(`results/*/final/`, `results/raw/final/metadata.json`):

| Item | Value |
|---|---|
| Processor | Intel Core i5-9300H @ 2.40 GHz (4 cores, 8 threads, turbo up to 4.1 GHz enabled) |
| Memory | 16 GB (14.99 GiB usable) |
| Operating system | Ubuntu 26.04.1 LTS, kernel 7.0.0-44-generic, bare metal (no virtualisation) |
| CPU frequency governor | `powersave` (intel_pstate, dynamic scaling) |
| Python | CPython 3.14.7 (project-local virtual environment) |
| Cryptographic backend | `cryptography` 50.0.1 with bundled OpenSSL 4.0.2 (system OpenSSL 3.5.5 not used) |
| Protocol | 5 independent runs × 10,000 measured iterations per profile, 100 warm-up iterations per profile and run, randomised profile order |
| Run conditions | load average 0.53–0.86 at run start; core temperature 50–54 °C |

Correctness during measurement: 100,000 concealment/de-concealment pairs per
profile (end-to-end and instrumented loops) recovered the original MSIN without
a single failure, and every run used 10,000 distinct ephemeral keys per profile.

An earlier pipeline-validation run on a virtualised 2-vCPU development host
showed the same ordering of the profiles but with much larger dispersion (IQR
16–19 µs versus 2–3 µs here); it is superseded by the measurements below.

## 2. End-to-end latency (µs)

| Operation | Profile | Mean | 95 % CI (runs) | Median | SD | P95 | P99 | IQR | Min |
|---|---|---|---|---|---|---|---|---|---|
| Concealment | A | 93.31 | 87.71 – 98.90 | 89.78 | 12.47 | 105.95 | 162.30 | 2.88 | 87.68 |
| Concealment | B | 107.63 | 105.89 – 109.36 | 105.90 | 10.64 | 118.82 | 161.96 | 3.08 | 101.53 |
| De-concealment | A | 58.10 | 54.53 – 61.67 | 55.90 | 8.48 | 63.74 | 100.86 | 1.89 | 54.20 |
| De-concealment | B | 111.39 | 109.79 – 112.99 | 109.66 | 10.40 | 123.25 | 165.07 | 3.13 | 105.28 |

Comparison (B relative to A):

| Operation | Δ median | Δ mean | Welch t (run means) | p | Hedges' g | Cliff's δ (pooled) |
|---|---|---|---|---|---|---|
| Concealment | +17.9 % | +15.3 % | 6.78 | 0.001 | 3.87 | 0.90 |
| De-concealment | +96.2 % | +91.7 % | 37.83 | < 0.001 | 21.61 | 0.99 |

Profile A is faster on both sides: by about 16 µs (18 %) for concealment and by
a factor of almost two for de-concealment. Both differences are significant at
the run level with very large effect sizes, and the pooled distributions barely
overlap (Cliff's δ ≥ 0.90).

The distributions are narrow (IQR 2–3 µs) with a sparse right tail: maxima of
0.2–0.56 ms occur in fewer than 1 % of iterations and are attributable to
operating-system scheduling and frequency transitions. The wider confidence
interval of Profile A concealment is caused mainly by run 5, whose mean
(100.8 µs) is raised by such tail events while its median (91.9 µs) is close
to the other runs (89.0–92.0 µs).

## 3. Operation-wise breakdown (median, µs)

| Concealment phase | A | B | Δ B vs A | | De-concealment phase | A | B | Δ B vs A |
|---|---|---|---|---|---|---|---|---|
| ephemeral key generation | 37.48 | 26.84 | −28.4 % | | parse + point validation | 4.98 | 30.64 | +515 % |
| shared secret | 30.68 | 52.95 | +72.6 % | | shared secret | 30.62 | 53.14 | +73.6 % |
| KDF | 6.42 | 7.26 | +13.0 % | | KDF | 5.92 | 7.13 | +20.3 % |
| AES-128-CTR encrypt | 10.48 | 12.04 | +14.9 % | | MAC verify | 3.93 | 4.82 | +22.5 % |
| HMAC + truncation | 4.76 | 4.93 | +3.6 % | | AES-128-CTR decrypt | 10.53 | 12.23 | +16.2 % |

All phase differences are significant at the run level (p ≤ 0.019).

Interpretation:

1. **Shared-secret computation** is the dominant asymmetric cost and is about
   73 % more expensive for P-256 (variable-base scalar multiplication on a
   Weierstrass curve) than for X25519 (Montgomery ladder).
2. **Ephemeral key generation is cheaper for P-256** (−28 %): OpenSSL computes
   fixed-base multiplications on P-256 with precomputed tables, whereas X25519
   key generation uses the generic ladder. This partly offsets the shared-secret
   cost on the UE side and explains why the concealment gap (18 %) is much
   smaller than the de-concealment gap (96 %).
3. **Point decompression and validation** costs about 31 µs for Profile B
   (a modular square root, `a^((p+1)/4) mod p`, plus on-curve checks) against
   5 µs for Profile A, whose 32-octet u-coordinate needs no decompression.
   Together with the shared secret, this is why Profile B de-concealment costs
   about twice as much.
4. The **symmetric part** (KDF + AES + HMAC) totals about 21.7 µs (A) and
   24.2 µs (B) for concealment, i.e. 23–24 % of the end-to-end time. For a
   5-octet input these values are dominated by Python object construction
   rather than by the cipher or hash computation. The symmetric primitives are
   identical in both profiles, so the 4–22 % differences observed in these
   phases are not algorithmic. Plausible contributors are the one-octet longer
   `SharedInfo1` of Profile B and processor state after the preceding curve
   operation (cache contents, frequency); they were not investigated further.
5. The sums of the phase medians (89.8 µs for A and 104.0 µs for B on the
   concealment side) agree closely with the uninstrumented end-to-end medians
   (89.8 µs and 105.9 µs), so the instrumentation overhead is small.

## 4. Home-network key generation (µs)

| Profile | Mean | 95 % CI | Median | P95 |
|---|---|---|---|---|
| A | 34.40 | 33.86 – 34.93 | 33.76 | 35.02 |
| B | 22.70 | 22.35 – 23.05 | 22.31 | 23.07 |

P-256 key generation is 34 % faster (median; p < 0.001), for the fixed-base
reason above. Key generation is an infrequent provisioning operation and is not
on the registration path.

## 5. Throughput (single thread, operations per second, mean ± SD over 5 runs)

| Profile | Concealment | De-concealment |
|---|---|---|
| A | 10,989 ± 235 | 17,518 ± 1,025 |
| B | 9,614 ± 160 | 9,216 ± 180 |

For an SIDF the relevant figure is de-concealment throughput: Profile A
sustains about 1.9 times the rate of Profile B per core in this software stack.

## 6. CPU and memory

| Profile | Workload | CPU time per operation (µs, mean ± SD) | CPU utilisation |
|---|---|---|---|
| A | concealment | 92.0 ± 4.8 | 0.999 |
| A | de-concealment | 57.2 ± 5.3 | 0.999 |
| A | key generation | 34.2 ± 1.1 | 0.998 |
| B | concealment | 110.7 ± 8.0 | 0.999 |
| B | de-concealment | 111.6 ± 11.6 | 1.000 |
| B | key generation | 24.1 ± 2.5 | 0.998 |

All workloads are single-threaded and CPU-bound (utilisation ≈ 1.0 of one
core); CPU time per operation agrees with the wall-clock latencies. Peak
resident memory of the measuring process was 78.8–78.9 MiB for every
workload, which is the interpreter and library baseline; the workloads added
no measurable resident memory, and the peak Python-heap allocation during
10,000 operations stayed below 1 KiB. Memory is therefore not a
differentiating factor between the two classical profiles; it is expected to
become one for ML-KEM (larger keys and ciphertexts).

## 7. Sizes and communication overhead (octets)

| Item | Profile A | Profile B |
|---|---|---|
| Home-network private key | 32 | 32 |
| Home-network public key (provisioned) | 32 | 33 (compressed) |
| Ephemeral public key | 32 | 33 |
| Plaintext (BCD MSIN, 10 digits) | 5 | 5 |
| Ciphertext | 5 | 5 |
| MAC tag | 8 | 8 |
| Scheme output | 45 | 46 |
| 5GS mobile identity contents | 53 | 54 |
| 5GS mobile identity IE (LV-E) | 55 | 56 |
| SUCI string (characters) | 113 | 115 |
| Overhead over the clear MSIN | 40 | 41 |

The protection overhead is 40–41 octets per Registration Request; the
one-octet difference between the profiles is the point-compression prefix.

## 8. Discussion

- Both profiles are inexpensive in absolute terms: about 0.1 ms per operation
  at the median and below 0.17 ms at P99, even with interpreter overhead.
- At the SIDF, Profile A needs about half the CPU time of Profile B per
  de-concealment; at the UE, the advantage of Profile A is smaller (18 %)
  because P-256 key generation is faster.
- The relative ordering is explained by the curve arithmetic, not by the
  symmetric components, which are identical in both profiles.
- For the post-quantum phase, the baseline is ≈45 octets of scheme output and
  roughly 55–110 µs per operation in this software stack. ML-KEM will enlarge
  the transmitted data by more than an order of magnitude (768–1,568-octet
  ciphertexts), while its computational cost is expected to be of the same
  order as ECDH; the same harness will quantify both effects.

## 9. Network integration results (UERANSIM + Open5GS on the same laptop)

Setup: UERANSIM v3.3.0 (commit `4f45e18`), Open5GS v2.8.0-475-g00c0b10
(commit `00c0b10`), MongoDB 9.0.8, all built and run inside the project on the
measurement laptop; NRF, SCP, AUSF, UDM, UDR, PCF, NSSF, BSF and AMF active;
home-network keys generated by this project (identifier 1: Profile A,
identifier 2: Profile B). 30 independent initial registrations per profile,
alternating A and B, one NGAP capture per registration on the loopback
interface (tshark 4.6.4).

**Correctness.** 60/60 registrations and authentications succeeded. Every
captured SUCI was additionally de-concealed by this project's SIDF with the
same keys and yielded `imsi-999700000000001` (60/60), so Open5GS and the
independent implementation agree on every concealed identity produced by
UERANSIM.

**Sizes (octets, identical in all trials).**

| Item | Profile A | Profile B |
|---|---|---|
| Scheme output | 45 | 46 |
| 5GS mobile identity IE (SUCI) | 55 | 56 |
| NAS Registration Request | 65 | 66 |
| NGAP InitialUEMessage frame (loopback, incl. SCTP/IP) | 178 | 182 |

The measured IE sizes equal the values computed from the encoding rules
(Section 7). The Registration Request carries 6 octets beyond the mandatory
IEs (the UE security capability IE: identifier, length and 4 octets of
algorithm flags). The frame difference of 4 octets instead of 1 is most likely
due to the padding of SCTP DATA chunks to multiples of 4 octets.

**Latency (ms, n = 30 per profile).**

| Interval | Profile A median (mean ± 95 % CI) | Profile B median (mean ± 95 % CI) | Δ median | Welch p | Cliff's δ |
|---|---|---|---|---|---|
| Registration Request → Authentication Request (AMF → AUSF → UDM/SIDF → AV generation) | 4.25 (4.28 ± 0.08) | 5.08 (5.10 ± 0.07) | +0.83 (+19.4 %) | < 10⁻²² | 1.00 |
| Registration Request → Registration Accept | 14.31 (14.28 ± 0.18) | 15.07 (15.02 ± 0.23) | +0.76 (+5.3 %) | < 10⁻⁵ | 0.62 |
| Registration Request → Registration Complete | 219.46 (219.03 ± 0.93) | 218.63 (218.95 ± 0.80) | −0.83 (−0.4 %) | 0.89 | −0.02 |

Interpretation:

- The interval from the Registration Request to the Authentication Request is
  the part of the procedure that contains SUCI de-concealment in the UDM/SIDF.
  It is 0.83 ms longer with Profile B, and the two distributions do not overlap
  (Cliff's δ = 1.00). The same difference appears in the interval to the
  Registration Accept (+0.76 ms), whose remaining steps are identical for both
  profiles.
- This difference is much larger than the 54 µs de-concealment difference
  measured for this project's OpenSSL-based implementation (Section 2). The
  inspected Open5GS revision does not use OpenSSL for SUCI: it computes X25519
  with `curve25519-donna` and P-256 ECDH with a portable C implementation
  (`lib/crypt/ecc.c`, 64-bit limb arithmetic without curve-specific
  optimisation). The native Open5GS cost of Profile B is therefore dominated by
  that implementation choice; the ordering of the profiles is the same as in
  the microbenchmark.
- The time to the Registration Complete (about 219 ms) does not differ between
  the profiles (p = 0.89). About 200 ms of it elapses on the UE side between
  receiving the Registration Accept and sending the Registration Complete in
  UERANSIM, which masks the core-network difference. End-to-end registration
  latency in this simulator is therefore insensitive to the SUCI profile.
- UE-side concealment is not contained in any of these intervals, because the
  capture point (N2) lies after the UE has built the Registration Request.

Data: `results/raw/network/registration_trials.csv`,
`results/tables/network/registration_summary.csv`,
`results/tables/network/registration_comparison.csv`,
`results/figures/network/fig_network_registration_latency.{png,pdf,svg}`,
captures in `captures/profile_a/` and `captures/profile_b/`.

## 10. Figures

`results/figures/final/`: `fig_concealment_latency`, `fig_deconcealment_latency`,
`fig_operation_breakdown_conceal`, `fig_operation_breakdown_deconceal`,
`fig_hn_keygen_latency`, `fig_throughput`, `fig_cpu_utilisation`,
`fig_cpu_time_per_op`, `fig_memory_peak_rss`, `fig_memory_python_heap`,
`fig_sizes`, `fig_boxplot_*`, `fig_distribution_*`, `fig_cdf_*`,
`fig_confidence_intervals` (each in PNG 300 dpi, PDF and SVG);
`results/figures/network/fig_network_registration_latency`.
