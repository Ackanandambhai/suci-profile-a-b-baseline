"""ECIES Profile A (X25519) and Profile B (secp256r1) per 3GPP TS 33.501 Annex C.3.

Common processing (Annex C.3.2 UE side, C.3.3 home-network side, C.3.4 profiles):

  UE:   (e, E) <- fresh ephemeral key pair
        Z      <- KeyAgreement(e, HN_pub)
        K      <- X9.63-KDF-SHA256(Z, SharedInfo1 = E, 64)
        EK = K[0:16], ICB = K[16:32], MK = K[32:64]
        C      <- AES-128-CTR(EK, ICB, scheme_input)
        T      <- HMAC-SHA-256(MK, C)[0:8]
        output =  E || C || T

  SIDF: parse E, C, T; Z <- KeyAgreement(HN_priv, E); derive K as above;
        verify T in constant time; then decrypt C.

Profile A: Curve25519 / X25519 (RFC 7748), E is the 32-octet u-coordinate.
Profile B: secp256r1, ECC CDH (cofactor 1), E is a 33-octet compressed point
           (SEC 1 clause 2.3.3), Z is the 32-octet x-coordinate.

Counter blocks follow NIST SP 800-38A with m = 32 bits (TS 33.501 Annex C.3.4),
i.e. only the rightmost 32 bits of the ICB are incremented modulo 2^32.
"""
from __future__ import annotations

import hashlib
import hmac
import time
from typing import Any, Callable, Tuple

from cryptography.exceptions import UnsupportedAlgorithm
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec, x25519
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes

from ..errors import DeconcealmentError, KeyMaterialError
from ..kdf import x963_kdf
from .base import ProtectionScheme, SchemeSizes, Timings, register_scheme

ENC_KEY_LEN = 16
ICB_LEN = 16
MAC_KEY_LEN = 32
KDF_LEN = ENC_KEY_LEN + ICB_LEN + MAC_KEY_LEN  # 64
MAC_TAG_LEN = 8

_P256_ORDER = 0xFFFFFFFF00000000FFFFFFFFFFFFFFFFBCE6FAADA7179E84F3B9CAC2FC632551


def aes128_ctr_m32(key: bytes, icb: bytes, data: bytes) -> bytes:
    """AES-128-CTR with the SP 800-38A standard incrementing function, m = 32.

    The library CTR mode increments the full 128-bit block. The two agree
    unless the low 32 bits of the counter wrap inside the message, in which
    case the message is processed in segments with the counter reset to
    (ICB[0:12] || 0x00000000) as required by m = 32.
    """
    if len(key) != ENC_KEY_LEN or len(icb) != ICB_LEN:
        raise ValueError("invalid AES-CTR key or ICB length")
    prefix, ctr = icb[:12], int.from_bytes(icb[12:], "big")
    out, pos = bytearray(), 0
    while pos < len(data):
        blocks_to_wrap = (1 << 32) - ctr
        seg_len = min(len(data) - pos, blocks_to_wrap * 16)
        enc = Cipher(algorithms.AES(key), modes.CTR(prefix + ctr.to_bytes(4, "big"))).encryptor()
        out += enc.update(data[pos : pos + seg_len]) + enc.finalize()
        pos += seg_len
        ctr = 0
    return bytes(out)


def mac_tag(mac_key: bytes, ciphertext: bytes) -> bytes:
    return hmac.new(mac_key, ciphertext, hashlib.sha256).digest()[:MAC_TAG_LEN]


def split_key_material(k: bytes) -> Tuple[bytes, bytes, bytes]:
    return k[:ENC_KEY_LEN], k[ENC_KEY_LEN : ENC_KEY_LEN + ICB_LEN], k[ENC_KEY_LEN + ICB_LEN :]


class _EciesProfile(ProtectionScheme):
    conceal_phases = ("ephemeral_keygen", "shared_secret", "kdf", "aes_encrypt", "mac_generate")
    deconceal_phases = ("parse_validate", "shared_secret", "kdf", "mac_verify", "aes_decrypt")

    # profile-specific primitives ----------------------------------------
    def generate_ephemeral(self) -> Tuple[Any, bytes]:
        raise NotImplementedError

    def ephemeral_from_private(self, raw: bytes) -> Tuple[Any, bytes]:
        """Deterministic ephemeral key (test-vector reproduction only)."""
        raise NotImplementedError

    def shared_secret(self, private_key: Any, peer_public_key: Any) -> bytes:
        raise NotImplementedError

    def load_ephemeral_public_key(self, data: bytes) -> Any:
        raise NotImplementedError

    def serialize_public_key(self, public_key: Any) -> bytes:
        raise NotImplementedError

    # common processing ------------------------------------------------
    def _encrypt_with(self, eph_priv: Any, eph_pub: bytes, scheme_input: bytes, hn_pub: Any) -> bytes:
        z = self.shared_secret(eph_priv, hn_pub)
        ek, icb, mk = split_key_material(x963_kdf(z, eph_pub, KDF_LEN))
        c = aes128_ctr_m32(ek, icb, scheme_input)
        return eph_pub + c + mac_tag(mk, c)

    def conceal(self, scheme_input: bytes, hn_public_key: Any) -> bytes:
        if not scheme_input:
            raise ValueError("empty scheme input")
        eph_priv, eph_pub = self.generate_ephemeral()
        return self._encrypt_with(eph_priv, eph_pub, scheme_input, hn_public_key)

    def conceal_with_ephemeral(self, scheme_input: bytes, hn_public_key: Any, eph_private_raw: bytes) -> bytes:
        """Concealment with a caller-supplied ephemeral key (test vectors only)."""
        eph_priv, eph_pub = self.ephemeral_from_private(eph_private_raw)
        return self._encrypt_with(eph_priv, eph_pub, scheme_input, hn_public_key)

    def split_output(self, scheme_output: bytes) -> Tuple[bytes, bytes, bytes]:
        e_len = self.sizes.ephemeral_public_key
        if not isinstance(scheme_output, (bytes, bytearray)) or len(scheme_output) < e_len + 1 + MAC_TAG_LEN:
            raise DeconcealmentError("truncated_scheme_output")
        return (
            bytes(scheme_output[:e_len]),
            bytes(scheme_output[e_len:-MAC_TAG_LEN]),
            bytes(scheme_output[-MAC_TAG_LEN:]),
        )

    def deconceal(self, scheme_output: bytes, hn_private_key: Any) -> bytes:
        eph_raw, c, tag = self.split_output(scheme_output)
        try:
            eph_pub = self.load_ephemeral_public_key(eph_raw)
            z = self.shared_secret(hn_private_key, eph_pub)
        except (ValueError, KeyMaterialError, UnsupportedAlgorithm):
            raise DeconcealmentError("invalid_ephemeral_public_key") from None
        ek, icb, mk = split_key_material(x963_kdf(z, eph_raw, KDF_LEN))
        if not hmac.compare_digest(mac_tag(mk, c), tag):
            raise DeconcealmentError("mac_verification_failed")
        return aes128_ctr_m32(ek, icb, c)

    # instrumented variants --------------------------------------------
    def conceal_instrumented(
        self, scheme_input: bytes, hn_public_key: Any, clock: Callable[[], int] = time.perf_counter_ns
    ) -> Tuple[bytes, Timings]:
        t0 = clock()
        eph_priv, eph_pub = self.generate_ephemeral()
        t1 = clock()
        z = self.shared_secret(eph_priv, hn_public_key)
        t2 = clock()
        ek, icb, mk = split_key_material(x963_kdf(z, eph_pub, KDF_LEN))
        t3 = clock()
        c = aes128_ctr_m32(ek, icb, scheme_input)
        t4 = clock()
        t = mac_tag(mk, c)
        t5 = clock()
        out = eph_pub + c + t
        return out, {
            "ephemeral_keygen": t1 - t0,
            "shared_secret": t2 - t1,
            "kdf": t3 - t2,
            "aes_encrypt": t4 - t3,
            "mac_generate": t5 - t4,
        }

    def deconceal_instrumented(
        self, scheme_output: bytes, hn_private_key: Any, clock: Callable[[], int] = time.perf_counter_ns
    ) -> Tuple[bytes, Timings]:
        t0 = clock()
        eph_raw, c, tag = self.split_output(scheme_output)
        try:
            eph_pub = self.load_ephemeral_public_key(eph_raw)
        except (ValueError, KeyMaterialError, UnsupportedAlgorithm):
            raise DeconcealmentError("invalid_ephemeral_public_key") from None
        t1 = clock()
        z = self.shared_secret(hn_private_key, eph_pub)
        t2 = clock()
        ek, icb, mk = split_key_material(x963_kdf(z, eph_raw, KDF_LEN))
        t3 = clock()
        ok = hmac.compare_digest(mac_tag(mk, c), tag)
        t4 = clock()
        if not ok:
            raise DeconcealmentError("mac_verification_failed")
        p = aes128_ctr_m32(ek, icb, c)
        t5 = clock()
        return p, {
            "parse_validate": t1 - t0,
            "shared_secret": t2 - t1,
            "kdf": t3 - t2,
            "mac_verify": t4 - t3,
            "aes_decrypt": t5 - t4,
        }


@register_scheme
class EciesProfileA(_EciesProfile):
    """ECIES Profile A: Curve25519 / X25519, no point compression."""

    scheme_id = 1
    name = "ECIES Profile A (X25519)"
    sizes = SchemeSizes(hn_private_key=32, hn_public_key=32, ephemeral_public_key=32, mac_tag=MAC_TAG_LEN)

    def generate_hn_keypair(self):
        priv = x25519.X25519PrivateKey.generate()
        return priv, self.serialize_public_key(priv.public_key())

    def load_hn_public_key(self, data: bytes):
        if len(data) != 32:
            raise KeyMaterialError("X25519 public key must be 32 octets")
        return x25519.X25519PublicKey.from_public_bytes(bytes(data))

    def load_hn_private_key(self, data: bytes):
        if len(data) != 32:
            raise KeyMaterialError("X25519 private key must be 32 octets")
        return x25519.X25519PrivateKey.from_private_bytes(bytes(data))

    def generate_ephemeral(self):
        priv = x25519.X25519PrivateKey.generate()  # OpenSSL CSPRNG
        return priv, priv.public_key().public_bytes_raw()

    def ephemeral_from_private(self, raw: bytes):
        priv = self.load_hn_private_key(raw)
        return priv, priv.public_key().public_bytes_raw()

    def shared_secret(self, private_key, peer_public_key) -> bytes:
        # OpenSSL rejects small-order peer points (all-zero output) with ValueError.
        return private_key.exchange(peer_public_key)

    def load_ephemeral_public_key(self, data: bytes):
        return self.load_hn_public_key(data)

    def serialize_public_key(self, public_key) -> bytes:
        return public_key.public_bytes_raw()

    @staticmethod
    def private_bytes(priv) -> bytes:
        return priv.private_bytes_raw()


@register_scheme
class EciesProfileB(_EciesProfile):
    """ECIES Profile B: secp256r1, compressed ephemeral point, ECC CDH."""

    scheme_id = 2
    name = "ECIES Profile B (secp256r1)"
    sizes = SchemeSizes(hn_private_key=32, hn_public_key=33, ephemeral_public_key=33, mac_tag=MAC_TAG_LEN)
    _curve = ec.SECP256R1()

    def generate_hn_keypair(self):
        priv = ec.generate_private_key(self._curve)
        return priv, self.serialize_public_key(priv.public_key())

    def load_hn_public_key(self, data: bytes):
        """Accept compressed (33) or uncompressed (65) SEC 1 encodings."""
        data = bytes(data)
        if not ((len(data) == 33 and data[0] in (2, 3)) or (len(data) == 65 and data[0] == 4)):
            raise KeyMaterialError("secp256r1 public key must be a 33- or 65-octet SEC 1 point")
        # from_encoded_point performs on-curve validation.
        return ec.EllipticCurvePublicKey.from_encoded_point(self._curve, data)

    def load_hn_private_key(self, data: bytes):
        if len(data) != 32:
            raise KeyMaterialError("secp256r1 private key must be 32 octets")
        d = int.from_bytes(data, "big")
        if not 1 <= d < _P256_ORDER:
            raise KeyMaterialError("secp256r1 private scalar out of range")
        return ec.derive_private_key(d, self._curve)

    def generate_ephemeral(self):
        priv = ec.generate_private_key(self._curve)  # OpenSSL CSPRNG
        return priv, self.serialize_public_key(priv.public_key())

    def ephemeral_from_private(self, raw: bytes):
        priv = self.load_hn_private_key(raw)
        return priv, self.serialize_public_key(priv.public_key())

    def shared_secret(self, private_key, peer_public_key) -> bytes:
        # ECDH x-coordinate; cofactor h = 1 so ECC CDH equals plain ECDH.
        return private_key.exchange(ec.ECDH(), peer_public_key)

    def load_ephemeral_public_key(self, data: bytes):
        # The scheme output carries a compressed point only (Annex C.3.4.2).
        if len(data) != 33 or data[0] not in (2, 3):
            raise KeyMaterialError("ephemeral key must be a compressed secp256r1 point")
        return ec.EllipticCurvePublicKey.from_encoded_point(self._curve, bytes(data))

    def serialize_public_key(self, public_key) -> bytes:
        return public_key.public_bytes(serialization.Encoding.X962, serialization.PublicFormat.CompressedPoint)

    @staticmethod
    def private_bytes(priv) -> bytes:
        return priv.private_numbers().private_value.to_bytes(32, "big")
