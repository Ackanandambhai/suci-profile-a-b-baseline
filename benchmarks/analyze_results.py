"""Statistical analysis, tables and publication figures for SUCI benchmarks.

Statistical treatment
  * Descriptive statistics are computed on the pooled per-iteration samples
    (runs x iterations): mean, median, SD, variance, min, max, P95, P99, IQR.
  * Iterations within a run are not independent experimental units. Inferential
    statistics therefore use the run as the unit: the 95 % confidence interval of
    the mean latency is a Student-t interval over the per-run means (df = runs-1),
    and the A-versus-B comparison uses Welch's t-test on per-run means with
    Hedges' g as the effect size.
  * As a distribution-level complement, the Mann-Whitney U test and Cliff's delta
    (delta = 2U / (n1 n2) - 1) are reported on the pooled samples; their p-values
    overstate confidence because pooled iterations are not independent.
  * Percentage differences are (B - A) / A x 100 on medians.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
from scipy import stats  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from suci5g import Suci, get_scheme, parse_imsi_supi  # noqa: E402

COLORS = {"A": "#257de0", "B": "#f47230"}  # validated categorical slots 1-2 (light surface)
HATCH = {"A": "", "B": "///"}
LABEL = {"A": "Profile A (X25519)", "B": "Profile B (secp256r1)"}
TEXT, MUTED, GRID = "#1f1f1f", "#5c5c5c", "#e4e4e4"

plt.rcParams.update({
    "font.family": "DejaVu Sans", "font.size": 9, "axes.titlesize": 10, "axes.labelsize": 9,
    "axes.edgecolor": MUTED, "axes.labelcolor": TEXT, "xtick.color": MUTED, "ytick.color": MUTED,
    "axes.spines.top": False, "axes.spines.right": False, "axes.grid": True, "grid.color": GRID,
    "grid.linewidth": 0.6, "axes.axisbelow": True, "legend.frameon": False, "figure.dpi": 100,
    "svg.fonttype": "none", "pdf.fonttype": 42,
})


def describe(x: np.ndarray) -> dict:
    q1, q3 = np.percentile(x, [25, 75])
    return {
        "n": int(x.size), "mean": float(x.mean()), "median": float(np.median(x)), "sd": float(x.std(ddof=1)),
        "variance": float(x.var(ddof=1)), "min": float(x.min()), "max": float(x.max()),
        "p95": float(np.percentile(x, 95)), "p99": float(np.percentile(x, 99)), "iqr": float(q3 - q1),
    }


def run_ci(run_means: np.ndarray) -> tuple[float, float]:
    k = run_means.size
    if k < 2:
        return float("nan"), float("nan")
    m, se = run_means.mean(), run_means.std(ddof=1) / np.sqrt(k)
    h = stats.t.ppf(0.975, k - 1) * se
    return float(m - h), float(m + h)


def hedges_g(a: np.ndarray, b: np.ndarray) -> float:
    na, nb = a.size, b.size
    sp = np.sqrt(((na - 1) * a.var(ddof=1) + (nb - 1) * b.var(ddof=1)) / (na + nb - 2))
    if sp == 0:
        return float("nan")
    return float((b.mean() - a.mean()) / sp * (1 - 3 / (4 * (na + nb) - 9)))


def summarise(df: pd.DataFrame, key: str) -> pd.DataFrame:
    """df has columns run, profile, <key>, us."""
    rows = []
    for (op, prof), g in df.groupby([key, "profile"], sort=False):
        d = describe(g["us"].to_numpy())
        rm = g.groupby("run")["us"].mean().to_numpy()
        lo, hi = run_ci(rm)
        rows.append({key: op, "profile": prof, **d, "ci95_mean_low": lo, "ci95_mean_high": hi,
                     "runs": rm.size, "run_mean_sd": float(rm.std(ddof=1)) if rm.size > 1 else float("nan")})
    return pd.DataFrame(rows)


def compare(df: pd.DataFrame, key: str) -> pd.DataFrame:
    rows = []
    for op, g in df.groupby(key, sort=False):
        a, b = g[g.profile == "A"], g[g.profile == "B"]
        if a.empty or b.empty:
            continue
        am, bm = a.groupby("run")["us"].mean().to_numpy(), b.groupby("run")["us"].mean().to_numpy()
        ua, ub = a["us"].to_numpy(), b["us"].to_numpy()
        welch = stats.ttest_ind(bm, am, equal_var=False) if am.size > 1 else None
        mw = stats.mannwhitneyu(ub, ua, alternative="two-sided")
        rows.append({
            key: op, "median_A_us": float(np.median(ua)), "median_B_us": float(np.median(ub)),
            "pct_diff_median_B_vs_A": float((np.median(ub) - np.median(ua)) / np.median(ua) * 100),
            "mean_A_us": float(ua.mean()), "mean_B_us": float(ub.mean()),
            "pct_diff_mean_B_vs_A": float((ub.mean() - ua.mean()) / ua.mean() * 100),
            "welch_t_run_means": float(welch.statistic) if welch else float("nan"),
            "welch_p_run_means": float(welch.pvalue) if welch else float("nan"),
            "hedges_g_run_means": hedges_g(am, bm) if am.size > 1 else float("nan"),
            "mannwhitney_u_pooled": float(mw.statistic), "mannwhitney_p_pooled": float(mw.pvalue),
            "cliffs_delta_pooled": float(2 * mw.statistic / (ua.size * ub.size) - 1),
        })
    return pd.DataFrame(rows)


def save(fig, out: Path, name: str) -> None:
    for ext in ("png", "pdf", "svg"):
        fig.savefig(out / f"{name}.{ext}", dpi=300 if ext == "png" else None, bbox_inches="tight")
    plt.close(fig)


def bar_ci(ax, labels, summ, key, title, unit="Latency (µs)"):
    x = np.arange(len(labels))
    w = 0.38
    for i, prof in enumerate(("A", "B")):
        sub = summ[summ.profile == prof].set_index(key).reindex(labels)
        means = sub["mean"].to_numpy()
        err = np.vstack([means - sub["ci95_mean_low"].to_numpy(), sub["ci95_mean_high"].to_numpy() - means])
        bars = ax.bar(x + (i - 0.5) * (w + 0.02), means, w, color=COLORS[prof], hatch=HATCH[prof],
                      edgecolor="white", linewidth=0.8, label=LABEL[prof], yerr=err,
                      error_kw={"ecolor": TEXT, "elinewidth": 0.9, "capsize": 2.5})
        tops = np.nan_to_num(sub["ci95_mean_high"].to_numpy(), nan=0.0)
        for r, v, top in zip(bars, means, tops):
            ax.annotate(f"{v:.1f}", (r.get_x() + r.get_width() / 2, max(v, top)), xytext=(0, 3), textcoords="offset points",
                        ha="center", va="bottom", fontsize=7, color=TEXT)
    ax.set_xticks(x, [l.replace("_", "\n", 1) for l in labels])
    ax.set_ylabel(unit)
    ax.set_title(title, loc="left", color=TEXT)
    ax.legend(loc="upper left", ncols=2)
    ax.margins(y=0.32)


def make_figures(e2e, ph, kg, thr, res, sizes, out: Path, note: str) -> list[str]:
    out.mkdir(parents=True, exist_ok=True)
    made = []

    def foot(fig):
        fig.text(0.0, -0.08, note, fontsize=6.5, color=MUTED, ha="left", va="top")

    s_e2e = summarise(e2e, "operation")
    for op, name, title in (("conceal_total", "fig_concealment_latency", "SUCI concealment latency (UE side)"),
                            ("deconceal_total", "fig_deconcealment_latency", "SUCI de-concealment latency (SIDF side)")):
        fig, ax = plt.subplots(figsize=(4.2, 3.2))
        bar_ci(ax, [op], s_e2e, "operation", title)
        ax.set_xticks([])
        ax.set_xlabel("Mean over all iterations; error bars: 95 % CI across independent runs")
        foot(fig); save(fig, out, name); made.append(name)

    s_ph = summarise(ph.assign(phase=ph.side + ":" + ph.phase), "phase")
    for side in ("conceal", "deconceal"):
        labs = [p for p in s_ph.phase.unique() if p.startswith(side + ":")]
        sub = s_ph[s_ph.phase.isin(labs)].copy()
        sub["phase"] = sub.phase.str.split(":").str[1]
        fig, ax = plt.subplots(figsize=(7.0, 3.4))
        bar_ci(ax, [l.split(":")[1] for l in labs], sub, "phase",
               f"Operation-wise execution time: {'concealment' if side == 'conceal' else 'de-concealment'}")
        foot(fig); save(fig, out, f"fig_operation_breakdown_{side}"); made.append(f"fig_operation_breakdown_{side}")

    # key generation
    s_kg = summarise(kg.assign(operation="hn_keygen"), "operation")
    fig, ax = plt.subplots(figsize=(4.2, 3.2))
    bar_ci(ax, ["hn_keygen"], s_kg, "operation", "Home-network key-pair generation")
    ax.set_xticks([]); foot(fig); save(fig, out, "fig_hn_keygen_latency"); made.append("fig_hn_keygen_latency")

    # throughput
    fig, ax = plt.subplots(figsize=(5.0, 3.2))
    x = np.arange(2)
    for i, prof in enumerate(("A", "B")):
        t = thr[thr.profile == prof]
        m = [t.conceal_ops_per_s.mean(), t.deconceal_ops_per_s.mean()]
        lo = [run_ci(t.conceal_ops_per_s.to_numpy()), run_ci(t.deconceal_ops_per_s.to_numpy())]
        err = np.array([[mm - l[0] for mm, l in zip(m, lo)], [l[1] - mm for mm, l in zip(m, lo)]])
        err = np.nan_to_num(err)
        bars = ax.bar(x + (i - 0.5) * 0.4, m, 0.38, color=COLORS[prof], hatch=HATCH[prof], edgecolor="white",
                      label=LABEL[prof], yerr=err, error_kw={"ecolor": TEXT, "elinewidth": 0.9, "capsize": 2.5})
        for r, v, e in zip(bars, m, err[1]):
            ax.annotate(f"{v:,.0f}", (r.get_x() + r.get_width() / 2, v + e), xytext=(0, 3),
                        textcoords="offset points", ha="center", fontsize=7, color=TEXT)
    ax.set_xticks(x, ["concealment", "de-concealment"]); ax.set_ylabel("Operations per second (single thread)")
    ax.set_title("Cryptographic throughput", loc="left", color=TEXT); ax.legend(loc="upper left", ncols=2)
    ax.margins(y=0.32); foot(fig); save(fig, out, "fig_throughput"); made.append("fig_throughput")

    # resources
    if res is not None and not res.empty:
        for col, ylabel, name, title in (
            ("cpu_utilisation", "CPU time / wall time", "fig_cpu_utilisation", "CPU utilisation per workload"),
            ("cpu_time_us_per_op", "CPU time per operation (µs)", "fig_cpu_time_per_op", "CPU time per operation"),
            ("peak_rss_mib", "Peak RSS of process (MiB)", "fig_memory_peak_rss", "Peak resident memory"),
            ("py_peak_kib", "Peak Python heap during workload (KiB)", "fig_memory_python_heap", "Peak Python heap allocation"),
        ):
            fig, ax = plt.subplots(figsize=(5.6, 3.2))
            wl = list(res.workload.unique()); x = np.arange(len(wl))
            for i, prof in enumerate(("A", "B")):
                g = res[res.profile == prof].groupby("workload")[col]
                m = g.mean().reindex(wl).to_numpy()
                ci = [run_ci(res[(res.profile == prof) & (res.workload == w)][col].to_numpy()) for w in wl]
                err = np.nan_to_num(np.array([[mm - c[0] for mm, c in zip(m, ci)], [c[1] - mm for mm, c in zip(m, ci)]]))
                bars = ax.bar(x + (i - 0.5) * 0.4, m, 0.38, color=COLORS[prof], hatch=HATCH[prof], edgecolor="white",
                              label=LABEL[prof], yerr=err, error_kw={"ecolor": TEXT, "elinewidth": 0.9, "capsize": 2.5})
                for r, v, e in zip(bars, m, err[1]):
                    ax.annotate(f"{v:.3g}", (r.get_x() + r.get_width() / 2, v + e), xytext=(0, 3),
                                textcoords="offset points", ha="center", fontsize=7, color=TEXT)
            ax.set_xticks(x, [w.replace("_", " ") for w in wl]); ax.set_ylabel(ylabel)
            ax.set_title(title, loc="left", color=TEXT); ax.legend(loc="upper left", ncols=2); ax.margins(y=0.32)
            foot(fig); save(fig, out, name); made.append(name)

    # sizes
    fig, ax = plt.subplots(figsize=(6.4, 3.2))
    items = ["ephemeral_public_key", "ciphertext", "mac_tag", "scheme_output", "nas_suci_ie"]
    x = np.arange(len(items))
    for i, prof in enumerate(("A", "B")):
        r = sizes[sizes.profile == prof].iloc[0]
        v = [r[k] for k in items]
        bars = ax.bar(x + (i - 0.5) * 0.4, v, 0.38, color=COLORS[prof], hatch=HATCH[prof], edgecolor="white", label=LABEL[prof])
        for b_, vv in zip(bars, v):
            ax.annotate(f"{vv}", (b_.get_x() + b_.get_width() / 2, vv), xytext=(0, 2), textcoords="offset points",
                        ha="center", fontsize=7, color=TEXT)
    ax.set_xticks(x, ["ephemeral\npublic key", "ciphertext", "MAC tag", "scheme\noutput", "5GS mobile\nidentity IE"])
    ax.set_ylabel("Size (octets)"); ax.set_title("Scheme-output and SUCI size (10-digit MSIN)", loc="left", color=TEXT)
    ax.legend(loc="upper left", ncols=2); ax.margins(y=0.32); save(fig, out, "fig_sizes"); made.append("fig_sizes")

    # box plots, distributions, CDFs
    for op, nice in (("conceal_total", "concealment"), ("deconceal_total", "de-concealment")):
        data = {p: e2e[(e2e.operation == op) & (e2e.profile == p)]["us"].to_numpy() for p in ("A", "B")}
        fig, ax = plt.subplots(figsize=(4.6, 3.2))
        bp = ax.boxplot([data["A"], data["B"]], tick_labels=[LABEL["A"], LABEL["B"]], widths=0.5, patch_artist=True,
                        showfliers=False, medianprops={"color": TEXT, "linewidth": 1.2})
        for patch, p in zip(bp["boxes"], ("A", "B")):
            patch.set_facecolor(COLORS[p]); patch.set_alpha(0.85); patch.set_hatch(HATCH[p]); patch.set_edgecolor("white")
        ax.set_ylabel("Latency (µs)"); ax.set_title(f"{nice.capitalize()} latency (whiskers 1.5 IQR, outliers hidden)", loc="left", color=TEXT)
        foot(fig); save(fig, out, f"fig_boxplot_{op}"); made.append(f"fig_boxplot_{op}")

        hi = max(np.percentile(data["A"], 99.5), np.percentile(data["B"], 99.5))
        lo = min(data["A"].min(), data["B"].min())
        bins = np.linspace(lo, hi, 120)
        fig, ax = plt.subplots(figsize=(5.6, 3.2))
        for p in ("A", "B"):
            ax.hist(data[p], bins=bins, histtype="step", linewidth=1.6, color=COLORS[p], label=LABEL[p], density=True)
        ax.set_xlabel("Latency (µs), truncated at P99.5"); ax.set_ylabel("Density")
        ax.set_title(f"{nice.capitalize()} latency distribution", loc="left", color=TEXT); ax.legend()
        foot(fig); save(fig, out, f"fig_distribution_{op}"); made.append(f"fig_distribution_{op}")

        fig, ax = plt.subplots(figsize=(5.6, 3.2))
        for p, ls in (("A", "-"), ("B", "--")):
            xs = np.sort(data[p]); ys = np.arange(1, xs.size + 1) / xs.size
            ax.plot(xs, ys, ls, color=COLORS[p], linewidth=2, label=LABEL[p])
        ax.set_xlim(lo, hi); ax.set_xlabel("Latency (µs), truncated at P99.5"); ax.set_ylabel("Cumulative probability")
        ax.set_title(f"{nice.capitalize()} latency CDF", loc="left", color=TEXT); ax.legend(loc="lower right")
        foot(fig); save(fig, out, f"fig_cdf_{op}"); made.append(f"fig_cdf_{op}")

    # per-run CI plot
    fig, axes = plt.subplots(1, 2, figsize=(7.2, 3.2), sharey=False)
    for ax, (op, nice) in zip(axes, (("conceal_total", "Concealment"), ("deconceal_total", "De-concealment"))):
        for j, p in enumerate(("A", "B")):
            g = e2e[(e2e.operation == op) & (e2e.profile == p)].groupby("run")["us"].mean()
            ax.plot(np.full(g.size, j) + np.linspace(-0.08, 0.08, g.size), g.to_numpy(), "o", color=COLORS[p],
                    markersize=5, markeredgecolor="white", markeredgewidth=0.8)
            lo_, hi_ = run_ci(g.to_numpy())
            ax.errorbar(j + 0.22, g.mean(), yerr=[[g.mean() - lo_], [hi_ - g.mean()]], fmt="s", color=TEXT, capsize=3, markersize=4)
        ax.set_xticks([0, 1], ["Profile A", "Profile B"]); ax.set_title(nice, loc="left", color=TEXT)
        ax.set_ylabel("Run mean latency (µs)"); ax.set_xlim(-0.5, 1.5)
    fig.suptitle("Per-run means (dots) and 95 % CI across runs (black)", x=0.01, ha="left", fontsize=9, color=TEXT)
    fig.tight_layout(); foot(fig); save(fig, out, "fig_confidence_intervals"); made.append("fig_confidence_intervals")
    return made


def size_table() -> pd.DataFrame:
    supi = parse_imsi_supi("imsi-999700000000001", 2)
    rows = []
    for prof, sid in (("A", 1), ("B", 2)):
        s = get_scheme(sid)
        priv, pubb = s.generate_hn_keypair()
        out = s.conceal(supi.scheme_input(), s.load_hn_public_key(pubb))
        suci = Suci(supi.mcc, supi.mnc, "0000", sid, sid, out)
        nas_c, nas_ie = suci.to_nas_contents(), suci.to_nas_ie()
        rows.append({
            "profile": prof, "hn_private_key": s.sizes.hn_private_key, "hn_public_key": len(pubb),
            "ephemeral_public_key": s.sizes.ephemeral_public_key, "plaintext_bcd_msin": len(supi.scheme_input()),
            "ciphertext": len(out) - s.sizes.ephemeral_public_key - 8, "mac_tag": 8, "scheme_output": len(out),
            "nas_suci_contents": len(nas_c), "nas_suci_ie": len(nas_ie),
            "suci_string_chars": len(suci.to_string()),
            "overhead_vs_plain_msin": len(out) - len(supi.scheme_input()),
        })
    return pd.DataFrame(rows)


def to_markdown(df: pd.DataFrame, floatfmt=".3f") -> str:
    cols = list(df.columns)
    lines = ["| " + " | ".join(cols) + " |", "|" + "|".join("---" for _ in cols) + "|"]
    for _, r in df.iterrows():
        cells = []
        for c in cols:
            v = r[c]
            cells.append(format(v, floatfmt) if isinstance(v, (float, np.floating)) else str(v))
        lines.append("| " + " | ".join(cells) + " |")
    return "\n".join(lines)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--label", default="final")
    args = ap.parse_args(argv)
    raw = ROOT / "results" / "raw" / args.label
    proc = ROOT / "results" / "processed" / args.label
    tabs = ROOT / "results" / "tables" / args.label
    figs = ROOT / "results" / "figures" / args.label
    for d in (proc, tabs, figs):
        d.mkdir(parents=True, exist_ok=True)
    meta = json.loads((raw / "metadata.json").read_text())

    e2e = pd.read_csv(raw / "latency_end_to_end.csv.gz").assign(us=lambda d: d.ns / 1e3)
    ph = pd.read_csv(raw / "latency_phases.csv.gz").assign(us=lambda d: d.ns / 1e3)
    kg = pd.read_csv(raw / "hn_keygen.csv.gz").assign(us=lambda d: d.ns / 1e3)
    thr = pd.read_csv(raw / "throughput.csv")
    res = pd.read_csv(raw / "resources.csv") if (raw / "resources.csv").exists() else None
    if res is not None:
        res["cpu_time_us_per_op"] = res.cpu_time_s / res.iterations * 1e6
        res["peak_rss_mib"] = res.peak_rss_kib / 1024

    sizes = size_table()
    phl = ph.assign(phase=ph.side + ":" + ph.phase)
    out_tables = {
        "summary_end_to_end": summarise(e2e, "operation"),
        "summary_phases": summarise(phl, "phase"),
        "summary_hn_keygen": summarise(kg.assign(operation="hn_keygen"), "operation"),
        "comparison_end_to_end": compare(e2e, "operation"),
        "comparison_phases": compare(phl, "phase"),
        "comparison_hn_keygen": compare(kg.assign(operation="hn_keygen"), "operation"),
        "sizes_octets": sizes,
    }
    thr_s = thr.groupby("profile")[["conceal_ops_per_s", "deconceal_ops_per_s"]].agg(["mean", "std", "min", "max"])
    thr_s.columns = ["_".join(c) for c in thr_s.columns]
    out_tables["throughput"] = thr_s.reset_index()
    if res is not None:
        r = res.groupby(["profile", "workload"])[["cpu_time_us_per_op", "cpu_utilisation", "peak_rss_mib", "rss_delta_kib", "py_peak_kib"]].agg(["mean", "std"])
        r.columns = ["_".join(c) for c in r.columns]
        out_tables["resources"] = r.reset_index()

    # per-run summary (processed)
    per_run = e2e.groupby(["run", "profile", "operation"])["us"].agg(["mean", "median", "std", "min", "max"]).reset_index()
    per_run.to_csv(proc / "per_run_end_to_end.csv", index=False)
    ph.groupby(["run", "profile", "side", "phase"])["us"].agg(["mean", "median", "std"]).reset_index().to_csv(proc / "per_run_phases.csv", index=False)

    md = [f"# Benchmark tables ({args.label})", "", "All latencies in microseconds. Host: "
          f"{meta['host']['cpu_model']}, {meta['host']['os']}, Python {meta['software']['python']}, "
          f"{meta['software']['cryptography_openssl']}.", ""]
    for name, t in out_tables.items():
        t.to_csv(proc / f"{name}.csv", index=False)
        t.to_csv(tabs / f"{name}.csv", index=False)
        (tabs / f"{name}.tex").write_text(t.to_latex(index=False, float_format="%.3f", escape=True))
        md += [f"## {name}", "", to_markdown(t), ""]
    (tabs / "tables.md").write_text("\n".join(md))

    note = (f"Run label '{args.label}': {meta['parameters']['runs']} runs x {meta['parameters']['iterations']} iterations; "
            f"{meta['host']['cpu_model']}; Python {meta['software']['python']}; {meta['software']['cryptography_openssl']}")
    made = make_figures(e2e, ph, kg, thr, res, sizes, figs, note)
    (proc / "analysis_manifest.json").write_text(json.dumps({"label": args.label, "figures": made, "tables": list(out_tables)}, indent=2))
    print(f"tables -> {tabs.relative_to(ROOT)}\nfigures ({len(made)}) -> {figs.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
