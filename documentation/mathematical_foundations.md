# Mathematical Foundations of ECIES Profiles A and B

This document separates four levels of description: (i) the mathematical
definition, (ii) the requirement stated in 3GPP TS 33.501 Annex C, (iii) how the
implementation realises it, and (iv) values observed in the official test data.
All hexadecimal values in Section 9 are taken from TS 33.501 V19.7.0 Annex C.4
and are reproduced exactly by the implementation (`tests/test_official_vectors.py`).

## 1. Notation

| Symbol | Meaning |
|---|---|
| `d_HN`, `Q_HN` | home-network private scalar and public key |
| `d_E`, `Q_E` | UE ephemeral private scalar and public key |
| `Z` | ECDH shared secret (32 octets) |
| `K` | 64-octet keying material from the KDF |
| `EK`, `ICB`, `MK` | encryption key (16), initial counter block (16), MAC key (32) |
| `P`, `C`, `T` | scheme input (BCD MSIN), ciphertext, truncated MAC tag (8) |
| `||` | octet-string concatenation; `I2OSP(x, n)` big-endian n-octet encoding |

## 2. Curve25519 and X25519 (Profile A)

**Curve.** Curve25519 is the Montgomery curve over the prime field
`F_p`, `p = 2^255 - 19`:

    E_A : y^2 = x^3 + 486662 x^2 + x   (mod p)

with base point `u = 9`, prime subgroup order
`n = 2^252 + 27742317777372353535851937790883648493` and cofactor `h = 8`
(RFC 7748 clause 4.1).

**Scalar decoding (clamping).** A 32-octet private key `k` is decoded as a
little-endian integer after `k[0] &= 248`, `k[31] &= 127`, `k[31] |= 64`. This
clears the three low bits (multiple of the cofactor) and fixes the highest bit,
which removes small-subgroup components and gives a constant-length ladder.

**Function.** `X25519(k, u)` returns the u-coordinate of `[k]P` where `P` has
u-coordinate `u`, computed with the Montgomery ladder (RFC 7748 clause 5). Then

    Q_HN = X25519(d_HN, 9),   Q_E = X25519(d_E, 9)
    Z = X25519(d_E, Q_HN) = X25519(d_HN, Q_E)    (UE side = SIDF side)

because both equal the u-coordinate of `[clamp(d_E) clamp(d_HN)] B`.

**Specification requirement.** Annex C.3.4.1: curve25519, key generation and
shared-secret functions of RFC 7748, no point compression (the 32-octet
u-coordinate is transmitted).

**Implementation.** `cryptography` `X25519PrivateKey.exchange` (OpenSSL).
Small-order peer inputs produce an all-zero result, which OpenSSL rejects; the
implementation maps that error to a de-concealment failure (tested with `u = 0`
and `u = 1`).

## 3. secp256r1 and ECDH (Profile B)

**Curve.** Short Weierstrass curve over `F_p`,
`p = 2^256 - 2^224 + 2^192 + 2^96 - 1`:

    E_B : y^2 = x^3 - 3x + b   (mod p)
    b = 0x5AC635D8AA3A93E7B3EBBD55769886BC651D06B0CC53B0F63BCE3C3E27D2604B
    n = 0xFFFFFFFF00000000FFFFFFFFFFFFFFFFBCE6FAADA7179E84F3B9CAC2FC632551,  h = 1

(SEC 2 v2.0 clause 2.4.2; NIST SP 800-186 clause 3.2.1.3). The base point `G`
is as specified there.

**Keys.** `d ∈ [1, n-1]`, `Q = [d]G`. The implementation rejects private
scalars outside this interval.

**Shared secret.** Elliptic Curve Cofactor Diffie-Hellman (SEC 1 clause 3.3.2):
`Z = x([h · d_E] Q_HN)`; with `h = 1` this equals plain ECDH. `Z` is the
32-octet big-endian x-coordinate.

**Point compression (SEC 1 clause 2.3.3).** A point `(x, y)` is encoded as
`02 || x` if `y` is even and `03 || x` if `y` is odd. Decompression computes
`y = sqrt(x^3 - 3x + b) mod p` and selects the root with the indicated parity.
Since `p ≡ 3 (mod 4)`, `sqrt(a) = a^((p+1)/4) mod p` when `a` is a quadratic
residue; if it is not, the encoding does not represent a curve point and must
be rejected. This modular exponentiation is the dominant cost of the
`parse_validate` phase measured for Profile B.

**Specification requirement.** Annex C.3.4.2: secp256r1, point compression
used for the ephemeral public key, ECC CDH primitive.

**Implementation.** `EllipticCurvePublicKey.from_encoded_point` (decoding and
on-curve validation) and `exchange(ECDH())`. Only the 33-octet compressed form
is accepted inside a scheme output; the home-network public key may be
provisioned in compressed or uncompressed form.

## 4. ANSI X9.63 key derivation

SEC 1 v2.0 clause 3.6.1 with SHA-256 (Annex C.3.4: `SharedInfo1 = Q_E`, the
ephemeral public key octet string as transmitted):

    K_i = SHA-256( Z || I2OSP(i, 4) || SharedInfo1 ),   i = 1, 2
    K   = K_1 || K_2                                        (64 octets)

The counter starts at 1 and is a 32-bit big-endian integer. For Profile A
`|SharedInfo1| = 32`, for Profile B `|SharedInfo1| = 33` (including the
compression prefix). The implementation uses the `cryptography` X963KDF and
cross-checks it against a transparent reference implementation in every test run.

## 5. Key-material partitioning

    EK  = K[0..15]       (leftmost 16 octets, AES-128 key)
    ICB = K[16..31]      (next 16 octets, initial counter block)
    MK  = K[32..63]      (rightmost 32 octets, HMAC-SHA-256 key)

## 6. AES-128 in counter mode

With `CB_1 = ICB` and the standard incrementing function of NIST SP 800-38A
Appendix B.1 with `m = 32` (only the rightmost 32 bits are incremented modulo
`2^32`):

    CB_{j+1} = CB_j[0..11] || I2OSP( (int(CB_j[12..15]) + 1) mod 2^32, 4 )
    C_j = P_j XOR AES-128_EK(CB_j)

the last block being truncated to the length of `P`. Decryption is identical.
For a 10-digit MSIN, `|P| = 5`, so a single keystream block is used. The
implementation uses the library CTR mode and splits the message at a 32-bit
counter wrap so that the `m = 32` rule holds for any input length (unit-tested
with `ICB` ending in `FFFFFFFF`).

## 7. HMAC-SHA-256 and truncation

FIPS 198-1 with `B = 64`:

    HMAC(MK, C) = SHA-256( (MK' XOR opad) || SHA-256( (MK' XOR ipad) || C ) )
    T = HMAC(MK, C)[0..7]          (maclen = 8 octets, Annex C.3.4)

The tag is computed over the ciphertext only (encrypt-then-MAC). The SIDF
compares tags with a constant-time comparison (`hmac.compare_digest`) and
decrypts only after successful verification.

## 8. Scheme output and SUCI

    scheme output = Q_E || C || T
    |output|_A = 32 + |P| + 8,   |output|_B = 33 + |P| + 8

BCD encoding of the MSIN (TS 24.501 clause 9.11.3.4): digit `2i` in the low
nibble and digit `2i+1` in the high nibble of octet `i`; for an odd number of
digits the final high nibble is `F`. Example: MSIN `0000000001` → `00 00 00 00 10`;
MSIN `001002086` → `00 01 20 80 F6`.

SUCI string form (TS 23.003 clause 2.2B):
`suci-0-<MCC>-<MNC>-<routing indicator>-<scheme id>-<HN key id>-<scheme output hex>`.

NAS 5GS mobile identity, type SUCI (TS 24.501 clause 9.11.3.4): 8 header
octets (identity type, PLMN identity, routing indicator, protection scheme
identifier, home-network public key identifier) followed by the scheme output,
preceded by a 2-octet length in the Registration Request (LV-E format).
For the synthetic subscriber this gives 53 (A) and 54 (B) octets of contents
and 55/56 octets for the information element.

**De-concealment** reverses the steps: select `d_HN` by the key identifier and
check its scheme, parse `Q_E || C || T` using the scheme-specific length of
`Q_E`, validate `Q_E`, recompute `Z`, `K`, verify `T` in constant time, decrypt
`C`, BCD-decode the MSIN and prepend MCC and MNC to reconstruct the SUPI.

## 9. Worked example: official test data (TS 33.501 V19.7.0 Annex C.4)

### Profile A, IMSI-based SUPI (C.4.3.1)

| Quantity | Value |
|---|---|
| `d_HN` (test only) | `c53c22208b61860b06c62e5406a7b330c2b577aa5558981510d128247d38bd1d` |
| `Q_HN` | `5a8d38864820197c3394b92613b20b91633cbd897119273bf8e4a6f4eec0a650` |
| `d_E` (test only) | `c80949f13ebe61af4ebdbd293ea4f942696b9e815d7e8f0096bbf6ed7de62256` |
| `Q_E` | `b2e92f836055a255837debf850b528997ce0201cb82adfe4be1f587d07d8457d` |
| `Z` | `028ddf890ec83cdf163947ce45f6ec1a0e3070ea5fe57e2b1f05139f3e82422a` |
| `EK` | `2ba342cabd2b3b1e5e4e890da11b65f6` |
| `ICB` | `e2622cb0cdd08204e721c8ea9b95a7c6` |
| `MK` | `d9846966fb7cf5fcf11266c5957dea60b83fff2b7c940690a4bfe57b1eb52bd2` |
| `P` (MSIN 001002086) | `00012080f6` |
| `C` | `cb02352410` |
| `T` | `cddd9e730ef3fa87` |
| output | `b2e92f…07d8457d cb02352410 cddd9e730ef3fa87` (45 octets) |

### Profile B, IMSI-based SUPI (C.4.4.1)

| Quantity | Value |
|---|---|
| `d_HN` (test only) | `f1ab1074477ebcc7f554ea1c5fc368b1616730155e0041ac447d6301975fecda` |
| `Q_HN` (compressed) | `0272da71976234ce833a6907425867b82e074d44ef907dfb4b3e21c1c2256ebcd1` |
| `d_E` (test only) | `99798858a1dc6a2c68637149a4b1dbfd1fdff5addd62a2142f06699ed7602529` |
| `Q_E` (compressed) | `039aab8376597021e855679a9778ea0b67396e68c66df32c0f41e9acca2da9b9d1` |
| `Z` | `6c7e6518980025b982fbb2ff746e3c2e85a196d252099a7ad23ea7b4c0959cae` |
| `EK` | `8a65c3aed80295c12bd55087e965702a` |
| `ICB` | `ef285b4061c3baee858ab6ec68487dae` |
| `MK` | `a5ebac0bc48d9cf7ae5ce39cd840ac6c761aec04078fab954d634f923e901c64` |
| `P` | `00012080f6` |
| `C` | `46a33fc271` |
| `T` | `6ac7dae96aa30a4d` |
| output | `039aab…2da9b9d1 46a33fc271 6ac7dae96aa30a4d` (46 octets) |

The network-specific-identifier vectors (C.4.3.2, C.4.4.2; 17-octet plaintext,
two AES blocks) are also verified. Private keys appear here only because they
are published test data; operational logs never contain private keys, shared
secrets or derived keys.
