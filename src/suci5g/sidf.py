"""Home-network SIDF (co-located with UDM): key store and SUCI de-concealment."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, Tuple

from .encoding import ImsiSupi, bcd_decode
from .errors import DeconcealmentError, EncodingError, UnsupportedSchemeError
from .schemes.base import ProtectionScheme, get_scheme
from .suci import Suci


@dataclass
class HomeNetworkKeyStore:
    """Maps a home-network public key identifier to (scheme, private key)."""

    _keys: Dict[int, Tuple[ProtectionScheme, Any]] = field(default_factory=dict)

    def add(self, key_id: int, scheme_id: int, private_key: Any) -> None:
        if not 0 <= key_id <= 255:
            raise ValueError("key identifier must be 0..255")
        self._keys[key_id] = (get_scheme(scheme_id), private_key)

    def add_raw(self, key_id: int, scheme_id: int, raw_private: bytes) -> None:
        scheme = get_scheme(scheme_id)
        self._keys[key_id] = (scheme, scheme.load_hn_private_key(raw_private))

    def lookup(self, key_id: int, scheme_id: int) -> Tuple[ProtectionScheme, Any]:
        try:
            get_scheme(scheme_id)
        except UnsupportedSchemeError:
            raise DeconcealmentError("unsupported_protection_scheme") from None
        entry = self._keys.get(key_id)
        if entry is None:
            raise DeconcealmentError("unknown_hn_public_key_id")
        if entry[0].scheme_id != scheme_id:
            raise DeconcealmentError("scheme_key_id_mismatch")
        return entry


class Sidf:
    def __init__(self, keystore: HomeNetworkKeyStore):
        self.keystore = keystore

    def deconceal(self, suci: Suci) -> ImsiSupi:
        scheme, priv = self.keystore.lookup(suci.hn_public_key_id, suci.protection_scheme_id)
        plaintext = scheme.deconceal(suci.scheme_output, priv)
        try:
            msin = bcd_decode(plaintext)
            return suci.supi(msin)
        except EncodingError:
            raise DeconcealmentError("invalid_msin_encoding") from None
