"""Home-network key generation and storage.

Private keys are written in OpenSSL-compatible PEM (PKCS#8 for X25519,
SEC 1 "EC PRIVATE KEY" for secp256r1), matching the formats Open5GS reads
from its ``udm.hnet`` configuration. Files are created with mode 0600.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Tuple

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec, x25519

from .schemes.base import get_scheme


def _write_private(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "wb") as fh:
        fh.write(data)
    os.chmod(path, 0o600)


def generate_and_store(scheme_id: int, key_id: int, directory: Path, overwrite: bool = False) -> Tuple[Path, bytes]:
    """Generate a home-network key pair; return (private PEM path, public bytes)."""
    scheme = get_scheme(scheme_id)
    stem = {1: "curve25519", 2: "secp256r1"}[scheme_id]
    priv_path = Path(directory) / f"{stem}-{key_id}.key"
    if priv_path.exists() and not overwrite:
        return priv_path, load_public_from_pem(scheme_id, priv_path.read_bytes())
    priv, pub = scheme.generate_hn_keypair()
    fmt = serialization.PrivateFormat.PKCS8 if scheme_id == 1 else serialization.PrivateFormat.TraditionalOpenSSL
    pem = priv.private_bytes(serialization.Encoding.PEM, fmt, serialization.NoEncryption())
    _write_private(priv_path, pem)
    meta = {"protection_scheme_id": scheme_id, "hn_public_key_id": key_id, "public_key_hex": pub.hex()}
    (Path(directory) / f"{stem}-{key_id}.pub.json").write_text(json.dumps(meta, indent=2) + "\n")
    return priv_path, pub


def load_private_from_pem(scheme_id: int, pem: bytes):
    priv = serialization.load_pem_private_key(pem, password=None)
    if scheme_id == 1 and not isinstance(priv, x25519.X25519PrivateKey):
        raise ValueError("expected an X25519 private key")
    if scheme_id == 2 and not (isinstance(priv, ec.EllipticCurvePrivateKey) and priv.curve.name == "secp256r1"):
        raise ValueError("expected a secp256r1 private key")
    return priv


def load_public_from_pem(scheme_id: int, pem: bytes) -> bytes:
    scheme = get_scheme(scheme_id)
    return scheme.serialize_public_key(load_private_from_pem(scheme_id, pem).public_key())
