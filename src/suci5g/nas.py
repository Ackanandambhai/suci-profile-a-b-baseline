"""Minimal 5GMM NAS parsing for capture analysis (TS 24.501 clauses 8.2.6 and 9.1-9.3).

Only what is needed to locate the SUCI in a Registration Request and classify
5GMM message types is implemented; this is not a general NAS decoder.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

from .errors import EncodingError
from .suci import Suci

EPD_5GMM = 0x7E
MESSAGE_TYPES = {
    0x41: "registration_request", 0x42: "registration_accept", 0x43: "registration_complete",
    0x44: "registration_reject", 0x56: "authentication_request", 0x57: "authentication_response",
    0x58: "authentication_reject", 0x59: "authentication_failure", 0x5A: "authentication_result",
    0x5B: "identity_request", 0x5C: "identity_response", 0x5D: "security_mode_command",
    0x5E: "security_mode_complete", 0x5F: "security_mode_reject",
}


@dataclass
class NasInfo:
    security_header: int
    message_type: Optional[int]
    name: str
    plain_payload: Optional[bytes]


def inspect_5gmm(pdu: bytes) -> NasInfo:
    """Classify a 5GMM PDU. For security-protected PDUs the inner message type is
    readable only when the null ciphering algorithm (NEA0) is in use."""
    if len(pdu) < 3 or pdu[0] != EPD_5GMM:
        raise EncodingError("not a 5GMM PDU")
    sht = pdu[1] & 0x0F
    if sht == 0:
        return NasInfo(0, pdu[2], MESSAGE_TYPES.get(pdu[2], f"0x{pdu[2]:02x}"), pdu)
    inner = pdu[7:]  # EPD, SHT, MAC (4), SQN (1)
    if len(inner) >= 3 and inner[0] == EPD_5GMM and (inner[1] & 0x0F) == 0:
        return NasInfo(sht, inner[2], MESSAGE_TYPES.get(inner[2], f"0x{inner[2]:02x}"), inner)
    return NasInfo(sht, None, "protected_unreadable", None)


@dataclass
class RegistrationRequestIdentity:
    suci: Suci
    mobile_identity_ie_len: int  # octets including the 2-octet length field
    nas_pdu_len: int


def suci_from_registration_request(pdu: bytes) -> RegistrationRequestIdentity:
    info = inspect_5gmm(pdu)
    if info.message_type != 0x41 or info.plain_payload is None:
        raise EncodingError("not a readable Registration Request")
    p = info.plain_payload
    # EPD | SHT | type | ngKSI+registration type | 5GS mobile identity (LV-E)
    if len(p) < 6:
        raise EncodingError("truncated Registration Request")
    ie_len = int.from_bytes(p[4:6], "big")
    ie = p[4 : 6 + ie_len]
    if len(ie) != ie_len + 2:
        raise EncodingError("truncated 5GS mobile identity")
    return RegistrationRequestIdentity(Suci.from_nas_ie(ie), len(ie), len(pdu))


def build_registration_request(suci: Suci, registration_type: int = 0x09) -> bytes:
    """Plain initial Registration Request with only mandatory IEs (test helper)."""
    return bytes([EPD_5GMM, 0x00, 0x41, registration_type]) + suci.to_nas_ie()
