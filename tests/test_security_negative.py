"""Negative and robustness tests for concealment and de-concealment."""
import pytest

from suci5g import (
    DeconcealmentError, EncodingError, HomeNetworkKeyStore, KeyMaterialError, Sidf, Suci,
    UnsupportedSchemeError, UsimProfile, bcd_decode, bcd_encode, get_scheme, parse_imsi_supi,
    register_scheme,
)
from suci5g.schemes.ecies import EciesProfileA, aes128_ctr_m32

SUPI = "imsi-999700000000001"


@pytest.fixture(params=[1, 2], ids=["profileA", "profileB"])
def setup(request):
    sid = request.param
    s = get_scheme(sid)
    priv, pub = s.generate_hn_keypair()
    ks = HomeNetworkKeyStore()
    ks.add(sid, sid, priv)
    ue = UsimProfile(parse_imsi_supi(SUPI, 2), "0000", sid, sid, pub)
    return s, priv, pub, ks, ue


def test_successful_roundtrip(setup):
    s, _, _, ks, ue = setup
    suci = ue.conceal()
    assert str(Sidf(ks).deconceal(suci)) == SUPI
    assert len(suci.scheme_output) == s.scheme_output_size(5)


def test_fresh_ephemeral_keys_unlinkable_outputs(setup):
    s, _, _, ks, ue = setup
    outs = [ue.conceal().scheme_output for _ in range(200)]
    e_len = s.sizes.ephemeral_public_key
    assert len({o[:e_len] for o in outs}) == 200  # distinct ephemeral keys
    assert len({o[e_len:] for o in outs}) == 200  # distinct ciphertext||tag
    assert all(str(Sidf(ks).deconceal(Suci("999", "70", "0000", s.scheme_id, s.scheme_id, o))) == SUPI for o in outs)


def test_wrong_hn_private_key(setup):
    s, _, _, _, ue = setup
    other, _ = s.generate_hn_keypair()
    ks = HomeNetworkKeyStore()
    ks.add(s.scheme_id, s.scheme_id, other)
    with pytest.raises(DeconcealmentError) as e:
        Sidf(ks).deconceal(ue.conceal())
    assert e.value.reason == "mac_verification_failed"


@pytest.mark.parametrize("region", ["ciphertext", "mac"])
def test_bit_flip_rejected(setup, region):
    s, priv, _, _, ue = setup
    out = bytearray(ue.conceal().scheme_output)
    e = s.sizes.ephemeral_public_key
    positions = range(e, len(out) - 8) if region == "ciphertext" else range(len(out) - 8, len(out))
    for pos in positions:
        for bit in range(8):
            m = bytearray(out)
            m[pos] ^= 1 << bit
            with pytest.raises(DeconcealmentError) as err:
                s.deconceal(bytes(m), priv)
            assert err.value.reason == "mac_verification_failed"


def test_modified_ephemeral_key_rejected(setup):
    s, priv, _, _, ue = setup
    out = bytearray(ue.conceal().scheme_output)
    out[5] ^= 0x01
    with pytest.raises(DeconcealmentError) as err:
        s.deconceal(bytes(out), priv)
    assert err.value.reason in ("mac_verification_failed", "invalid_ephemeral_public_key")


def test_invalid_ephemeral_profile_a_small_order_point():
    s = get_scheme(1)
    priv, _ = s.generate_hn_keypair()
    for point in (bytes(32), (1).to_bytes(32, "little")):  # u = 0 and u = 1 are small-order
        with pytest.raises(DeconcealmentError) as err:
            s.deconceal(point + b"\x00" * 5 + b"\x00" * 8, priv)
        assert err.value.reason == "invalid_ephemeral_public_key"


@pytest.mark.parametrize(
    "eph",
    [
        b"\x04" + bytes(32),  # wrong prefix for compressed form
        b"\x02" + (1).to_bytes(32, "big"),  # x = 1: x^3-3x+b is a non-residue, not on secp256r1
        b"\x02" + b"\xff" * 32,  # x >= p
        b"\x05" + bytes(32),
    ],
)
def test_invalid_ephemeral_profile_b(eph):
    s = get_scheme(2)
    priv, _ = s.generate_hn_keypair()
    with pytest.raises(DeconcealmentError) as err:
        s.deconceal(eph + b"\x00" * 13, priv)
    assert err.value.reason == "invalid_ephemeral_public_key"


@pytest.mark.parametrize("cut", [0, 1, 8, 30, 40, 41])
def test_truncated_scheme_output(setup, cut):
    s, priv, _, _, ue = setup
    out = ue.conceal().scheme_output
    trunc = out[: min(cut, s.sizes.ephemeral_public_key + 8)]
    with pytest.raises(DeconcealmentError):
        s.deconceal(trunc, priv)


def test_truncated_by_one_octet_fails_mac(setup):
    s, priv, _, _, ue = setup
    out = ue.conceal().scheme_output
    with pytest.raises(DeconcealmentError):
        s.deconceal(out[:-1], priv)


def test_unsupported_scheme_identifiers():
    for sid in (0, 3, 0xB, 0xC, 0xF):
        with pytest.raises(UnsupportedSchemeError):
            get_scheme(sid)
    ks = HomeNetworkKeyStore()
    with pytest.raises(DeconcealmentError) as err:
        Sidf(ks).deconceal(Suci("999", "70", "0000", 3, 1, b"\x00" * 45))
    assert err.value.reason == "unsupported_protection_scheme"
    with pytest.raises(EncodingError):
        Suci("999", "70", "0000", 0, 1, b"\x00")  # null scheme is not representable


def test_null_scheme_cannot_be_registered():
    class Null(EciesProfileA):
        scheme_id = 0

    with pytest.raises(ValueError):
        register_scheme(Null)


def test_incorrect_hn_public_key_identifier(setup):
    s, _, _, ks, ue = setup
    suci = ue.conceal()
    bad = Suci(suci.mcc, suci.mnc, suci.routing_indicator, suci.protection_scheme_id, 99, suci.scheme_output)
    with pytest.raises(DeconcealmentError) as err:
        Sidf(ks).deconceal(bad)
    assert err.value.reason == "unknown_hn_public_key_id"


def test_scheme_and_key_identifier_mismatch():
    a, b = get_scheme(1), get_scheme(2)
    ks = HomeNetworkKeyStore()
    ks.add(1, 1, a.generate_hn_keypair()[0])
    with pytest.raises(DeconcealmentError) as err:
        Sidf(ks).deconceal(Suci("999", "70", "0000", 2, 1, b"\x02" * 46))
    assert err.value.reason == "scheme_key_id_mismatch"


def test_invalid_msin_encoding_after_successful_mac():
    # A correctly authenticated scheme output whose plaintext is not valid BCD.
    s = get_scheme(1)
    priv, pub = s.generate_hn_keypair()
    out = s.conceal(b"\xab\xcd", s.load_hn_public_key(pub))
    ks = HomeNetworkKeyStore()
    ks.add(1, 1, priv)
    with pytest.raises(DeconcealmentError) as err:
        Sidf(ks).deconceal(Suci("999", "70", "0000", 1, 1, out))
    assert err.value.reason == "invalid_msin_encoding"


@pytest.mark.parametrize(
    "msin,encoded",
    [("0000000001", "0000000010"), ("001002086", "00012080f6"), ("1", "f1"), ("12", "21"), ("123", "21f3")],
)
def test_bcd_odd_and_even(msin, encoded):
    assert bcd_encode(msin).hex() == encoded
    assert bcd_decode(bytes.fromhex(encoded)) == msin


@pytest.mark.parametrize("bad", ["", "12a", "１２", " 1"])
def test_bcd_rejects_non_digits(bad):
    with pytest.raises(EncodingError):
        bcd_encode(bad)


@pytest.mark.parametrize("bad", ["1a", "f1f1", "ff", "a0"])
def test_bcd_decode_rejects_invalid(bad):
    with pytest.raises(EncodingError):
        bcd_decode(bytes.fromhex(bad))


@pytest.mark.parametrize("supi", ["imsi-99970", "nai-user@example", "imsi-9997000000000011", "imsi-99970abc00001"])
def test_malformed_supi(supi):
    with pytest.raises(EncodingError):
        parse_imsi_supi(supi, 2)


def test_supi_parsing_three_digit_mnc():
    s = parse_imsi_supi("imsi-310260123456789", 3)
    assert (s.mcc, s.mnc, s.msin) == ("310", "260", "123456789")


def test_invalid_hn_keys():
    with pytest.raises(KeyMaterialError):
        get_scheme(1).load_hn_public_key(b"\x00" * 31)
    with pytest.raises(KeyMaterialError):
        get_scheme(2).load_hn_private_key(b"\x00" * 32)
    with pytest.raises(KeyMaterialError):
        get_scheme(2).load_hn_private_key(b"\xff" * 32)
    with pytest.raises((KeyMaterialError, ValueError)):
        get_scheme(2).load_hn_public_key(b"\x02" + (1).to_bytes(32, "big"))


def test_nas_encoding_fields():
    suci = Suci("999", "70", "0000", 1, 1, b"\xaa" * 45)
    c = suci.to_nas_contents()
    assert c[:8].hex() == "0199f90700000101"
    ie = suci.to_nas_ie()
    assert int.from_bytes(ie[:2], "big") == 53 and len(ie) == 55
    assert Suci.from_nas_ie(ie) == suci
    assert Suci("310", "260", "12", 2, 4, b"\x01").to_nas_contents()[:8].hex() == "0113006221ff0204"


@pytest.mark.parametrize("bad", ["", "00", "0199f90700000f", "0299f90700000101aa", "0199f907000011" + "01aa"])
def test_nas_decoding_rejects_malformed(bad):
    with pytest.raises(EncodingError):
        Suci.from_nas_contents(bytes.fromhex(bad))


def test_suci_string_roundtrip_and_errors():
    s = Suci("999", "70", "0000", 2, 2, b"\x01\x02")
    assert s.to_string() == "suci-0-999-70-0000-2-2-0102"
    assert Suci.from_string(s.to_string()) == s
    for bad in ("suci-0-999-70-0000-2-2-zz", "suci-1-999-70-0000-2-2-01", "suci-0-999-70-0000-2-2"):
        with pytest.raises(EncodingError):
            Suci.from_string(bad)


def test_aes_ctr_counter_wrap_m32():
    from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes

    key = bytes(range(16))
    icb = bytes(12) + b"\xff\xff\xff\xff"
    data = bytes(48)
    out = aes128_ctr_m32(key, icb, data)
    ecb = Cipher(algorithms.AES(key), modes.ECB()).encryptor()
    ks = ecb.update(icb + bytes(12) + b"\x00\x00\x00\x00" + bytes(12) + b"\x00\x00\x00\x01")
    assert out == ks  # data is zero, so output equals the keystream
