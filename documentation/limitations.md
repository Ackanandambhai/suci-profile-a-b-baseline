# Limitations and Assumptions

## Implementation

1. Only IMSI-type SUPIs are supported by the SUCI/NAS encoder; the
   network-specific-identifier test vectors are verified at the scheme level.
2. The NAS parser handles only what capture analysis requires (initial
   Registration Request and 5GMM message classification with NEA0); it is not
   a general NAS decoder.
3. Key protection is limited to file permissions (0600); no HSM or key
   rotation policy is modelled.
4. The null protection scheme is excluded by design and cannot be registered.

## Validation

5. All printed Annex C.4 values were verified against TS 33.501 V19.7.0. The
   ICB of the two network-specific-identifier vectors is not printed in the
   specification and is verified only through the Open5GS test data and this
   implementation's KDF.
6. Cross-implementation validation covers UERANSIM's UE-side code. Open5GS's
   SIDF is exercised only in the end-to-end experiments, which are pending.
7. Passing negative tests demonstrates robust handling of the tested inputs,
   not the absence of vulnerabilities; side-channel resistance is inherited
   from OpenSSL and was not measured.

## Measurements

8. Measurements were taken on a laptop with the `powersave` governor
   (intel_pstate, dynamic scaling) and turbo enabled, as in normal use. This
   produces a sparse tail of slow iterations (below 1 %) and some run-to-run
   variation; fixing the frequency would reduce dispersion but requires
   privileged changes and was not done. Absolute values are host-specific.
9. Python and binding overhead is included in every timing and dominates the
   symmetric steps for short inputs.
10. Instrumented phase timings include timer overhead (≈ tens of ns per phase).
11. RSS accounting cannot resolve the per-operation working set; the Python
    heap peak excludes allocations inside OpenSSL.
12. CPU frequency is sampled only at the start and end of each run, so it
    shows the idle frequency rather than the frequency during measurement;
    core temperature stayed between 50 and 54 °C.
13. Statistical inference uses five runs; confidence intervals are accordingly
    wide on noisy hosts. The number of runs can be raised in `configs/experiment.yaml`.

## Network integration

14. The network experiments ran on a single host over the loopback interface
    with 30 registrations per profile; SMF and UPF were not started, so PDU
    session establishment is not covered. The capture point is N2, so UE-side
    concealment time is not contained in the network intervals.
15. UERANSIM simulates the radio link; registration latency reflects core
    network processing and loopback signalling, not a commercial RAN.
16. UERANSIM Profile A uses a non-cryptographic, clock-seeded generator for the
    ephemeral key (source observation); network experiments with Profile A are
    therefore valid for performance and interoperability but not as a model of
    a secure UE implementation.

## Scope

17. Post-quantum and hybrid schemes are prepared architecturally but not
    implemented in this phase.
