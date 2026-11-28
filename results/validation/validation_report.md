# Correctness and security validation report

Generated: 2026-11-27 17:25 UTC

## Official test vectors

Source: ETSI TS 133 501 V19.7.0 (2026-08) = 3GPP TS 33.501 version 19.7.0 Release 19, clauses C.4.3.1, C.4.3.2, C.4.4.1, C.4.4.2.

Each vector is checked for: home-network public key derived from the private key, ephemeral public key, shared secret computed on both the UE and the SIDF side, X9.63 KDF output (library and reference implementations), encryption key, ICB and MAC key partitioning, AES-128-CTR ciphertext and its inverse, truncated HMAC-SHA-256 tag, complete scheme output, de-concealment, and the recovered MSIN.

## Test summary by module

| Module | Passed | Failed | Skipped |
|---|---|---|---|
| test_keys | 3 | 0 | 0 |
| test_nas_parsing | 5 | 0 | 0 |
| test_official_vectors | 27 | 0 | 0 |
| test_security_negative | 64 | 0 | 0 |
| **Total** | **99** | **0** | **0** |

## Cross-implementation check (UERANSIM)

UERANSIM commit `4f45e18f80b0684f7d6e29f1fea0f579e9243d68`. With the official ephemeral private keys, UERANSIM reproduced the Annex C.4.3.1 scheme output: True; Annex C.4.4.1: True.
Fresh UERANSIM concealments de-concealed by this implementation: Profile A 1000/1000, Profile B 1000/1000. Distinct ephemeral keys: A 1000, B 1000.

## Verdict

PASS
