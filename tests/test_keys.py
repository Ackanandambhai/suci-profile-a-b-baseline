"""Key generation, storage permissions and Open5GS key-file compatibility."""
import base64
import stat

import pytest

from suci5g import HomeNetworkKeyStore, Sidf, UsimProfile, parse_imsi_supi
from suci5g.keys import generate_and_store, load_private_from_pem


def _der(pem: bytes) -> bytes:
    body = b"".join(l for l in pem.splitlines() if not l.startswith(b"-----"))
    return base64.b64decode(body)


@pytest.mark.parametrize("sid", [1, 2])
def test_generate_store_permissions_and_roundtrip(tmp_path, sid):
    path, pub = generate_and_store(sid, sid, tmp_path)
    assert stat.S_IMODE(path.stat().st_mode) == 0o600
    priv = load_private_from_pem(sid, path.read_bytes())
    ks = HomeNetworkKeyStore()
    ks.add(sid, sid, priv)
    ue = UsimProfile(parse_imsi_supi("imsi-999700000000001", 2), "0000", sid, sid, pub)
    assert str(Sidf(ks).deconceal(ue.conceal())) == "imsi-999700000000001"
    # idempotent: a second call keeps the existing key
    path2, pub2 = generate_and_store(sid, sid, tmp_path)
    assert path2 == path and pub2 == pub


def test_open5gs_key_file_layout(tmp_path):
    """Open5GS lib/crypt expects PKCS#8 X25519 with a fixed 16-octet header and a
    121-octet SEC 1 secp256r1 structure beginning 30 77 02 01 01 04 20."""
    pa, _ = generate_and_store(1, 1, tmp_path)
    der = _der(pa.read_bytes())
    assert pa.read_bytes().startswith(b"-----BEGIN PRIVATE KEY-----")
    assert der[:16].hex() == "302e020100300506032b656e04220420" and len(der) == 48
    pb, _ = generate_and_store(2, 2, tmp_path)
    der = _der(pb.read_bytes())
    assert pb.read_bytes().startswith(b"-----BEGIN EC PRIVATE KEY-----")
    assert der[:7].hex() == "30770201010420" and len(der) == 121
