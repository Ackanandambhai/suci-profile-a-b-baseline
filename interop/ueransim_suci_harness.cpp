// Interoperability harness: drives the UERANSIM SUCI generation code paths
// (src/ue/nas/mm/identity.cpp generateSUCIProfileA and
//  src/ue/nas/mm/ecies_profile_b.cpp eciesProfileB) outside the UE process.
// The Profile A body mirrors identity.cpp at the recorded UERANSIM commit;
// the Profile B function is linked unmodified from the UERANSIM source tree.
// Output: one line per concealment, "<profile> <mode> <scheme_output_hex>".
// UERANSIM is GPL-3.0 licensed; this harness is compiled against, not copied into, that tree.
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <fstream>
#include <iostream>
#include <string>

#include <ext/compact25519/compact_x25519.hpp>
#include <ext/crypt-ext/aes.hpp>
#include <ext/crypt-ext/hmac-sha256.h>
#include <ext/crypt-ext/x963kdf.h>
#include <lib/nas/base.hpp>
#include <ue/nas/mm/ecies_profile_b.hpp>
#include <utils/common.hpp>
#include <utils/octet_string.hpp>
#include <utils/random.hpp>

// Profile A as in NasMm::generateSUCIProfileA, with an optional fixed seed.
static std::string profileA(const std::string &msinDigits, const OctetString &hnPublicKey, const OctetString *fixedSeed)
{
    OctetString randomSeed;
    if (fixedSeed)
        randomSeed = fixedSeed->copy();
    else
    {
        std::string name("Seed for x25519 generation");
        std::string seed;
        Random rnd = Random::Mixed(name);
        int intLength = sizeof(int32_t);
        for (int i = 0; i < (X25519_KEY_SIZE / intLength); i++)
            seed = seed + utils::IntToHex(rnd.nextI());
        randomSeed = OctetString::FromHex(seed);
    }
    uint8_t privateKey[X25519_KEY_SIZE];
    uint8_t publicKey[X25519_KEY_SIZE];
    compact_x25519_keygen(privateKey, publicKey, randomSeed.data());
    OctetString uePrivateKey = OctetString::FromArray(privateKey, X25519_KEY_SIZE);
    OctetString uePublicKey = OctetString::FromArray(publicKey, X25519_KEY_SIZE);
    OctetString shared;
    shared.appendPadding(32);
    compact_x25519_shared(shared.data(), uePrivateKey.data(), hnPublicKey.data());
    uint8_t derivatedKey[64];
    x963kdf(derivatedKey, shared.data(), uePublicKey.data(), 64);
    OctetString buf = OctetString::FromArray(derivatedKey, 64);
    OctetString encryptionKey = buf.subCopy(0, 16);
    OctetString initializationVector = buf.subCopy(16, 16);
    OctetString macKey = buf.subCopy(32, 32);
    OctetString msin;
    nas::EncodeBcdString(msin, msinDigits, ~0, false, 0);
    struct AES_ctx ctx;
    AES_init_ctx(&ctx, encryptionKey.data());
    AES_ctx_set_iv(&ctx, initializationVector.data());
    AES_CTR_xcrypt_buffer(&ctx, msin.data(), msin.length());
    uint8_t suciHMAC[HMAC_SHA256_DIGEST_SIZE];
    hmac_sha256(suciHMAC, msin.data(), msin.length(), macKey.data(), HMAC_SHA256_DIGEST_SIZE);
    OctetString out;
    out.append(uePublicKey);
    out.append(msin);
    out.append(OctetString::FromArray(suciHMAC, 8));
    return out.toHexString();
}

static OctetString urandom(size_t n)
{
    std::ifstream f("/dev/urandom", std::ios::binary);
    std::string s(n, '\0');
    f.read(&s[0], n);
    return OctetString::FromArray(reinterpret_cast<const uint8_t *>(s.data()), n);
}

int main(int argc, char **argv)
{
    if (argc < 7)
    {
        std::cerr << "usage: harness <msin> <hnPubA> <hnPubB> <vecEphA> <vecEphB> <count>\n";
        return 2;
    }
    std::string msin = argv[1];
    OctetString pubA = OctetString::FromHex(argv[2]), pubB = OctetString::FromHex(argv[3]);
    OctetString ephA = OctetString::FromHex(argv[4]), ephB = OctetString::FromHex(argv[5]);
    int count = std::stoi(argv[6]);
    std::cout << "A vector " << profileA(msin, pubA, &ephA) << "\n";
    OctetString msinBcd;
    nas::EncodeBcdString(msinBcd, msin, ~0, false, 0);
    std::cout << "B vector " << eciesProfileB(msinBcd, pubB, ephB) << "\n";
    for (int i = 0; i < count; i++)
    {
        std::cout << "A random " << profileA(msin, pubA, nullptr) << "\n";
        OctetString k;
        do
            k = urandom(32);
        while (!isValidProfileBPrivateKey(k));
        std::cout << "B random " << eciesProfileB(msinBcd, pubB, k) << "\n";
    }
    return 0;
}
