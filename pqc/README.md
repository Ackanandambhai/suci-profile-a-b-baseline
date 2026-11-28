# Extension Point: Post-Quantum SUCI Schemes (not implemented)

The classical baseline is complete; ML-KEM schemes are intentionally not
implemented in this phase. This note specifies how they plug into the framework.

## Interface

Subclass `suci5g.schemes.base.ProtectionScheme` and decorate with
`@register_scheme`. Required members:

| Member | KEM-based meaning |
|---|---|
| `scheme_id` | experimental identifier in the HPLMN-proprietary range 0xC–0xF (TS 24.501), e.g. 0xC ML-KEM-512, 0xD ML-KEM-768, 0xE ML-KEM-1024 |
| `sizes.ephemeral_public_key` | KEM ciphertext length (768 / 1,088 / 1,568 octets) |
| `sizes.hn_public_key` | encapsulation key length (800 / 1,184 / 1,568 octets) |
| `generate_hn_keypair()` | `ML-KEM.KeyGen` |
| `conceal()` | `(ss, ct) = Encaps(ek)`; `K = KDF(ss, ct)`; AES-CTR + HMAC as in Annex C; output `ct || C || T` |
| `deconceal()` | `ss = Decaps(dk, ct)`; same KDF and verification |
| `conceal_phases` | e.g. `("encapsulate", "kdf", "aes_encrypt", "mac_generate")` |
| `deconceal_phases` | e.g. `("parse", "decapsulate", "kdf", "mac_verify", "aes_decrypt")` |

The SUCI encoder, SIDF key store, benchmark harness (`PROFILES` mapping in
`benchmarks/latency_benchmark.py`), statistics and figures require no change
other than adding the profile label; phase names are read from the scheme.

## Points to decide before implementation

- KDF input binding (`SharedInfo1 = ct`, or a hash of it) and whether to keep
  the X9.63 KDF for comparability.
- Library: OpenSSL ≥ 3.5 provides ML-KEM; the `cryptography` package exposes it
  in recent versions — verify the installed version before relying on it.
- NAS length: the 5GS mobile identity is LV-E (up to 65,535 octets), so ML-KEM
  ciphertexts fit, but the impact on RRC segmentation should be measured.
- Validation against the FIPS 203 known-answer tests.
