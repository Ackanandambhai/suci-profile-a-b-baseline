"""Protection-scheme abstraction and registry.

The framework is deliberately scheme-agnostic: a protection scheme maps a
scheme input (BCD MSIN) and a home-network public key to an opaque scheme
output, and maps the scheme output back using the home-network private key.
ECIES Profiles A and B (TS 33.501 Annex C.3) are the implemented schemes.
KEM-based post-quantum (ML-KEM, FIPS 203) and hybrid ECC/ML-KEM schemes can
be added later by subclassing :class:`ProtectionScheme` and registering an
experimental identifier; benchmarking, SUCI encoding and the SIDF are
unchanged because they use only this interface.

Protection scheme identifier space (TS 24.501 Table 9.11.3.4.1 / TS 33.501
Annex C.1): 0x0 null scheme (excluded from this project), 0x1 Profile A,
0x2 Profile B, 0x3-0xB reserved, 0xC-0xF HPLMN proprietary.
"""
from __future__ import annotations

import time
from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Any, Callable, Dict, Tuple, Type

from ..errors import UnsupportedSchemeError

Timings = Dict[str, int]  # phase name -> elapsed nanoseconds


@dataclass(frozen=True)
class SchemeSizes:
    """Static size properties in octets (ciphertext excluded: input dependent)."""

    hn_private_key: int
    hn_public_key: int
    ephemeral_public_key: int  # or KEM ciphertext for future KEM-based schemes
    mac_tag: int


class ProtectionScheme(ABC):
    """Interface implemented by every SUCI protection scheme."""

    scheme_id: int
    name: str
    sizes: SchemeSizes
    # Ordered phase names reported by the instrumented methods.
    conceal_phases: Tuple[str, ...] = ()
    deconceal_phases: Tuple[str, ...] = ()

    # --- key management -------------------------------------------------
    @abstractmethod
    def generate_hn_keypair(self) -> Tuple[Any, bytes]:
        """Return (private key object, serialized public key)."""

    @abstractmethod
    def load_hn_public_key(self, data: bytes) -> Any:
        """Validate and load a serialized home-network public key."""

    @abstractmethod
    def load_hn_private_key(self, data: bytes) -> Any:
        """Validate and load a raw home-network private key."""

    # --- core operations ------------------------------------------------
    @abstractmethod
    def conceal(self, scheme_input: bytes, hn_public_key: Any) -> bytes:
        """UE side: produce the scheme output."""

    @abstractmethod
    def deconceal(self, scheme_output: bytes, hn_private_key: Any) -> bytes:
        """Home-network (SIDF) side: recover the scheme input."""

    # --- instrumented variants for operation-wise benchmarking -----------
    @abstractmethod
    def conceal_instrumented(
        self, scheme_input: bytes, hn_public_key: Any, clock: Callable[[], int] = time.perf_counter_ns
    ) -> Tuple[bytes, Timings]:
        """As :meth:`conceal`, also returning per-phase durations."""

    @abstractmethod
    def deconceal_instrumented(
        self, scheme_output: bytes, hn_private_key: Any, clock: Callable[[], int] = time.perf_counter_ns
    ) -> Tuple[bytes, Timings]:
        """As :meth:`deconceal`, also returning per-phase durations."""

    def scheme_output_size(self, scheme_input_len: int) -> int:
        return self.sizes.ephemeral_public_key + scheme_input_len + self.sizes.mac_tag


_REGISTRY: Dict[int, Type[ProtectionScheme]] = {}


def register_scheme(cls: Type[ProtectionScheme]) -> Type[ProtectionScheme]:
    if cls.scheme_id == 0:
        raise ValueError("the null protection scheme is outside the scope of this framework")
    if not 0 < cls.scheme_id <= 0xF:
        raise ValueError("protection scheme identifier must fit in 4 bits")
    if cls.scheme_id in _REGISTRY:
        raise ValueError(f"scheme id {cls.scheme_id} already registered")
    _REGISTRY[cls.scheme_id] = cls
    return cls


def get_scheme(scheme_id: int) -> ProtectionScheme:
    try:
        return _REGISTRY[scheme_id]()
    except KeyError:
        raise UnsupportedSchemeError(f"unsupported protection scheme identifier {scheme_id}") from None


def registered_schemes() -> Dict[int, str]:
    return {sid: cls.name for sid, cls in sorted(_REGISTRY.items())}
