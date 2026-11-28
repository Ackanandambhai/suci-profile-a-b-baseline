# Implementation Methodology

## 1. Design principles

1. **Standard primitives only.** No production cryptographic algorithm is
   implemented by hand. X25519, P-256 ECDH, point decoding and validation, the
   X9.63 KDF, AES and HMAC are delegated to the `cryptography` package (OpenSSL
   backend). The only protocol logic written in the project is the composition
   prescribed by TS 33.501 Annex C.3, the identity encodings of TS 23.003 and
   TS 24.501, and the SIDF key selection.
2. **Separation of concerns.** Cryptographic modules (`src/suci5g/`) contain no
   timing, logging, file I/O or network code. Benchmarking (`benchmarks/`),
   network integration (`scripts/network/`, `benchmarks/analyze_captures.py`)
   and interoperability (`interop/`) depend on the library, never the reverse.
3. **Scheme-agnostic framework.** All consumers use the `ProtectionScheme`
   interface and the scheme registry, so a KEM-based scheme can be added by
   registering one class (see `pqc/README.md`).
4. **Fail closed.** Every de-concealment failure raises a single
   `DeconcealmentError` with a uniform public message; an internal `reason` code
   is kept for testing and local diagnostics.

## 2. Module structure

| Module | Responsibility | Standard |
|---|---|---|
| `encoding.py` | SUPI parsing (`imsi-` type, configurable MNC length), MSIN extraction, BCD encode/decode with strict validation | TS 23.003 2.2; TS 24.501 9.11.3.4 |
| `kdf.py` | ANSI X9.63 KDF (library) and a transparent reference version used for cross-checking | SEC 1 3.6.1 |
| `schemes/base.py` | `ProtectionScheme` interface, size descriptors, registry, rejection of identifier 0 | TS 33.501 Annex C.1 |
| `schemes/ecies.py` | Common ECIES processing; `EciesProfileA`, `EciesProfileB`; AES-CTR with `m = 32`; truncated HMAC | TS 33.501 C.3.2–C.3.4 |
| `suci.py` | SUCI value object, string form, NAS 5GS mobile identity encoding/decoding | TS 23.003 2.2B; TS 24.501 9.11.3.4 |
| `ue.py` | UE/USIM concealment with provisioned home-network public key | TS 33.501 6.12.2 |
| `sidf.py` | Key store indexed by home-network public key identifier; de-concealment and SUPI reconstruction | TS 33.501 6.12.2 |
| `keys.py` | Key-pair generation and OpenSSL-compatible PEM storage with mode 0600 | — |
| `nas.py` | Minimal 5GMM parsing for capture analysis | TS 24.501 8.2.6, 9.7 |

## 3. UE-side processing (concealment)

1. Parse the SUPI into MCC, MNC and MSIN; BCD-encode the MSIN to obtain the
   scheme input `P`.
2. Generate a fresh ephemeral key pair with the OpenSSL CSPRNG on every call
   (`generate_ephemeral`); the only path that accepts a fixed ephemeral key is
   `conceal_with_ephemeral`, used exclusively to reproduce official test data.
3. Compute `Z` with the provisioned home-network public key.
4. Derive `K = X963KDF(Z, Q_E, 64)` and split it into `EK`, `ICB`, `MK`.
5. Encrypt `P` with AES-128-CTR and compute the 8-octet tag over `C`.
6. Output `Q_E || C || T` and build the SUCI with MCC, MNC, routing indicator,
   protection scheme identifier and home-network public key identifier.

## 4. Home-network processing (de-concealment)

1. Reject unsupported protection scheme identifiers (including 0).
2. Select the private key by home-network public key identifier; reject an
   unknown identifier or a scheme/key mismatch.
3. Reject truncated outputs (shorter than ephemeral key + 1 + 8 octets).
4. Decode and validate `Q_E`: exactly 32 octets for Profile A (small-order
   points rejected by the shared-secret computation); a 33-octet compressed
   point with prefix 02/03 that decompresses to a point on secp256r1 for Profile B.
5. Recompute `Z` and `K`, recompute the tag and compare in constant time.
6. Only after successful verification, decrypt and BCD-decode the MSIN; a
   non-decimal nibble or misplaced filler is rejected.
7. Reconstruct the SUPI as `imsi-<MCC><MNC><MSIN>`.

## 5. Key management

Home-network keys are generated locally with `scripts/run_all.sh
network-provision` (or `suci5g.keys.generate_and_store`) and stored as
`keys/profile_a/curve25519-<id>.key` (PKCS#8) and
`keys/profile_b/secp256r1-<id>.key` (SEC 1 "EC PRIVATE KEY") with mode 0600.
These are exactly the layouts parsed by Open5GS `lib/crypt` (48-octet PKCS#8
X25519 structure; 121-octet SEC 1 structure beginning `30 77 02 01 01 04 20`),
which is verified by `tests/test_keys.py`. Key generation is idempotent: an
existing key is reused, never silently overwritten. Benchmarks generate
transient in-memory keys and write none to disk.

## 6. Validation strategy

| Level | Method | Location |
|---|---|---|
| Primitive and intermediate values | All Annex C.4 intermediate values compared individually (public keys, Z, K partition, C, T, output, MSIN) | `tests/test_official_vectors.py` |
| KDF | library vs. reference implementation | same |
| Negative behaviour | wrong key, every single-bit flip in C and T, invalid and small-order ephemeral keys, truncation, unsupported scheme, wrong key identifier, scheme/key mismatch, invalid MSIN, malformed SUPI/SUCI/NAS | `tests/test_security_negative.py` |
| Freshness | 200 concealments of one SUPI yield 200 distinct ephemeral keys and outputs | same |
| Encoding | odd/even MSIN length, 2- and 3-digit MNC, routing-indicator filler, NAS round trip | same, `tests/test_nas_parsing.py` |
| Key files | Open5GS-compatible DER layout, file permissions, idempotence | `tests/test_keys.py` |
| Independent implementation | UERANSIM SUCI code reproduces the official outputs; 1,000 fresh UERANSIM SUCIs per profile de-concealed correctly | `interop/`, `results/validation/ueransim_interop.json` |

A round-trip test alone is not treated as evidence of 3GPP compliance; the
compliance claim rests on the official-vector tests and the independent
UERANSIM cross-check.

## 7. Decisions taken during implementation

| Decision | Rationale |
|---|---|
| AES-CTR wraps only the low 32 counter bits | TS 33.501 Annex C.3.4 references SP 800-38A with `m = 32`; the library increments 128 bits. The two agree except at a 32-bit wrap, which is handled by segmentation. |
| HN public key for Profile B accepted in both encodings; ephemeral key only compressed | The UE configuration of UERANSIM accepts both; the scheme output format mandates compression. |
| Uniform error message, internal reason codes | Avoids a distinguishing oracle if errors are propagated to a peer, while keeping tests specific. |
| MNC length passed explicitly | The IMSI digits do not determine whether the MNC has two or three digits. |
| Protection scheme identifier 0 rejected at registration and encoding | The null scheme is excluded from the study. |
| Synthetic subscriber `imsi-999700000000001`, routing indicator `0000`, key identifiers 1 (A) and 2 (B) | Configurable in `configs/experiment.yaml`; matches the default Open5GS/UERANSIM test PLMN. |
