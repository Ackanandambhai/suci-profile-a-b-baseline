"""Analysis of NGAP/NAS captures from UERANSIM + Open5GS registration experiments.

For every capture file (one per profile and trial, see scripts/network/run_registration_experiment.sh):
  * extract NGAP NAS-PDUs with tshark (fields frame.time_epoch, ngap.RAN_UE_NGAP_ID, ngap.NAS_PDU);
  * locate the initial Registration Request, decode the SUCI with this project's
    parser, and record NAS PDU size, 5GS mobile identity IE size and scheme-output size;
  * optionally de-conceal the captured SUCI with this project's SIDF using the same
    home-network private keys provisioned in Open5GS (cross-implementation check);
  * derive registration latency = t(Registration Complete) - t(Registration Request)
    and authentication success (Authentication Response observed, no reject).

Latency extraction requires the inner 5GMM message type to be readable, i.e. the
null ciphering algorithm (NEA0) for NAS. If NAS is ciphered the script falls back
to NGAP procedure codes (InitialContextSetupRequest carries Registration Accept).
No values are imputed: unreadable or incomplete trials are reported as such.
"""
from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from suci5g import HomeNetworkKeyStore, Sidf  # noqa: E402
from suci5g.errors import SuciError  # noqa: E402
from suci5g.keys import load_private_from_pem  # noqa: E402
from suci5g.nas import inspect_5gmm, suci_from_registration_request  # noqa: E402

FIELDS = ["frame.number", "frame.time_epoch", "ngap.procedureCode", "ngap.RAN_UE_NGAP_ID", "ngap.NAS_PDU", "frame.len"]
# Field names differ between Wireshark releases; the first candidate known to
# the installed tshark is used for each logical field.
CANDIDATES = {
    "frame.number": ["frame.number"],
    "frame.time_epoch": ["frame.time_epoch", "frame.time_utc_epoch"],
    "ngap.procedureCode": ["ngap.procedureCode", "ngap.procedure_code"],
    "ngap.RAN_UE_NGAP_ID": ["ngap.RAN_UE_NGAP_ID", "ngap.ran_ue_ngap_id"],
    "ngap.NAS_PDU": ["ngap.NAS_PDU", "ngap.nas_pdu", "nas-5gs.pdu"],
    "frame.len": ["frame.len"],
}
_RESOLVED: dict | None = None


def resolve_fields() -> dict:
    global _RESOLVED
    if _RESOLVED is None:
        known = set()
        out = subprocess.run(["tshark", "-G", "fields"], capture_output=True, text=True).stdout
        for line in out.splitlines():
            parts = line.split("\t")
            if len(parts) > 2 and parts[0] == "F":
                known.add(parts[2])
        _RESOLVED = {}
        for logical, cands in CANDIDATES.items():
            hit = next((c for c in cands if c in known), None)
            if hit is None:
                hit = next((k for k in known if k.lower() == logical.lower()), None)
            _RESOLVED[logical] = hit
        missing = [k for k, v in _RESOLVED.items() if v is None and k in ("ngap.NAS_PDU", "frame.time_epoch")]
        if missing:
            raise SystemExit(f"installed tshark lacks required fields: {missing}")
    return _RESOLVED


def tshark_rows(pcap: Path) -> list[dict]:
    fmap = resolve_fields()
    use = [f for f in FIELDS if fmap.get(f)]
    # The capture is opened here and streamed to tshark on stdin: on systems
    # where tshark runs under an AppArmor profile it may not be allowed to open
    # files in the project directory itself.
    cmd = ["tshark", "-r", "-", "-Y", "ngap", "-T", "fields", "-E", "separator=\t", "-E", "occurrence=a",
           "-E", "aggregator=,"] + sum([["-e", fmap[f]] for f in use], [])
    with open(pcap, "rb") as fh:
        res = subprocess.run(cmd, stdin=fh, capture_output=True, text=True)
    if res.returncode != 0:
        raise SystemExit(f"tshark failed on {pcap.name} (exit {res.returncode}): {res.stderr.strip()[-400:]}")
    out = res.stdout
    rows = []
    for line in out.splitlines():
        parts = line.split("\t")
        parts += [""] * (len(use) - len(parts))
        rec = {f: "" for f in FIELDS}
        rec.update(dict(zip(use, parts)))
        for pdu_hex in filter(None, rec["ngap.NAS_PDU"].replace(":", "").split(",")):
            rows.append({"t": float(rec["frame.time_epoch"]), "frame": int(rec["frame.number"]),
                         "proc": rec["ngap.procedureCode"].split(",")[0], "ran_ue_id": rec["ngap.RAN_UE_NGAP_ID"].split(",")[0],
                         "frame_len": int(rec["frame.len"] or 0), "pdu": bytes.fromhex(pdu_hex)})
    return rows


def analyse(pcap: Path, profile: str, trial: str, sidf: Sidf | None) -> dict:
    rows = tshark_rows(pcap)
    res = {"capture": pcap.name, "profile": profile, "trial": trial, "registration_request_seen": False}
    t_req = t_done = t_auth = t_accept = None
    auth_resp = auth_rej = reg_rej = False
    for r in rows:
        try:
            info = inspect_5gmm(r["pdu"])
        except SuciError:
            continue
        name = info.name
        if name == "registration_request" and t_req is None:
            t_req = r["t"]
            res["registration_request_seen"] = True
            try:
                rr = suci_from_registration_request(r["pdu"])
                res.update({
                    "nas_registration_request_octets": rr.nas_pdu_len,
                    "suci_ie_octets": rr.mobile_identity_ie_len,
                    "scheme_output_octets": len(rr.suci.scheme_output),
                    "protection_scheme_id": rr.suci.protection_scheme_id,
                    "hn_public_key_id": rr.suci.hn_public_key_id,
                    "ngap_initial_ue_frame_octets": r["frame_len"],
                    "suci": rr.suci.to_string(),
                })
                if sidf is not None:
                    try:
                        res["cross_check_supi"] = str(sidf.deconceal(rr.suci))
                        res["cross_check_ok"] = True
                    except SuciError as e:
                        res["cross_check_ok"] = False
                        res["cross_check_reason"] = getattr(e, "reason", str(e))
            except SuciError as e:
                res["suci_parse_error"] = str(e)
        elif name == "authentication_request" and t_auth is None:
            t_auth = r["t"]
        elif name == "registration_accept" and t_accept is None:
            t_accept = r["t"]
        elif name == "authentication_response":
            auth_resp = True
        elif name == "authentication_reject":
            auth_rej = True
        elif name == "registration_reject":
            reg_rej = True
        elif name == "registration_complete" and t_done is None:
            t_done = r["t"]
    if t_done is None:  # ciphered NAS fallback: InitialContextSetupRequest (procedure code 14)
        ics = [r["t"] for r in rows if r["proc"] == "14"]
        if ics and t_req is not None:
            res["latency_endpoint"] = "initial_context_setup_request"
            t_done = ics[0]
    else:
        res["latency_endpoint"] = "registration_complete"
    res["authentication_success"] = bool(auth_resp and not auth_rej)
    res["registration_success"] = bool(t_done is not None and not reg_rej)
    ms = lambda a, b: (b - a) * 1e3 if (a is not None and b is not None) else None  # noqa: E731
    # Request -> Authentication Request: AMF -> AUSF -> UDM/SIDF (SUCI de-concealment) -> AV generation
    res["req_to_auth_request_ms"] = ms(t_req, t_auth)
    # Request -> Registration Accept: core-network processing of the whole procedure
    res["req_to_registration_accept_ms"] = ms(t_req, t_accept)
    # Request -> Registration Complete (or fallback endpoint): includes UE-side delays of the simulator
    res["registration_latency_ms"] = ms(t_req, t_done)
    return res


def compare_profiles(df: pd.DataFrame) -> pd.DataFrame:
    """Per-metric comparison of Profile B against Profile A (trials are independent registrations)."""
    from scipy import stats

    rows = []
    for m in ("req_to_auth_request_ms", "req_to_registration_accept_ms", "registration_latency_ms"):
        if m not in df:
            continue
        a = df[df.profile == "A"][m].dropna().to_numpy(dtype=float)
        b = df[df.profile == "B"][m].dropna().to_numpy(dtype=float)
        if len(a) < 2 or len(b) < 2:
            continue
        ci = lambda x: stats.t.ppf(0.975, len(x) - 1) * x.std(ddof=1) / np.sqrt(len(x))  # noqa: E731
        w = stats.ttest_ind(b, a, equal_var=False)
        u = stats.mannwhitneyu(b, a, alternative="two-sided")
        rows.append({
            "metric": m, "n_A": len(a), "n_B": len(b),
            "mean_A_ms": a.mean(), "ci95_A_ms": ci(a), "median_A_ms": np.median(a), "sd_A_ms": a.std(ddof=1),
            "mean_B_ms": b.mean(), "ci95_B_ms": ci(b), "median_B_ms": np.median(b), "sd_B_ms": b.std(ddof=1),
            "diff_median_ms": np.median(b) - np.median(a),
            "pct_diff_median_B_vs_A": (np.median(b) / np.median(a) - 1) * 100,
            "welch_t": w.statistic, "welch_p": w.pvalue, "mannwhitney_p": u.pvalue,
            "cliffs_delta": 2 * u.statistic / (len(a) * len(b)) - 1,
        })
    return pd.DataFrame(rows)


def load_sidf(keys_dir: Path) -> Sidf | None:
    ks = HomeNetworkKeyStore()
    n = 0
    for sid, pattern in ((1, "curve25519-*.key"), (2, "secp256r1-*.key")):
        for f in sorted(keys_dir.glob(f"**/{pattern}")):
            key_id = int(f.stem.split("-")[-1])
            ks.add(key_id, sid, load_private_from_pem(sid, f.read_bytes()))
            n += 1
    return Sidf(ks) if n else None


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--captures", type=Path, default=ROOT / "captures")
    ap.add_argument("--keys", type=Path, default=ROOT / "keys")
    ap.add_argument("--out", type=Path, default=ROOT / "results")
    args = ap.parse_args(argv)
    if shutil.which("tshark") is None:
        print("tshark not found; install Wireshark/tshark to analyse captures", file=sys.stderr)
        return 2
    sidf = load_sidf(args.keys)
    pcaps = sorted(args.captures.glob("profile_*/trial_*.pcap*"))
    if not pcaps:
        print(f"no captures under {args.captures}/profile_*/", file=sys.stderr)
        return 1
    rows = [analyse(p, p.parent.name.split("_")[1].upper(), p.stem, sidf) for p in pcaps]
    df = pd.DataFrame(rows)
    (args.out / "raw" / "network").mkdir(parents=True, exist_ok=True)
    df.to_csv(args.out / "raw" / "network" / "registration_trials.csv", index=False)
    summ = df.groupby("profile").agg(
        trials=("capture", "count"),
        registration_success_rate=("registration_success", "mean"),
        authentication_success_rate=("authentication_success", "mean"),
        req_to_auth_request_ms_median=("req_to_auth_request_ms", "median"),
        req_to_auth_request_ms_p95=("req_to_auth_request_ms", lambda s: s.quantile(0.95)),
        req_to_registration_accept_ms_median=("req_to_registration_accept_ms", "median"),
        req_to_registration_accept_ms_p95=("req_to_registration_accept_ms", lambda s: s.quantile(0.95)),
        latency_ms_mean=("registration_latency_ms", "mean"),
        latency_ms_median=("registration_latency_ms", "median"),
        latency_ms_sd=("registration_latency_ms", "std"),
        latency_ms_p95=("registration_latency_ms", lambda s: s.quantile(0.95)),
        nas_registration_request_octets=("nas_registration_request_octets", "median"),
        suci_ie_octets=("suci_ie_octets", "median"),
        scheme_output_octets=("scheme_output_octets", "median"),
    ).reset_index()
    if "cross_check_ok" in df:
        cc = df.groupby("profile")["cross_check_ok"].agg(lambda x: x.astype(float).mean())
        summ["cross_check_success_rate"] = summ["profile"].map(cc)
    else:
        summ["cross_check_success_rate"] = "not run (no keys)"
    (args.out / "tables" / "network").mkdir(parents=True, exist_ok=True)
    summ.to_csv(args.out / "tables" / "network" / "registration_summary.csv", index=False)
    print(summ.to_string(index=False))
    comp = compare_profiles(df)
    comp.to_csv(args.out / "tables" / "network" / "registration_comparison.csv", index=False)
    print(comp.round(4).to_string(index=False))
    _figure(df, args.out / "figures" / "network")
    return 0


def _figure(df: pd.DataFrame, out: Path) -> None:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    out.mkdir(parents=True, exist_ok=True)
    colors = {"A": "#257de0", "B": "#f47230"}
    metrics = [("req_to_auth_request_ms", "Registration Request \u2192 Authentication Request\n(AMF\u2192AUSF\u2192UDM/SIDF)"),
               ("req_to_registration_accept_ms", "Registration Request \u2192 Registration Accept"),
               ("registration_latency_ms", "Registration Request \u2192 Registration Complete")]
    metrics = [(m, t) for m, t in metrics if m in df and df[m].notna().any()]
    if not metrics:
        return
    fig, axes = plt.subplots(1, len(metrics), figsize=(4.0 * len(metrics), 3.4))
    axes = np.atleast_1d(axes)
    for ax, (m, title) in zip(axes, metrics):
        d = df.dropna(subset=[m])
        profs = [p for p in ("A", "B") if p in set(d.profile)]
        bp = ax.boxplot([d[d.profile == p][m] for p in profs], tick_labels=[f"Profile {p}" for p in profs],
                        patch_artist=True, widths=0.5, medianprops={"color": "#1f1f1f"})
        for patch, p in zip(bp["boxes"], profs):
            patch.set_facecolor(colors[p]); patch.set_hatch("///" if p == "B" else ""); patch.set_edgecolor("white")
        ax.set_ylabel("Latency (ms)"); ax.set_title(title, loc="left", fontsize=9)
        ax.spines[["top", "right"]].set_visible(False); ax.grid(axis="y", color="#e4e4e4", linewidth=0.6)
    fig.suptitle(f"UERANSIM/Open5GS registration, n = {len(df) // max(1, df.profile.nunique())} trials per profile",
                 x=0.01, ha="left", fontsize=10)
    fig.tight_layout()
    for ext in ("png", "pdf", "svg"):
        fig.savefig(out / f"fig_network_registration_latency.{ext}", dpi=300 if ext == "png" else None, bbox_inches="tight")
    plt.close(fig)


if __name__ == "__main__":
    raise SystemExit(main())
