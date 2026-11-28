# Extension Point: Hybrid ECC + ML-KEM SUCI Schemes (not implemented)

A hybrid scheme combines an ECDH shared secret (X25519 or P-256, as in
Profiles A/B) with an ML-KEM shared secret so that MSIN confidentiality holds
if either component remains unbroken.

Suggested structure for the next phase, using the same `ProtectionScheme` interface:

    UE:   (d_E, Q_E) <- ECC KeyGen;   Z_ecc = ECDH(d_E, Q_HN)
          (ss, ct)   <- ML-KEM.Encaps(ek_HN)
          K = KDF( Z_ecc || ss,  SharedInfo1 = Q_E || ct )   (64 octets, split as in Annex C)
          output = Q_E || ct || AES-128-CTR(EK, ICB, P) || HMAC(MK, C)[0:8]
    SIDF: Z_ecc = ECDH(d_HN, Q_E);  ss = ML-KEM.Decaps(dk_HN, ct);  same KDF, verify, decrypt

The home network then holds one ECC and one ML-KEM key pair per key
identifier. The combiner (concatenation inside the KDF, binding both
ciphertexts) should be justified against current hybrid-KEM guidance before
implementation. Benchmarks would report the ECDH, encapsulation and
decapsulation phases separately so that the cost of each component can be
compared directly with the classical baseline in `results/`.
