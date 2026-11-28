"""UE-side SUPI-to-SUCI concealment (TS 33.501 clause 6.12.2)."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from .encoding import ImsiSupi
from .schemes.base import ProtectionScheme, get_scheme
from .suci import Suci


@dataclass
class UsimProfile:
    """Home-network parameters provisioned in the USIM/ME."""

    supi: ImsiSupi
    routing_indicator: str
    protection_scheme_id: int
    hn_public_key_id: int
    hn_public_key_bytes: bytes

    def __post_init__(self) -> None:
        self.scheme: ProtectionScheme = get_scheme(self.protection_scheme_id)
        self._hn_pub: Any = self.scheme.load_hn_public_key(self.hn_public_key_bytes)

    def conceal(self) -> Suci:
        """Generate a fresh SUCI; a new ephemeral key is used on every call."""
        out = self.scheme.conceal(self.supi.scheme_input(), self._hn_pub)
        return Suci(
            self.supi.mcc,
            self.supi.mnc,
            self.routing_indicator,
            self.protection_scheme_id,
            self.hn_public_key_id,
            out,
        )
