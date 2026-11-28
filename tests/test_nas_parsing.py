"""Tests for the NAS helper used in capture analysis."""
import pytest

from suci5g import EncodingError, Suci, get_scheme
from suci5g.nas import build_registration_request, inspect_5gmm, suci_from_registration_request


@pytest.mark.parametrize("sid", [1, 2])
def test_registration_request_roundtrip(sid):
    s = get_scheme(sid)
    _, pub = s.generate_hn_keypair()
    out = s.conceal(bytes.fromhex("0000000010"), s.load_hn_public_key(pub))
    suci = Suci("999", "70", "0000", sid, sid, out)
    pdu = build_registration_request(suci)
    rr = suci_from_registration_request(pdu)
    assert rr.suci == suci
    assert rr.mobile_identity_ie_len == 2 + 8 + len(out)
    assert rr.nas_pdu_len == 4 + rr.mobile_identity_ie_len


def test_protected_nea0_inner_message_readable():
    inner = bytes([0x7E, 0x00, 0x43])
    pdu = bytes([0x7E, 0x02, 1, 2, 3, 4, 0]) + inner
    assert inspect_5gmm(pdu).name == "registration_complete"


def test_protected_ciphered_unreadable():
    pdu = bytes([0x7E, 0x02, 1, 2, 3, 4, 0, 0x91, 0x22, 0x33])
    assert inspect_5gmm(pdu).name == "protected_unreadable"


def test_rejects_non_5gmm():
    with pytest.raises(EncodingError):
        inspect_5gmm(bytes([0x2E, 0x00, 0xC1]))
