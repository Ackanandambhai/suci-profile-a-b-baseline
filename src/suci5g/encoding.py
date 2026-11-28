"""SUPI parsing and BCD encoding.

References:
  * 3GPP TS 23.003, clause 2.2 (IMSI structure) and clause 2.2A/2.2B (SUPI, SUCI).
  * 3GPP TS 24.501, clause 9.11.3.4 (5GS mobile identity, BCD digit packing).
  * 3GPP TS 33.501, Annex C.3: for an IMSI-type SUPI the ECIES scheme input is
    the MSIN encoded as BCD digits (two digits per octet, first digit in the
    low-order nibble, 0xF filler in the final high-order nibble if the number
    of digits is odd).
"""
from __future__ import annotations

from dataclasses import dataclass

from .errors import EncodingError


def _require_digits(value: str, name: str, min_len: int, max_len: int) -> None:
    if not isinstance(value, str) or not value.isascii() or not value.isdigit():
        raise EncodingError(f"{name} must contain decimal digits only")
    if not (min_len <= len(value) <= max_len):
        raise EncodingError(f"{name} length must be in [{min_len}, {max_len}]")


def bcd_encode(digits: str) -> bytes:
    """Pack decimal digits into TS 24.501 BCD (low nibble first, 0xF filler)."""
    _require_digits(digits, "digit string", 1, 64)
    out = bytearray()
    for i in range(0, len(digits), 2):
        low = int(digits[i])
        high = int(digits[i + 1]) if i + 1 < len(digits) else 0xF
        out.append((high << 4) | low)
    return bytes(out)


def bcd_decode(data: bytes) -> str:
    """Inverse of :func:`bcd_encode`; rejects non-decimal nibbles.

    A 0xF nibble is accepted only as the high nibble of the final octet.
    """
    if not data:
        raise EncodingError("empty BCD field")
    digits = []
    last = len(data) - 1
    for idx, octet in enumerate(data):
        low, high = octet & 0x0F, octet >> 4
        if low > 9:
            raise EncodingError("invalid BCD nibble")
        digits.append(str(low))
        if high == 0xF:
            if idx != last:
                raise EncodingError("BCD filler before final octet")
        elif high > 9:
            raise EncodingError("invalid BCD nibble")
        else:
            digits.append(str(high))
    return "".join(digits)


@dataclass(frozen=True)
class ImsiSupi:
    """An IMSI-type SUPI split into MCC, MNC and MSIN (TS 23.003 clause 2.2)."""

    mcc: str
    mnc: str
    msin: str

    def __post_init__(self) -> None:
        _require_digits(self.mcc, "MCC", 3, 3)
        _require_digits(self.mnc, "MNC", 2, 3)
        # IMSI is at most 15 digits.
        _require_digits(self.msin, "MSIN", 1, 15 - 3 - len(self.mnc))

    @property
    def imsi(self) -> str:
        return self.mcc + self.mnc + self.msin

    def __str__(self) -> str:
        return f"imsi-{self.imsi}"

    def scheme_input(self) -> bytes:
        """ECIES scheme input: BCD-encoded MSIN (TS 33.501 Annex C.3)."""
        return bcd_encode(self.msin)


def parse_imsi_supi(supi: str, mnc_length: int) -> ImsiSupi:
    """Parse ``imsi-<digits>``.

    The MNC length (2 or 3) cannot be inferred from the IMSI digits alone and
    must therefore be supplied from the subscriber's home PLMN configuration.
    """
    if mnc_length not in (2, 3):
        raise EncodingError("MNC length must be 2 or 3")
    if not isinstance(supi, str) or not supi.startswith("imsi-"):
        raise EncodingError("SUPI must use the 'imsi-' type prefix")
    digits = supi[5:]
    _require_digits(digits, "IMSI", 6, 15)
    return ImsiSupi(digits[:3], digits[3 : 3 + mnc_length], digits[3 + mnc_length :])
