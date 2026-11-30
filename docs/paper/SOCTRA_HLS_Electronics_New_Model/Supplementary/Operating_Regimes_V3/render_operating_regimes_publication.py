"""Render publication versions of the archived V3 stationary/pulse figures.

This is a presentation-only renderer. It reads the frozen V3 JSON plus its
cell-summary CSV, verifies them against the archived validation record and
original renderer fingerprint, and never rewrites those inputs.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import shutil
import statistics
from collections import Counter, defaultdict
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle, Circle
from scipy import stats

HERE = Path(__file__).resolve().parent
PAPER = HERE.parents[1]
FIGURES = PAPER / "Figures"
POLICIES = ("D1", "P1", "HLS-B")
LABELS = {"D1": "CUAS", "P1": "DOS", "HLS-B": "WAPS"}
COLORS = {"D1": "#28688E", "P1": "#C56A2D", "HLS-B": "#28835F"}
CONTRAST_COLORS = {"WAPS-CUAS": "#28835F", "WAPS-DOS": "#835A9F"}
TIE_COLOR = "#747A80"
TOL = 1e-12


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def ci95(values: list[float]) -> tuple[float, float, float]:
    n = len(values)
    mean = statistics.fmean(values)
    half = stats.t.ppf(.975, n - 1) * statistics.stdev(values) / math.sqrt(n)
    return mean, mean - half, mean + half


def load_and_validate(data_path: Path, csv_path: Path, renderer_path: Path):
    payload = json.loads(data_path.read_text(encoding="utf-8"))
    if not payload["validation"]["all_pass"]:
        raise ValueError("V3 archive validation record is not all-pass")
    expected_renderer = payload["reproducibility"]["figure_renderer_sha256"]
    if sha256(renderer_path) != expected_renderer:
        raise ValueError("the archived V3 renderer hash does not match its provenance")

    cells = payload["cell_summaries"]
    outcomes = payload["seed_level_outcomes"]
    if len(cells) != 24 or len(outcomes) != 7200:
        raise ValueError(f"unexpected archive size: cells={len(cells)}, episodes={len(outcomes)}")
    csv_rows = list(csv.DictReader(csv_path.open(encoding="utf-8", newline="")))
    if len(csv_rows) != 24:
        raise ValueError(f"cell-summary CSV has {len(csv_rows)} rows, expected 24")
    csv_by_id = {row["condition_id"]: row for row in csv_rows}
    if len(csv_by_id) != 24 or set(csv_by_id) != {c["condition_id"] for c in cells}:
        raise ValueError("JSON and CSV cell IDs differ or are duplicated")
    for cell in cells:
        row = csv_by_id[cell["condition_id"]]
        csv_means = json.loads(row["mean_R_over_N_by_policy"])
        for policy in POLICIES:
            if abs(float(csv_means[policy]) - cell["mean_R_over_N_by_policy"][policy]) > 1e-12:
                raise ValueError(f"CSV/JSON mean mismatch for {cell['condition_id']}, {policy}")

    by_condition = defaultdict(lambda: defaultdict(list))
    trace_by_block = defaultdict(set)
    seen = set()
    for row in outcomes:
        key = (row["condition"], int(row["seed"]), row["policy"])
        if key in seen:
            raise ValueError(f"duplicate seed/policy outcome: {key}")
        seen.add(key)
        by_condition[row["condition"]][row["policy"]].append(row)
        trace_by_block[(row["condition"], int(row["seed"]))].add(row["trace_sha256"])
    if len(trace_by_block) != 2400 or any(len(v) != 1 for v in trace_by_block.values()):
        raise ValueError("trace pairing is incomplete or differs across policies")
    for condition, policies in by_condition.items():
        if set(policies) != set(POLICIES) or any(len(policies[p]) != 100 for p in POLICIES):
            raise ValueError(f"invalid paired seed block in {condition}")
        for policy in POLICIES:
            policies[policy].sort(key=lambda r: int(r["seed"]))
        seeds = {tuple(int(r["seed"]) for r in policies[p]) for p in POLICIES}
        if len(seeds) != 1:
            raise ValueError(f"seed sets are not paired in {condition}")

    # Cross-check archive summaries and the stored pointwise separation flag
    # against the paired seed-level outcomes.
    for cell in cells:
        groups = by_condition[cell["condition_id"]]
        for policy in POLICIES:
            vals = [float(r["R_over_N_shared"]) for r in groups[policy]]
            mean, _, _ = ci95(vals)
            if abs(mean - cell["mean_R_over_N_by_policy"][policy]) > 1e-12:
                raise ValueError(f"seed-level mean mismatch for {cell['condition_id']}, {policy}")
        leaders = mean_leaders(cell["mean_R_over_N_by_policy"])
        if leaders != cell["mean_leader_policies"]:
            raise ValueError(f"mean leader mismatch for {cell['condition_id']}")
        for left, right, source_key in (
                ("HLS-B", "D1", "HLSB_minus_D1"),
                ("HLS-B", "P1", "HLSB_minus_P1"),
                ("P1", "D1", "P1_minus_D1")):
            mean, lo, hi, _ = pair_ci(groups, left, right)
            archived = cell["paired_R_over_N_contrasts"][source_key]
            expected_ci = archived["two_sided_t_95_ci"]
            if (abs(mean - archived["mean_difference"]) > 1e-12
                    or abs(lo - expected_ci[0]) > 1e-12
                    or abs(hi - expected_ci[1]) > 1e-12):
                raise ValueError(f"archived paired CI mismatch for {cell['condition_id']}, {source_key}")
        derived_separated = leader_separated(cell, groups, leaders)
        if derived_separated != bool(cell["leader_pointwise_separated_from_both"]):
            raise ValueError(f"paired-CI separation mismatch for {cell['condition_id']}")

    return payload, cells, by_condition


def mean_leaders(means: dict[str, float]) -> list[str]:
    highest = max(float(means[p]) for p in POLICIES)
    return [p for p in POLICIES if highest - float(means[p]) <= TOL]


def pair_ci(groups, left: str, right: str) -> tuple[float, float, float, int]:
    lv, rv = groups[left], groups[right]
    if [r["seed"] for r in lv] != [r["seed"] for r in rv]:
        raise ValueError("paired contrast received non-identical seed ordering")
    diffs = [float(a["R_over_N_shared"]) - float(b["R_over_N_shared"])
             for a, b in zip(lv, rv)]
    mean, lo, hi = ci95(diffs)
    return mean, lo, hi, sum(x > 0 for x in diffs)


def leader_separated(cell, groups, leaders: list[str]) -> bool:
    if len(leaders) != 1:
        return False
    winner = leaders[0]
    for other in POLICIES:
        if other == winner:
            continue
        _, lo, hi, _ = pair_ci(groups, winner, other)
        if lo <= 0:
            return False
    return True


def style():
    plt.rcParams.update({
        "font.family": "DejaVu Sans", "font.size": 9.5,
        "axes.titlesize": 10.5, "axes.labelsize": 10.5,
        "xtick.labelsize": 9.2, "ytick.labelsize": 9.2,
        "legend.fontsize": 9.6, "pdf.fonttype": 42,
        "ps.fonttype": 42, "svg.fonttype": "none",
        "svg.hashsalt": "soctra-hls-operating-regimes-publication-v1",
        "axes.spines.top": False, "axes.spines.right": False,
        "axes.edgecolor": "#52575B", "axes.linewidth": .7,
        "savefig.facecolor": "white", "figure.facecolor": "white",
    })


def normalize_svg_whitespace(paths):
    """Trim generator-only line-end spaces; SVG path geometry is unchanged."""
    for path in paths:
        text = path.read_text(encoding="utf-8")
        path.write_text("\n".join(line.rstrip() for line in text.splitlines()) + "\n",
                        encoding="utf-8")


def render_stationary(cells, by_condition, output_dir: Path):
    rows = sorted((c for c in cells if c["profile_type"] == "stationary"),
                  key=lambda c: float(c["stationary_multiplier"]))
    if len(rows) != 4:
        raise ValueError(f"expected four stationary loads, found {len(rows)}")
    x = list(range(4))
    fig, (ax_mean, ax_diff) = plt.subplots(
        2, 1, figsize=(6.5, 5.15), sharex=True,
        gridspec_kw={"height_ratios": [1.0, .92], "hspace": .17})
    fig.subplots_adjust(left=.13, right=.985, top=.92, bottom=.15)

    offsets = {"D1": -.14, "P1": 0.0, "HLS-B": .14}
    markers = {"D1": "o", "P1": "s", "HLS-B": "^"}
    for policy in POLICIES:
        means, lows, highs = [], [], []
        for cell in rows:
            vals = [float(r["R_over_N_shared"])
                    for r in by_condition[cell["condition_id"]][policy]]
            mean, lo, hi = ci95(vals)
            means.append(mean); lows.append(mean - lo); highs.append(hi - mean)
        ax_mean.errorbar(
            [i + offsets[policy] for i in x], means,
            yerr=[lows, highs], color=COLORS[policy], marker=markers[policy],
            linestyle="none", markersize=6, markeredgewidth=.7,
            markeredgecolor="white", elinewidth=1.0, capsize=2.8, capthick=.9,
            label=LABELS[policy], zorder=3)
    ax_mean.set_title("(a) Mean quality-weighted performance", loc="left", fontweight="bold", pad=6)
    ax_mean.set_ylabel("Mean $R/N$")
    ax_mean.set_ylim(.525, .715)
    ax_mean.grid(axis="y", color="#E2E5E8", linewidth=.65)
    ax_mean.legend(frameon=False, ncol=3, loc="upper center",
                   bbox_to_anchor=(.5, 1.02), handletextpad=.45,
                   columnspacing=1.4, borderaxespad=0.)

    contrast_specs = (("D1", "WAPS − CUAS", -0.10, "o", CONTRAST_COLORS["WAPS-CUAS"]),
                      ("P1", "WAPS − DOS", 0.10, "s", CONTRAST_COLORS["WAPS-DOS"]))
    for other, label, offset, marker, color in contrast_specs:
        means, lows, highs = [], [], []
        for cell in rows:
            mean, lo, hi, _ = pair_ci(by_condition[cell["condition_id"]], "HLS-B", other)
            means.append(mean); lows.append(mean - lo); highs.append(hi - mean)
        ax_diff.errorbar(
            [i + offset for i in x], means, yerr=[lows, highs],
            color=color, marker=marker, linestyle="none", markersize=5.5,
            markeredgewidth=.7, markeredgecolor="white", elinewidth=1.0,
            capsize=2.8, capthick=.9, label=label, zorder=3)
    ax_diff.axhline(0, color="#33383C", linewidth=.8, zorder=1)
    ax_diff.set_title("(b) Paired policy differences", loc="left", fontweight="bold", pad=6)
    ax_diff.set_ylabel("Paired mean difference in $R/N$")
    ax_diff.set_ylim(-.003, .055)
    ax_diff.set_xticks(x, [f"{float(c['stationary_multiplier']):g}×" for c in rows])
    ax_diff.set_xlabel("Stationary arrival-rate multiplier")
    ax_diff.grid(axis="y", color="#E2E5E8", linewidth=.65)
    ax_diff.legend(frameon=False, ncol=2, loc="upper right", handletextpad=.45)

    pdf = output_dir / "soctra_hls_new_model_stationary_load_response.pdf"
    svg = output_dir / "soctra_hls_new_model_stationary_load_response.svg"
    fig.savefig(pdf, bbox_inches="tight", metadata={"CreationDate": None, "ModDate": None})
    fig.savefig(svg, bbox_inches="tight", metadata={"Date": None})
    plt.close(fig)

    load = {
        "multipliers": [float(c["stationary_multiplier"]) for c in rows],
        "rho": [float(c["peak_rho_vs_shared_lp_capacity"]) for c in rows],
        "means_marginal_ci95": {}, "paired_contrasts_ci95": {},
    }
    for cell in rows:
        load["means_marginal_ci95"][cell["condition_id"]] = {}
        load["paired_contrasts_ci95"][cell["condition_id"]] = {}
        groups = by_condition[cell["condition_id"]]
        for p in POLICIES:
            vals = [float(r["R_over_N_shared"]) for r in groups[p]]
            m, lo, hi = ci95(vals)
            load["means_marginal_ci95"][cell["condition_id"]][LABELS[p]] = [m, lo, hi]
        for other, display in (("D1", "WAPS-CUAS"), ("P1", "WAPS-DOS")):
            m, lo, hi, wins = pair_ci(groups, "HLS-B", other)
            load["paired_contrasts_ci95"][cell["condition_id"]][display] = {
                "mean": m, "ci95": [lo, hi], "positive_seed_differences": wins,
                "n": len(groups["HLS-B"]),
            }
    return pdf, svg, load


def render_pulses(cells, by_condition, output_dir: Path):
    rows = [c for c in cells if c["profile_type"] == "pulse"]
    rhos = sorted({float(c["peak_rho_vs_shared_lp_capacity"]) for c in rows})
    durations = sorted({float(c["pulse_duration_h"]) for c in rows})
    if len(rows) != 20 or len(rhos) != 5 or len(durations) != 4:
        raise ValueError("pulse regime map must have exactly 20 cells (4 durations × 5 loads)")
    by_rho = {value: i for i, value in enumerate(rhos)}
    by_duration = {value: i for i, value in enumerate(durations)}
    fig, ax = plt.subplots(figsize=(6.5, 3.85))
    fig.subplots_adjust(left=.145, right=.985, top=.94, bottom=.19)
    outline = {"D1": COLORS["D1"], "HLS-B": COLORS["HLS-B"]}
    cell_w, cell_h = .91, .84
    map_rows = []
    for cell in rows:
        rho = float(cell["peak_rho_vs_shared_lp_capacity"])
        duration = float(cell["pulse_duration_h"])
        ix, iy = by_rho[rho], by_duration[duration]
        y = iy
        leaders = mean_leaders(cell["mean_R_over_N_by_policy"])
        if leaders != cell["mean_leader_policies"]:
            raise ValueError(f"leader differs from archived Table 9 source in {cell['condition_id']}")
        text = " = ".join(LABELS[p] for p in leaders)
        if len(leaders) > 1:
            text = "CUAS =\nWAPS"
        winner_color = outline[leaders[0]] if len(leaders) == 1 else TIE_COLOR
        ax.add_patch(Rectangle((ix-cell_w/2, y-cell_h/2), cell_w, cell_h,
                               facecolor="white", edgecolor=winner_color,
                               linewidth=1.05, joinstyle="miter", zorder=1))
        fs = 9.8 if len(leaders) == 1 else 9.6
        ax.text(ix, y, text, ha="center", va="center", fontsize=fs,
                fontweight="semibold", color="#20262B", zorder=2)
        separated = leader_separated(cell, by_condition[cell["condition_id"]], leaders)
        if separated != bool(cell["leader_pointwise_separated_from_both"]):
            raise ValueError(f"pointwise paired-CI status mismatch in {cell['condition_id']}")
        if separated:
            ax.add_patch(Circle((ix + cell_w/2 - .11, y-cell_h/2 + .11), .045,
                                facecolor="#20262B", edgecolor="white",
                                linewidth=.45, zorder=4))
        map_rows.append({
            "condition_id": cell["condition_id"], "duration_h": duration,
            "rho_peak": rho, "leader_ids": leaders,
            "leader_labels": [LABELS[p] for p in leaders],
            "pointwise_separated_from_both": separated,
        })
    ax.set_xlim(-.58, len(rhos)-.42)
    ax.set_ylim(-.52, len(durations)-.48)
    ax.set_xticks(range(len(rhos)), [f"{r:.3f}" for r in rhos])
    ax.set_yticks(range(len(durations)), [f"{int(d)}" for d in durations])
    ax.set_xlabel(r"Peak load, $\rho_{peak}$")
    ax.set_ylabel("Pulse duration (h)")
    ax.set_title("Mean $R/N$ leader by transient load and duration",
                 loc="left", fontweight="bold", pad=9)
    ax.tick_params(axis="both", length=0, pad=6)
    ax.spines["top"].set_visible(False); ax.spines["right"].set_visible(False)
    ax.spines["left"].set_color("#666C70"); ax.spines["bottom"].set_color("#666C70")
    pdf = output_dir / "soctra_hls_new_model_pulse_operating_regimes.pdf"
    svg = output_dir / "soctra_hls_new_model_pulse_operating_regimes.svg"
    fig.savefig(pdf, bbox_inches="tight", metadata={"CreationDate": None, "ModDate": None})
    fig.savefig(svg, bbox_inches="tight", metadata={"Date": None})
    plt.close(fig)
    return pdf, svg, map_rows


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--data", type=Path, default=HERE / "SOC_NEW_MODEL_OPERATING_REGIMES_SUPPLEMENT_V3.json")
    parser.add_argument("--csv", type=Path, default=HERE / "operating_regime_cell_summaries.csv")
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--validation-output", type=Path)
    parser.add_argument("--install", action="store_true",
                        help="copy rendered vector files to the article and V3 supplement folders")
    args = parser.parse_args()
    args.output_dir.mkdir(parents=True, exist_ok=True)
    style()
    payload, cells, by_condition = load_and_validate(
        args.data, args.csv, HERE / "make_new_model_operating_regimes_supplement_figure.py")
    stationary_pdf, stationary_svg, stationary_stats = render_stationary(cells, by_condition, args.output_dir)
    pulse_pdf, pulse_svg, map_rows = render_pulses(cells, by_condition, args.output_dir)
    normalize_svg_whitespace((stationary_svg, pulse_svg))

    pulse_counts = Counter({label: sum(" = ".join(r["leader_labels"]) == label
                                       for r in map_rows)
                            for label in ("CUAS", "DOS", "WAPS", "CUAS = WAPS")})
    separated_count = sum(r["pointwise_separated_from_both"] for r in map_rows)
    sla_leaders = Counter()
    for cell in cells:
        if cell["profile_type"] != "pulse":
            continue
        means = cell["mean_on_time_SLA_by_policy"]
        high = max(float(means[p]) for p in POLICIES)
        leaders = [p for p in POLICIES if high - float(means[p]) <= TOL]
        sla_leaders[" = ".join(LABELS[p] for p in leaders)] += 1
    expected_pulse_counts = Counter({"CUAS": 2, "DOS": 0, "WAPS": 9, "CUAS = WAPS": 9})
    if pulse_counts != expected_pulse_counts:
        raise ValueError(f"R/N leader counts disagree with archived Table 9: {pulse_counts}")
    if separated_count != 7:
        raise ValueError(f"expected 7/20 pointwise separated leaders; found {separated_count}")
    if sla_leaders != Counter({"DOS": 17, "CUAS = DOS = WAPS": 3}):
        raise ValueError(f"raw-SLA leader counts disagree with archived Table 9: {sla_leaders}")

    groups_top = by_condition["steady_3.5x"]
    _, _, _, waps_dos_wins = pair_ci(groups_top, "HLS-B", "P1")
    if waps_dos_wins != 51:
        raise ValueError(f"stationary 3.5x WAPS-DOS seed sign count changed: {waps_dos_wins}")

    validation = {
        "source_json": args.data.resolve().relative_to(HERE).as_posix(),
        "source_json_sha256": sha256(args.data),
        "source_csv": args.csv.resolve().relative_to(HERE).as_posix(),
        "source_csv_sha256": sha256(args.csv),
        "publication_renderer_sha256": sha256(Path(__file__).resolve()),
        "original_renderer_sha256": sha256(HERE / "make_new_model_operating_regimes_supplement_figure.py"),
        "archive_all_pass": bool(payload["validation"]["all_pass"]),
        "n_cells": len(cells), "n_seed_policy_episodes": len(payload["seed_level_outcomes"]),
        "n_stationary_cells": sum(c["profile_type"] == "stationary" for c in cells),
        "n_pulse_cells": len(map_rows), "seed_blocks_per_cell": 100,
        "all_policy_traces_paired": True,
        "rn_leader_counts": dict(pulse_counts),
        "pointwise_separated_both_count": separated_count,
        "raw_sla_leader_counts": dict(sla_leaders),
        "stationary_3_5x_waps_minus_dos_positive_seed_differences": waps_dos_wins,
        "stationary": stationary_stats,
        "pulse_map": map_rows,
        "ties_use_tolerance": TOL,
        "interval_method": "two-sided paired or marginal t 95% interval, df=99; pointwise, exploratory",
        "output_sha256": {p.name: sha256(p) for p in (stationary_pdf, stationary_svg, pulse_pdf, pulse_svg)},
    }
    validation_path = args.validation_output or args.output_dir / "figure_redesign_validation.json"
    validation_path.parent.mkdir(parents=True, exist_ok=True)
    validation_path.write_text(json.dumps(validation, indent=2, sort_keys=True) + "\n", encoding="utf-8")

    if args.install:
        for src in (stationary_pdf, stationary_svg, pulse_pdf, pulse_svg):
            shutil.copy2(src, HERE / src.name)
            shutil.copy2(src, FIGURES / src.name)
        print(f"Installed vectors into {HERE} and {FIGURES}")
    print(json.dumps({"validation": str(validation_path), "pulse_RN_leaders": dict(pulse_counts),
                      "separated": separated_count, "raw_SLA_leaders": dict(sla_leaders),
                      "stationary_3.5x_WAPS_DOS_positive_seed_differences": waps_dos_wins}, indent=2))


if __name__ == "__main__":
    main()
