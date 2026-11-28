"""ANSI X9.63 key derivation function with SHA-256.

TS 33.501 Annex C.3.2/C.3.4 use the ANSI-X9.63-KDF of SEC 1 v2.0 clause 3.6.1:

    K_i = SHA-256( Z || Counter_i || SharedInfo1 ),  Counter_i = I2OSP(i, 4), i = 1, 2, ...
    K   = leftmost keydatalen octets of K_1 || K_2 || ...

For both ECIES profiles SharedInfo1 is the ephemeral public key octet string
and keydatalen = enckeylen + icblen + mackeylen = 16 + 16 + 32 = 64 octets.

Two implementations are provided: the production path delegates to the
``cryptography`` library (OpenSSL backend); a transparent reference path is
kept for documentation and cross-checking in the test suite.
"""
from __future__ import annotations

import hashlib

from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.kdf.x963kdf import X963KDF


def x963_kdf(shared_secret: bytes, shared_info: bytes, length: int) -> bytes:
    """ANSI X9.63 KDF (SHA-256) via the cryptography library."""
    return X963KDF(algorithm=hashes.SHA256(), length=length, sharedinfo=shared_info).derive(
        shared_secret
    )


def x963_kdf_reference(shared_secret: bytes, shared_info: bytes, length: int) -> bytes:
    """Transparent reference implementation used only for cross-validation."""
    out = b""
    counter = 1
    while len(out) < length:
        out += hashlib.sha256(shared_secret + counter.to_bytes(4, "big") + shared_info).digest()
        counter += 1
    return out[:length]
