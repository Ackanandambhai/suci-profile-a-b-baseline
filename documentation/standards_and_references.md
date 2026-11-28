# Standards and References

## 1. Specifications used

| Document | Version used | Role | Location |
|---|---|---|---|
| 3GPP TS 33.501 / ETSI TS 133 501 | V19.7.0 (2026-08), Release 19 | Annex C.3 ECIES profiles; Annex C.4 test data; clause 6.12 subscription identifier privacy | https://www.3gpp.org/ftp/Specs/archive/33_series/33.501/33501-j70.zip ; https://www.etsi.org/deliver/etsi_ts/133500_133599/133501/19.07.00_60/ |
| 3GPP TS 23.003 | V20.1.0 (archive 23003-k10, latest on 2026-11-27) | SUPI, IMSI and SUCI structure (clauses 2.2, 2.2A, 2.2B) | https://www.3gpp.org/ftp/Specs/archive/23_series/23.003/ |
| 3GPP TS 24.501 | V20.1.0 (archive 24501-k10, latest on 2026-11-27) | 5GS mobile identity IE (9.11.3.4), Registration Request (8.2.6), protection scheme identifier coding | https://www.3gpp.org/ftp/Specs/archive/24_series/24.501/ |
| IETF RFC 7748 | January 2016 | X25519, Curve25519 | https://www.rfc-editor.org/rfc/rfc7748 |
| SECG SEC 1 v2.0 | May 2009 | ECDH, ECC CDH, point compression, ANSI X9.63 KDF (3.6.1) | https://www.secg.org/sec1-v2.pdf |
| SECG SEC 2 v2.0 | January 2010 | secp256r1 domain parameters | https://www.secg.org/sec2-v2.pdf |
| NIST SP 800-38A | 2001 | CTR mode and counter incrementing function | https://doi.org/10.6028/NIST.SP.800-38A |
| NIST FIPS 197 (upd. 1) | 2023 | AES | https://doi.org/10.6028/NIST.FIPS.197-upd1 |
| NIST FIPS 180-4 | 2015 | SHA-256 | https://doi.org/10.6028/NIST.FIPS.180-4 |
| NIST FIPS 198-1 | 2008 | HMAC | https://doi.org/10.6028/NIST.FIPS.198-1 |
| NIST SP 800-186 | 2023 | Recommended elliptic curves (P-256, Curve25519) | https://doi.org/10.6028/NIST.SP.800-186 |
| NIST SP 800-57 Part 1 Rev. 5 | 2020 | Comparable security strengths | https://doi.org/10.6028/NIST.SP.800-57pt1r5 |
| NIST FIPS 203 | August 2024 | ML-KEM (future extension only) | https://doi.org/10.6028/NIST.FIPS.203 |

`scripts/fetch_references.sh` downloaded these documents into `references/`
on 2026-11-27 and recorded URL, retrieval date, size and SHA-256 of each file
in `references/manifest.json` (12 documents). Selected hashes (first 16 hex digits):

| File | SHA-256 (prefix) |
|---|---|
| 3GPP_TS_33.501_v19.7.0.zip (33501-j70) | a32dabb71841ce66 |
| ETSI_TS_133501_V19.7.0.pdf | a9331407330f3aaa |
| 3GPP_TS_23.003_23003-k10.zip | 384e8627ab5bd477 |
| 3GPP_TS_24.501_24501-k10.zip | aee7211c0ceb874e |
| RFC7748.txt | 279ca0ecc5e92e29 |
| NIST_FIPS_203.pdf | fe1f12f32a7e44ec |

TS 33.501 V19.7.0 is the version against which the implementation and test
vectors were verified; the latest ETSI deliverable on 2026-11-27 was also
V19.7.0 (`19.07.00_60`).

## 2. Provenance of the test vectors

`test_vectors/ts33501_annex_c4_ecies.json` contains the four ECIES test-data
sets of TS 33.501 Annex C.4 (C.4.3.1, C.4.3.2, C.4.4.1, C.4.4.2). Every value
printed in the downloaded specification (`references/ts33501/33501-j70.docx`)
was matched automatically against the file, and all values also agree with
`tests/crypt/ecies-test.c` of Open5GS (commit
`00c0b10a4d92a42666e024e412f59a5dc1532969`). For the network-specific-identifier
sets C.4.3.2 and C.4.4.2 the specification prints the scheme output as
`ecckey<E>.cip<C>.mac<T>` and does not print the ICB; the ICB values come from
the Open5GS test file and are reproduced by this implementation's KDF.

## 3. Verified parameters

Each expected parameter was checked against TS 33.501 Annex C.3.4 and the test data:

| Parameter | Profile A | Profile B | Basis |
|---|---|---|---|
| Protection scheme identifier | 1 (0001) | 2 (0010) | TS 33.501 Annex C.1; TS 24.501 9.11.3.4 |
| Curve | Curve25519 | secp256r1 | C.3.4.1 / C.3.4.2 |
| Key agreement | X25519 (RFC 7748) | ECC CDH (SEC 1 3.3.2) | C.3.4 |
| Private key size | 32 octets | 32 octets | RFC 7748; SEC 1 |
| Ephemeral public key | 32 octets, no compression | 33 octets, compressed | C.3.4; vectors |
| Shared secret | 32 octets | 32 octets (x-coordinate) | vectors |
| KDF | ANSI X9.63, SHA-256, counter from 1, 32-bit | same | C.3.4; SEC 1 3.6.1 |
| SharedInfo1 | ephemeral public key | ephemeral public key | C.3.4; vectors |
| Derived key material | 64 octets | 64 octets | enckeylen + icblen + mackeylen |
| Encryption | AES-128-CTR, `m = 32` | same | C.3.4; SP 800-38A |
| Encryption key / ICB | 16 / 16 octets | 16 / 16 octets | C.3.4 |
| MAC | HMAC-SHA-256 | HMAC-SHA-256 | C.3.4 |
| MAC key | 32 octets | 32 octets | C.3.4 |
| Transmitted tag | 8 octets | 8 octets | C.3.4 |
| Scheme output | `Q_E || C || T` | `Q_E || C || T` | C.3.2; vectors |

All expected values supplied in the project brief were confirmed; none required
correction.

## 4. Software

| Software | Version | Licence | Use |
|---|---|---|---|
| Python | 3.14.7 (laptop measurements); 3.13.18 (development checks) | PSF | runtime |
| cryptography | 50.0.1, bundling OpenSSL 4.0.2 | Apache-2.0 / BSD | all primitives |
| numpy, pandas, scipy, matplotlib, psutil, pytest, PyYAML, tqdm, Jinja2 | see `environment/requirements.lock` | BSD / MIT / PSF | analysis, testing |
| UERANSIM | commit `4f45e18f80b0684f7d6e29f1fea0f579e9243d68` (v3.3.0-60) | GPL-3.0 | UE/gNB simulator; interoperability harness |
| Open5GS | commit `00c0b10a4d92a42666e024e412f59a5dc1532969` | AGPL-3.0 | 5G core (AMF, AUSF, UDM/SIDF) |

## 5. Literature referenced in the analysis

- D. J. Bernstein, "Curve25519: New Diffie-Hellman Speed Records," PKC 2006, LNCS 3958, pp. 207–228.
- P. W. Shor, "Polynomial-Time Algorithms for Prime Factorization and Discrete Logarithms on a Quantum Computer," SIAM J. Computing 26(5), 1997.
- L. K. Grover, "A Fast Quantum Mechanical Algorithm for Database Search," STOC 1996.
- M. Roetteler, M. Naehrig, K. M. Svore, K. Lauter, "Quantum Resource Estimates for Computing Elliptic Curve Discrete Logarithms," ASIACRYPT 2017.
- M. Chlosta, D. Rupprecht, C. Pöpper, T. Holz, "5G SUCI-Catchers: Still Catching Them All?", ACM WiSec 2021.
- NIST IR 8547 (initial public draft), "Transition to Post-Quantum Cryptography Standards," November 2024.
