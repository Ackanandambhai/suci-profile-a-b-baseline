"""Validation against 3GPP TS 33.501 Annex C.4 test data, intermediate value by value."""
import json
from pathlib import Path

import pytest

from suci5g import Sidf, HomeNetworkKeyStore, Suci, bcd_decode, bcd_encode, get_scheme
from suci5g.kdf import x963_kdf, x963_kdf_reference
from suci5g.schemes.ecies import KDF_LEN, aes128_ctr_m32, mac_tag, split_key_material

VECTORS = json.loads((Path(__file__).parents[1] / "test_vectors" / "ts33501_annex_c4_ecies.json").read_text())["vectors"]
H = bytes.fromhex


@pytest.fixture(params=VECTORS, ids=[v["id"] for v in VECTORS])
def tv(request):
    return request.param


def test_hn_public_key_from_private(tv):
    s = get_scheme(tv["protection_scheme_id"])
    priv = s.load_hn_private_key(H(tv["hn_private_key"]))
    assert s.serialize_public_key(priv.public_key()) == H(tv["hn_public_key"])


def test_ephemeral_public_key(tv):
    s = get_scheme(tv["protection_scheme_id"])
    _, pub = s.ephemeral_from_private(H(tv["eph_private_key"]))
    assert pub == H(tv["eph_public_key"])


def test_shared_secret_both_sides(tv):
    s = get_scheme(tv["protection_scheme_id"])
    hn_priv = s.load_hn_private_key(H(tv["hn_private_key"]))
    hn_pub = s.load_hn_public_key(H(tv["hn_public_key"]))
    e_priv, e_pub = s.ephemeral_from_private(H(tv["eph_private_key"]))
    ue_z = s.shared_secret(e_priv, hn_pub)
    hn_z = s.shared_secret(hn_priv, s.load_ephemeral_public_key(e_pub))
    assert ue_z == hn_z == H(tv["shared_secret"])


def test_kdf_and_partition(tv):
    k = x963_kdf(H(tv["shared_secret"]), H(tv["eph_public_key"]), KDF_LEN)
    assert k == x963_kdf_reference(H(tv["shared_secret"]), H(tv["eph_public_key"]), KDF_LEN)
    ek, icb, mk = split_key_material(k)
    assert (ek, icb, mk) == (H(tv["enc_key"]), H(tv["icb"]), H(tv["mac_key"]))


def test_aes_ctr_and_mac(tv):
    c = aes128_ctr_m32(H(tv["enc_key"]), H(tv["icb"]), H(tv["plaintext"]))
    assert c == H(tv["ciphertext"])
    assert aes128_ctr_m32(H(tv["enc_key"]), H(tv["icb"]), c) == H(tv["plaintext"])
    assert mac_tag(H(tv["mac_key"]), c) == H(tv["mac_tag"])


def test_full_scheme_output_and_deconcealment(tv):
    s = get_scheme(tv["protection_scheme_id"])
    hn_pub = s.load_hn_public_key(H(tv["hn_public_key"]))
    out = s.conceal_with_ephemeral(H(tv["plaintext"]), hn_pub, H(tv["eph_private_key"]))
    assert out == H(tv["scheme_output"])
    hn_priv = s.load_hn_private_key(H(tv["hn_private_key"]))
    assert s.deconceal(out, hn_priv) == H(tv["plaintext"])
    p, timings = s.deconceal_instrumented(out, hn_priv)
    assert p == H(tv["plaintext"]) and set(timings) == set(s.deconceal_phases)


def test_profile_b_uncompressed_hn_key_equivalent():
    v = next(x for x in VECTORS if x["id"] == "C.4.4.1")
    s = get_scheme(2)
    pub = s.load_hn_public_key(H(v["hn_public_key_uncompressed"]))
    assert s.conceal_with_ephemeral(H(v["plaintext"]), pub, H(v["eph_private_key"])) == H(v["scheme_output"])


@pytest.mark.parametrize("vid", ["C.4.3.1", "C.4.4.1"])
def test_recovered_msin_and_suci_roundtrip(vid):
    v = next(x for x in VECTORS if x["id"] == vid)
    assert bcd_encode(v["msin"]) == H(v["plaintext"])
    assert bcd_decode(H(v["plaintext"])) == v["msin"]
    ks = HomeNetworkKeyStore()
    ks.add_raw(7, v["protection_scheme_id"], H(v["hn_private_key"]))
    suci = Suci("999", "70", "0000", v["protection_scheme_id"], 7, H(v["scheme_output"]))
    assert Sidf(ks).deconceal(Suci.from_nas_ie(suci.to_nas_ie())).msin == v["msin"]
    assert Sidf(ks).deconceal(Suci.from_string(suci.to_string())).msin == v["msin"]
