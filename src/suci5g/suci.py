"""SUCI representation, string form and NAS binary encoding.

String form (TS 23.003 clause 2.2B, as used on the SBI by AUSF/UDM):
    suci-0-<MCC>-<MNC>-<RoutingIndicator>-<ProtectionSchemeId>-<HNPublicKeyId>-<SchemeOutput hex>

NAS form (TS 24.501 clause 9.11.3.4, 5GS mobile identity, type SUCI, SUPI format IMSI):
    octet 1   : 0 | SUPI format (000 = IMSI) | 0 | type of identity (001 = SUCI)  -> 0x01
    octets 2-4: MCC digit 2|1, MNC digit 3|MCC digit 3, MNC digit 2|1 (0xF if 2-digit MNC)
    octets 5-6: routing indicator digit 2|1, digit 4|3 (unused digits 0xF)
    octet 7   : spare (0000) | protection scheme identifier (4 bits)
    octet 8   : home network public key identifier (0..255)
    octets 9+ : scheme output
In the Registration Request the IE is mandatory and LV-E encoded, so a 2-octet
length precedes the contents (TS 24.501 clause 8.2.6, Table 8.2.6.1.1).
"""
from __future__ import annotations

from dataclasses import dataclass

from .encoding import ImsiSupi, _require_digits
from .errors import EncodingError

IDENTITY_TYPE_SUCI = 0b001
SUPI_FORMAT_IMSI = 0b000


@dataclass(frozen=True)
class Suci:
    mcc: str
    mnc: str
    routing_indicator: str
    protection_scheme_id: int
    hn_public_key_id: int
    scheme_output: bytes

    def __post_init__(self) -> None:
        _require_digits(self.mcc, "MCC", 3, 3)
        _require_digits(self.mnc, "MNC", 2, 3)
        _require_digits(self.routing_indicator, "routing indicator", 1, 4)
        if not 1 <= self.protection_scheme_id <= 0xF:
            raise EncodingError("protection scheme identifier must be 1..15 (null scheme excluded)")
        if not 0 <= self.hn_public_key_id <= 255:
            raise EncodingError("home network public key identifier must be 0..255")
        if not self.scheme_output:
            raise EncodingError("empty scheme output")

    # --- string form ----------------------------------------------------
    def to_string(self) -> str:
        return (
            f"suci-0-{self.mcc}-{self.mnc}-{self.routing_indicator}-"
            f"{self.protection_scheme_id}-{self.hn_public_key_id}-{self.scheme_output.hex()}"
        )

    @classmethod
    def from_string(cls, value: str) -> "Suci":
        parts = value.split("-")
        if len(parts) != 8 or parts[0] != "suci" or parts[1] != "0":
            raise EncodingError("malformed IMSI-based SUCI string")
        try:
            psi, kid, out = int(parts[5]), int(parts[6]), bytes.fromhex(parts[7])
        except ValueError:
            raise EncodingError("malformed SUCI numeric or hex field") from None
        return cls(parts[2], parts[3], parts[4], psi, kid, out)

    # --- NAS form ---------------------------------------------------------
    def to_nas_contents(self) -> bytes:
        m, n, r = self.mcc, self.mnc, self.routing_indicator.ljust(4, "F")
        mnc3 = int(n[2]) if len(n) == 3 else 0xF
        nib = lambda c: 0xF if c == "F" else int(c)  # noqa: E731
        return bytes(
            [
                (SUPI_FORMAT_IMSI << 4) | IDENTITY_TYPE_SUCI,
                (int(m[1]) << 4) | int(m[0]),
                (mnc3 << 4) | int(m[2]),
                (int(n[1]) << 4) | int(n[0]),
                (nib(r[1]) << 4) | nib(r[0]),
                (nib(r[3]) << 4) | nib(r[2]),
                self.protection_scheme_id & 0x0F,
                self.hn_public_key_id,
            ]
        ) + self.scheme_output

    def to_nas_ie(self) -> bytes:
        """LV-E encoded 5GS mobile identity IE as carried in a Registration Request."""
        c = self.to_nas_contents()
        return len(c).to_bytes(2, "big") + c

    @classmethod
    def from_nas_contents(cls, data: bytes) -> "Suci":
        if len(data) < 9:
            raise EncodingError("truncated SUCI mobile identity")
        if data[0] & 0x07 != IDENTITY_TYPE_SUCI or (data[0] >> 4) & 0x07 != SUPI_FORMAT_IMSI:
            raise EncodingError("not an IMSI-format SUCI")

        def d(x: int) -> str:
            if x > 9:
                raise EncodingError("invalid BCD digit in PLMN identity")
            return str(x)

        mcc = d(data[1] & 0xF) + d(data[1] >> 4) + d(data[2] & 0xF)
        mnc = d(data[3] & 0xF) + d(data[3] >> 4) + ("" if data[2] >> 4 == 0xF else d(data[2] >> 4))
        ri_nibbles = [data[4] & 0xF, data[4] >> 4, data[5] & 0xF, data[5] >> 4]
        ri = ""
        for i, x in enumerate(ri_nibbles):
            if x == 0xF:
                if any(y != 0xF for y in ri_nibbles[i:]):
                    raise EncodingError("invalid routing indicator filler")
                break
            ri += d(x)
        if data[6] >> 4:
            raise EncodingError("non-zero spare bits before protection scheme identifier")
        return cls(mcc, mnc, ri, data[6] & 0x0F, data[7], bytes(data[8:]))

    @classmethod
    def from_nas_ie(cls, data: bytes) -> "Suci":
        if len(data) < 2 or int.from_bytes(data[:2], "big") != len(data) - 2:
            raise EncodingError("5GS mobile identity length mismatch")
        return cls.from_nas_contents(data[2:])

    def supi(self, msin: str) -> ImsiSupi:
        return ImsiSupi(self.mcc, self.mnc, msin)
