# Security and Post-Quantum Vulnerability Analysis

This analysis distinguishes the security of the individual components and
separates theoretical arguments from experimental observations. The experiments
in this project test functional correctness and robustness; they do not prove
cryptographic security and do not demonstrate quantum attacks.

## 1. Security objective of SUCI

SUCI protects the permanent identifier against passive eavesdroppers on the
radio interface (TS 33.501 clause 6.12). Confidentiality of the MSIN relies on
ECIES; MCC, MNC, routing indicator, protection scheme identifier and
home-network public key identifier are transmitted in clear by design.

## 2. Classical security strength per component

| Component | Best known classical attack | Approximate strength | Basis |
|---|---|---|---|
| X25519 (Profile A) | Pollard rho on a subgroup of order ≈ 2^252 | ≈ 2^126 group operations ("128-bit class") | RFC 7748; SP 800-186 |
| P-256 ECDH (Profile B) | Pollard rho, n ≈ 2^256 | ≈ 2^128 | SP 800-57 Pt 1 Table 2 |
| AES-128-CTR (fresh key per SUCI) | exhaustive key search | 128 bits | SP 800-57 |
| HMAC-SHA-256 key (32 octets) | key search | 256 bits | FIPS 198-1 |
| 64-bit truncated tag | online forgery by guessing | success probability 2^-64 per attempt | Annex C.3.4 `maclen = 8` |
| X9.63 KDF with SHA-256 | — | not the bottleneck | SEC 1 |

The scheme as a whole is therefore limited by the elliptic-curve component
(≈128-bit classical). The 64-bit tag limits only online forgery attempts, each
of which requires an interaction with the SIDF; it does not affect
confidentiality. Assigning one "security level" to the whole scheme without
this distinction would be inaccurate.

## 3. Confidentiality and integrity

- **Confidentiality** of the MSIN reduces to the hardness of the Computational
  Diffie–Hellman problem on the chosen curve (and hence to ECDLP), with
  `SHA-256`-based key derivation and AES-128-CTR under a single-use key.
  Because `EK` and `ICB` are fresh for every SUCI, keystream reuse does not occur.
- **Integrity** of the ciphertext is provided by HMAC over `C`
  (encrypt-then-MAC). The tag does not cover the clear-text SUCI fields
  (MCC, MNC, routing indicator, key identifier), and `Q_E` is bound only
  indirectly through the KDF (`SharedInfo1 = Q_E`): modifying `Q_E` changes `K`
  and thus causes MAC failure (observed in `test_modified_ephemeral_key_rejected`).
- The scheme provides no authentication of the UE; it is an encryption-only
  construction. Authentication follows in 5G-AKA or EAP-AKA'.

## 4. Ephemeral key randomness

Freshness of `d_E` is essential: reuse of `d_E` with the same SUPI produces an
identical SUCI and enables linking; a predictable `d_E` lets an observer
compute `Z = [d_E]Q_HN` and recover the MSIN.

- **This implementation** obtains ephemeral keys from the OpenSSL CSPRNG. In each of
  the five final benchmark runs, all 10,000 concealments per profile used
  distinct ephemeral keys (recorded in `metadata.json`; distinctness is a necessary, not a
  sufficient, indicator of good randomness).
- **UERANSIM, Profile A (observation from source, commit `4f45e18`).**
  `NasMm::generateSUCIProfileA` derives the X25519 private key from
  `Random::Mixed("Seed for x25519 generation")`. `Random` is a 64-bit linear
  congruential generator (`m_seed = 8253729·m_seed + 2396403`, masked to 63 bits)
  seeded with `high_resolution_clock::now()` plus a process-local counter, XORed
  with the hash of a constant string. The resulting 32-octet scalar is therefore
  a deterministic function of at most 63 bits of state, most of which follows
  from the approximate time of generation. An observer who knows the
  generation time to within a window of W nanoseconds needs on the order of W
  X25519 operations to recover `d_E`, and with it the MSIN, from the
  transmitted `Q_E`. This is a property of the simulator, which is a test tool,
  not of the specification; Profile B in the same revision reads the ephemeral
  key from `/dev/urandom`. The observation should be cited as a simulator
  limitation and was not exploited experimentally.
- **Open5GS SIDF (commit `00c0b10`)** verifies the tag with `memcmp` (not
  constant-time) and, on failure, logs both the received and the expected tag.
  The timing difference of an 8-octet `memcmp` is small, but logging the expected
  tag is undesirable in production. Open5GS verifies the tag before decryption.

## 5. Subscriber unlinkability and its limits

Fresh ephemeral keys make two SUCIs of the same subscriber computationally
unlinkable to a passive observer. Limits that remain:

- MCC/MNC, routing indicator and key identifier are visible and narrow the
  anonymity set; the SUCI length reveals the SUPI type and MSIN length.
- Linkability via other identifiers (5G-GUTI reuse, insufficient GUTI
  reallocation) is outside the SUCI mechanism.
- A UE or home network configured with the null scheme (excluded here) sends the
  SUPI in clear.
- Replay of a captured SUCI by an active attacker can be used to test whether a
  victim is present, by observing the network's subsequent behaviour (published
  as "SUCI-catcher" attacks, Chlosta et al., WiSec 2021). ECIES does not prevent
  replay because the scheme has no freshness input from the network.

## 6. Home-network private-key compromise

The construction is ephemeral–static Diffie–Hellman. The home-network key is
long-term, so its compromise allows de-concealment of every past and future
SUCI produced under that key (no forward secrecy with respect to `d_HN`).
Mitigations are operational: protection of `d_HN` (for example in an HSM),
periodic key rotation using the key identifier, and limited retention of
captured SUCIs by the operator. The 0600 file permissions used here are a
laboratory measure only.

## 7. Quantum threats

**Shor's algorithm** solves the elliptic-curve discrete logarithm problem in
polynomial time on a fault-tolerant quantum computer. Roetteler et al. (2017)
estimate roughly 2,330 logical qubits for a 256-bit prime curve. A
cryptographically relevant quantum computer would therefore break both profiles
completely, either by recovering `d_E` from a recorded `Q_E` (one SUCI) or,
more damagingly, by recovering `d_HN` from the published home-network public
key (all SUCIs under that key). Curve choice (Curve25519 versus P-256) makes no
material difference.

**Harvest-now, decrypt-later.** SUCIs are transmitted over the air and can be
recorded today. The SUPI is a long-lived identifier (often the subscriber's
identity for many years), so the confidentiality requirement extends far into
the future. The threat is therefore present before quantum computers exist.

**Grover's algorithm** gives at most a quadratic speed-up for key search
against AES-128 (≈2^64 sequential quantum operations in the idealised model;
much more in realistic cost models with limited parallelism). NIST places
AES-128 in post-quantum security category 1. The symmetric part is consequently
a lesser concern than the asymmetric part, but a move to AES-256 is a
conservative option in a redesigned profile. The 64-bit MAC tag is an online
quantity and is not meaningfully affected by Grover.

## 8. Limitations of the existing mechanisms and motivation

1. Both standardised profiles rest entirely on ECDLP and offer no post-quantum
   confidentiality.
2. No forward secrecy with respect to the home-network key.
3. No replay protection.
4. The 33.501 framework fixes a 4-bit protection scheme identifier, giving
   limited room (identifiers 3–11 reserved, 12–15 operator-specific) for new
   schemes.

A KEM-based construction (for example ML-KEM, FIPS 203) replaces the ECDH
step with encapsulation against the home-network public key. Its costs are
larger public keys (ML-KEM-512: 800 octets, ML-KEM-768: 1,184, ML-KEM-1024:
1,568) and larger per-SUCI ciphertexts (768 / 1,088 / 1,568 octets) instead of
32–33 octets, which affects USIM storage and NAS message size. A hybrid
construction combines an ECDH secret and an ML-KEM secret in the KDF so that
confidentiality holds if either component remains secure. Quantifying these
trade-offs against the baseline measured here is the purpose of the next phase.

## 9. Experimental evidence available in this project

| Claim | Evidence | Kind |
|---|---|---|
| Implementation matches the standard | official vectors, UERANSIM cross-check | experimental |
| Tampering with C or T is detected | every single-bit flip rejected | experimental |
| Invalid ephemeral keys rejected | small-order X25519 points, off-curve P-256 encodings | experimental |
| Fresh ephemeral keys | 10,000 distinct keys per profile in each final run; 1,000 per profile in the UERANSIM check | experimental (necessary condition only) |
| Security strengths, quantum threat | literature and standards | theoretical |
