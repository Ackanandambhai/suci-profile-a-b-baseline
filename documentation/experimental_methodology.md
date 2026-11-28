# Experimental Methodology

## 1. Objective

To measure, under identical conditions, the computational cost and the
communication overhead of SUCI concealment and de-concealment with ECIES
Profile A and Profile B, as a classical baseline for later post-quantum and
hybrid schemes.

## 2. Workload

- SUPI `imsi-999700000000001` (MCC 999, MNC 70, MSIN `0000000001`), scheme
  input `00 00 00 00 10` (5 octets).
- One provisioned home-network key pair per profile and run, reused for all
  concealments, as in operation. Every concealment generates a fresh ephemeral
  key pair.
- Home-network key generation is measured separately.

## 3. Measured quantities

| Quantity | Definition | Script |
|---|---|---|
| Concealment latency | wall time of `scheme.conceal()` (ephemeral key generation to scheme output) | `latency_benchmark.py` |
| De-concealment latency | wall time of `scheme.deconceal()` (parsing to plaintext) | same |
| Operation-wise times | concealment: ephemeral key generation, shared secret, KDF, AES encryption, MAC generation; de-concealment: parsing and point validation, shared secret, KDF, MAC verification, AES decryption | same (instrumented methods) |
| Home-network key generation | wall time of `generate_hn_keypair()` | same |
| Throughput | operations per second over a back-to-back batch of N concealments, then N de-concealments, single thread | same |
| CPU time and utilisation | user + system CPU time of a fresh process executing N operations; CPU time / wall time | `resource_profile.py` |
| Memory | peak RSS of that process; increase of peak RSS during the workload; peak Python-heap allocation (tracemalloc, separate pass) | same |
| Sizes | key sizes, ciphertext, tag, scheme output, NAS SUCI contents and IE, SUCI string length | `analyze_results.py` (computed from real outputs) |

## 4. Protocol

| Phase | Iterations per profile | Runs | Warm-up | Purpose |
|---|---|---|---|---|
| Smoke | 100 | 1 | 10–100 | pipeline check |
| Preliminary | 1,000 | 5 | 100 | stability check |
| Final | 10,000 | 5 | 100 per profile per run | reported results |

Within each run the order of the two profiles is shuffled with a recorded
pseudo-random seed (`configs/experiment.yaml`, default 20261127); the resource
profiling alternates the order between runs. For each profile in each run:
warm-up (discarded) → end-to-end loop → instrumented loop → key-generation loop
→ throughput batch.

Controls:
- `time.perf_counter_ns` (monotonic, 1 ns reported resolution);
- the cyclic garbage collector is disabled inside timed loops;
- no printing, file I/O or plotting occurs inside timed regions; results are
  stored in pre-allocated arrays and written after each run;
- every de-concealed plaintext is compared with the input outside the timed
  region, and the run aborts on any mismatch;
- resource profiling runs in separate processes, after and independently of the
  latency runs, so that instrumentation (`tracemalloc`) cannot affect latency;
- CPU frequency, governor, turbo state, load average and temperatures are
  recorded at the start and end of every run (`metadata.json`).

Recommended host preparation on the target laptop (not automated because it
needs privileges): AC power, performance governor, closed background
applications, no concurrent benchmarks, and a few minutes of idle time before
the final run.

## 5. Statistical analysis

Per profile and operation, on the pooled 50,000 samples: mean, median,
standard deviation, variance, minimum, maximum, P95, P99 and inter-quartile range.

Iterations within one run share the same process state and are therefore not
independent experimental units. The **run** is the unit of inference:

- the 95 % confidence interval of the mean uses a Student-t interval over the
  five per-run means (4 degrees of freedom);
- the Profile A versus Profile B comparison uses Welch's t-test on per-run means
  with Hedges' g as effect size;
- as a distribution-level complement, the Mann–Whitney U test and Cliff's delta
  (δ = 2U / (n₁n₂) − 1) are computed on pooled samples; their p-values are
  reported but overstate certainty because pooled iterations are not independent;
- percentage differences are `(B − A) / A × 100`, on medians (robust) and on means.

No observation is removed; distribution plots are truncated at P99.5 for
readability only, and all statistics use the full data.

## 6. Outputs

- `results/raw/<label>/latency_end_to_end.csv.gz`, `latency_phases.csv.gz`,
  `hn_keygen.csv.gz` – every individual measurement in nanoseconds;
  `throughput.csv`, `resources.csv`, `metadata.json`.
- `results/processed/<label>/` – per-run summaries and statistics.
- `results/tables/<label>/` – CSV, LaTeX and Markdown tables.
- `results/figures/<label>/` – 18 figures, each as PNG (300 dpi), PDF and SVG.

## 7. Measurement limitations

- Measurements include CPython interpreter and `cryptography` binding overhead
  (object construction, argument conversion). For the symmetric steps on a
  5-octet input this overhead dominates: the reported AES time mainly reflects
  cipher-context creation, not AES throughput.
- Phase timings add about two timer calls per phase; their sum therefore
  slightly exceeds the end-to-end time, which is measured without instrumentation.
- The OpenSSL implementations are constant-time and assembly-optimised; the
  absolute values are not representative of UE baseband or USIM implementations,
  and ratios between profiles depend on the library's curve-specific optimisations.
- Peak RSS is dominated by the interpreter and library baseline; the per-operation
  working set is below the resolution of RSS accounting, which is why the RSS
  increase is reported as zero. The tracemalloc peak captures Python-level
  allocations only, not OpenSSL's internal allocations.
- The reported results were measured on bare-metal hardware (no
  virtualisation); dynamic frequency scaling remained enabled, and the
  run-to-run dispersion is visible in the confidence-interval figure.
