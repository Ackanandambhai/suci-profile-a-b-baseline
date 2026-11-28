# Network Integration: UERANSIM and Open5GS

## 1. Status

| Item | Status |
|---|---|
| Source inspection of SUCI support (both projects, recorded commits) | completed |
| UERANSIM SUCI code reproduces TS 33.501 C.4.3.1 and C.4.4.1 outputs | verified (`results/validation/ueransim_interop.json`) |
| 1,000 fresh UERANSIM SUCIs per profile de-concealed by this SIDF | verified, 2,000 / 2,000 |
| Open5GS key-file format compatibility of generated keys | verified (`tests/test_keys.py`) |
| Laboratory build on the measurement laptop | completed (UERANSIM v3.3.0, Open5GS v2.8.0-475-g00c0b10, MongoDB 9.0.8; `environment/lab_versions.json`) |
| End-to-end registration with captures (both profiles) | completed: 30 + 30 registrations, 60/60 successful, 60/60 SUCIs cross-checked |

The experiments were executed on the measurement laptop with a laboratory
built inside the project directory. The results are reported in
`results_and_discussion.md` §9; the procedure is described in §5 below.
(The development environment used for the implementation lacks kernel SCTP
support, which is why the network phase was run on the laptop.)

## 2. Native support in the inspected revisions

### UERANSIM (commit `4f45e18f80b0684f7d6e29f1fea0f579e9243d68`, v3.3.0-60)

- Configuration fields: `protectionScheme` (0, 1, 2), `homeNetworkPublicKey`
  (64 hex characters for Profile A; 66 compressed or 130 uncompressed for
  Profile B), `homeNetworkPublicKeyId`, `routingIndicator` (`src/ue.cpp`).
- Profile A: `NasMm::generateSUCIProfileA` (`src/ue/nas/mm/identity.cpp`),
  compact25519 X25519, crypt-ext X9.63 KDF, AES-CTR and HMAC-SHA-256.
- Profile B: `eciesProfileB` (`src/ue/nas/mm/ecies_profile_b.cpp`), micro-ecc
  secp256r1 with explicit point validation and compressed ephemeral key;
  ephemeral key from `/dev/urandom`.
- Profile B support is recent; older UERANSIM builds support Profile A only.
  `scripts/network/check_prerequisites.sh` detects this from the binary.
- Observation: the Profile A ephemeral key derives from a clock-seeded linear
  congruential generator (see `security_analysis.md` §4).

### Open5GS (commit `00c0b10a4d92a42666e024e412f59a5dc1532969`)

- SIDF in the UDM: `ogs_supi_from_suci` (`lib/sbi/conv.c`) parses the SUCI
  string, selects the key from `udm.hnet[]` by identifier, checks that the
  configured scheme matches, computes the shared secret (curve25519-donna or
  ECDH on secp256r1), derives keys (`ogs_kdf_ansi_x963`), verifies the tag and
  decrypts.
- Keys are configured in `udm.yaml`:

  ```yaml
  udm:
    hnet:
      - id: 1
        scheme: 1
        key: /etc/open5gs/hnet/curve25519-1.key
      - id: 2
        scheme: 2
        key: /etc/open5gs/hnet/secp256r1-2.key
  ```
- Key file formats: PKCS#8 "PRIVATE KEY" (X25519) and SEC 1 "EC PRIVATE KEY"
  of exactly 121 octets (secp256r1).
- Default NAS ciphering order `[NEA0, NEA1, NEA2]`, so NAS messages after the
  security mode procedure remain readable in captures.
- SUCI cryptography in Open5GS does not use OpenSSL: X25519 is computed with
  `lib/crypt/curve25519-donna.c` and P-256 ECDH with the portable
  `lib/crypt/ecc.c`.

## 3. Message flow

```text
UE (UERANSIM nr-ue)        gNB (nr-gnb)          AMF               AUSF              UDM/SIDF
 | conceal SUPI -> SUCI      |                     |                  |                  |
 |-- RRC: Registration Request (SUCI) -->           |                  |                  |
 |                           |-- NGAP InitialUEMessage (NAS) -->      |                  |
 |                           |                     |-- Nausf_UEAuthentication_Authenticate (SUCI) -->
 |                           |                     |                  |-- Nudm_UEAU_Get (SUCI) -->
 |                           |                     |                  |                  | SIDF: de-conceal
 |                           |                     |                  |<-- AV + SUPI ----|
 |                           |                     |<-- 5G AV --------|                  |
 |<-- Authentication Request (RAND, AUTN) ----------|                  |                  |
 |-- Authentication Response (RES*) --------------->|-- confirm ------>|                  |
 |                           |                     |<-- result, SUPI--|                  |
 |<-- Security Mode Command / Complete ------------>|                  |                  |
 |<-- Registration Accept (5G-GUTI) ----------------|                  |                  |
 |-- Registration Complete ------------------------>|                  |                  |
```

The SUCI is visible on the air interface and on N2 only in the initial
Registration Request (plain NAS). The SUPI is returned to the AUSF and AMF
after successful authentication.

## 4. SUCI inside the Registration Request

| Octets | Field | Profile A | Profile B |
|---|---|---|---|
| 1 | Extended protocol discriminator (0x7E) | 1 | 1 |
| 1 | Security header type / spare | 1 | 1 |
| 1 | Message type (0x41) | 1 | 1 |
| 1 | ngKSI + 5GS registration type | 1 | 1 |
| 2 | 5GS mobile identity length | 2 | 2 |
| 1 | SUPI format (IMSI) + type of identity (SUCI) | 1 | 1 |
| 3 | MCC, MNC (BCD) | 3 | 3 |
| 2 | Routing indicator (BCD) | 2 | 2 |
| 1 | Protection scheme identifier | 1 | 1 |
| 1 | Home-network public key identifier | 1 | 1 |
| n | Scheme output | 45 | 46 |
| | **5GS mobile identity IE** | **55** | **56** |
| | **Minimum Registration Request (mandatory IEs only)** | **59** | **60** |
| | **Captured Registration Request (UERANSIM, with UE security capability IE)** | **65** | **66** |

The captured 5GS mobile identity IEs were 55 (A) and 56 (B) octets in all 60
trials, matching the table.

## 5. Procedure on the laboratory host

The laboratory can be built inside the project directory on the measurement
laptop (`scripts/network/install_lab.sh`): UERANSIM and Open5GS are compiled
from the pinned commits (Open5GS installed with the meson prefix
`packages/open5gs`), MongoDB Community Server is unpacked into
`packages/mongodb`, and the subscriber is written with pymongo. Only the
compiler/library packages, tshark and the SCTP kernel module require `sudo`;
the script lists them and asks before installing. The laboratory runs without
root: MongoDB, the Open5GS functions needed for registration (NRF, SCP, AUSF,
UDM, UDR, PCF, NSSF, BSF, AMF) and the UERANSIM gNB. SMF and UPF are not
started because the experiments measure registration, not PDU sessions.

```bash
cd "$HOME/5gsuci"
bash scripts/run_all.sh network-install       # build lab (asks before apt/sudo)
bash scripts/run_all.sh lab-start             # MongoDB, Open5GS NFs, gNB (NG Setup check)
bash scripts/run_all.sh network-subscriber    # synthetic subscriber imsi-999700000000001
bash scripts/run_all.sh network-provision     # project HN keys -> Open5GS UDM, UE configs
TRIALS=30 bash scripts/run_all.sh network-run # alternating A/B registrations, one capture each
bash scripts/run_all.sh network-analyze       # tables, figure, SUCI cross-check
bash scripts/run_all.sh lab-stop
```

For an existing system-wide Open5GS installation (`/etc/open5gs`), the same
`network-provision` stage backs up and replaces the key files after
confirmation and restarts `open5gs-udmd` with systemd.

`network-analyze` extracts every NGAP NAS-PDU with tshark, decodes the SUCI
from the initial Registration Request with this project's parser, de-conceals
it with the locally stored copy of the same home-network keys (a second,
independent SIDF), and computes:

- NAS Registration Request size and SUCI IE size (octets);
- registration latency from the Registration Request to the Registration
  Complete (or InitialContextSetupRequest if NAS is ciphered);
- registration and authentication success rates;
- the success rate of the cross-check de-concealment.

Results go to `results/raw/network/registration_trials.csv`,
`results/tables/network/registration_summary.csv` and
`results/figures/network/fig_network_registration_latency.*`.

## 6. Interpretation constraints

- UERANSIM simulates the radio link over UDP; registration latency measured
  here reflects processing and loopback signalling, not air-interface timing.
- Registration latency is dominated by SBI round trips, authentication-vector
  generation, database access and, for the Registration Complete, a UE-side
  delay of about 200 ms in UERANSIM. The measured SIDF-related difference
  (+0.83 ms for Profile B) reflects Open5GS's own ECC implementation, not the
  OpenSSL-based Python implementation.
- Python microbenchmark results must not be presented as native 5G
  implementation performance.
