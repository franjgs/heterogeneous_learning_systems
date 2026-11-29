"""Render New Model stationary response and pulse-regime figures as vectors."""
from __future__ import annotations

import csv
import json
import math
from pathlib import Path
import statistics

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from scipy import stats

HERE = Path(__file__).resolve().parent
DATA = HERE / "results/SOC_NEW_MODEL_OPERATING_REGIMES_SUPPLEMENT_V3.json"
OUTDIR = HERE / "results/SOC_NEW_MODEL_OPERATING_REGIMES_SUPPLEMENT_V3_FIGURES"
POLICIES = ("D1", "P1", "HLS-B")
POLICY_COLORS = {"D1": "#0072B2", "P1": "#D55E00", "HLS-B": "#009E73"}
CONTRASTS = ("HLSB_minus_D1", "HLSB_minus_P1", "P1_minus_D1")
CONTRAST_LABELS = {"HLSB_minus_D1": "HLS-B − D1",
                   "HLSB_minus_P1": "HLS-B − P1",
                   "P1_minus_D1": "P1 − D1"}
CONTRAST_COLORS = {"HLSB_minus_D1": "#009E73",
                   "HLSB_minus_P1": "#CC79A7",
                   "P1_minus_D1": "#D55E00"}


def _mean_ci(values):
    x = [float(v) for v in values]
    n = len(x)
    mean = statistics.fmean(x)
    half = stats.t.ppf(.975, n - 1) * statistics.stdev(x) / math.sqrt(n)
    return mean, float(half)


def _styles():
    plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 8.5,
                         "axes.titlesize": 9.5, "axes.labelsize": 8.5,
                         "legend.fontsize": 8, "pdf.fonttype": 42,
                         "ps.fonttype": 42, "svg.fonttype": "none",
                         "axes.spines.top": False, "axes.spines.right": False})


def render(data_path=DATA, output_dir=OUTDIR):
    payload = json.loads(Path(data_path).read_text(encoding="utf-8"))
    if not payload["validation"]["all_pass"]:
        raise ValueError("refusing to render because simulation validation failed")
    outdir = Path(output_dir)
    outdir.mkdir(parents=True, exist_ok=True)
    cell_rows = payload["cell_summaries"]
    outcomes = payload["seed_level_outcomes"]
    outcome_by_cell = {}
    for row in outcomes:
        outcome_by_cell.setdefault(row["condition"], {}).setdefault(row["policy"], []).append(row)
    stationary = sorted((x for x in cell_rows if x["profile_type"] == "stationary"),
                        key=lambda x: x["stationary_multiplier"])
    pulses = [x for x in cell_rows if x["profile_type"] == "pulse"]
    rho_values = sorted({x["peak_rho_vs_shared_lp_capacity"] for x in pulses})
    durations = sorted({x["pulse_duration_h"] for x in pulses})
    _styles()

    # Figure 1: stationary load response and paired policy differences.
    fig, (ax_score, ax_delta) = plt.subplots(
        2, 1, figsize=(6.5, 5.35), sharex=True,
        gridspec_kw={"height_ratios": [1.05, .95]})
    fig.subplots_adjust(left=.12, right=.98, top=.92, bottom=.18, hspace=.12)
    x = [z["peak_rho_vs_shared_lp_capacity"] for z in stationary]
    offsets = {"D1": -.006, "P1": 0, "HLS-B": .006}
    for policy, marker in (("D1", "o"), ("P1", "s"), ("HLS-B", "^")):
        means, halfs = [], []
        for cell in stationary:
            vals = [z["R_over_N_shared"] for z in
                    outcome_by_cell[cell["condition_id"]][policy]]
            mean, half = _mean_ci(vals)
            means.append(mean); halfs.append(half)
        ax_score.errorbar([v+offsets[policy] for v in x], means, yerr=halfs,
                          color=POLICY_COLORS[policy], marker=marker,
                          linewidth=1.7, markersize=4.6, capsize=2.3,
                          label=policy, zorder=3)
    ax_score.axvline(1, color="#555555", linewidth=.85, linestyle="--", zorder=0)
    ax_score.set_title("(a) Stationary response: mean R/N and seed-level 95% CI",
                       loc="left", fontweight="bold", pad=5)
    ax_score.set_ylabel("Synthetic R/N")
    ax_score.grid(axis="y", color="#E0E4E8", linewidth=.6)
    ax_score.legend(frameon=False, ncol=3, loc="best", handlelength=1.5)
    ax_score.text(1, .03, "LP capacity", rotation=90, transform=ax_score.get_xaxis_transform(),
                  ha="right", va="bottom", color="#444444", fontsize=7)
    max_stationary_rho = max(x)

    for cell in stationary:
        contrasts = cell["paired_R_over_N_contrasts"]
        xpos = cell["peak_rho_vs_shared_lp_capacity"]
        for j, name in enumerate(CONTRASTS):
            row = contrasts[name]
            mean = row["mean_difference"]
            lo, hi = row["two_sided_t_95_ci"]
            offset = (j-1)*.012
            ax_delta.errorbar(xpos+offset, mean,
                              yerr=[[mean-lo], [hi-mean]],
                              color=CONTRAST_COLORS[name], marker="o",
                              markersize=3.4, linewidth=1.15,
                              capsize=2, linestyle="none")
    ax_delta.axhline(0, color="#333333", linewidth=.85)
    ax_delta.axvline(1, color="#555555", linewidth=.85, linestyle="--", zorder=0)
    ax_delta.set_title("(b) Paired R/N contrasts (pointwise 95% CI; df=99)",
                       loc="left", fontweight="bold", pad=4)
    ax_delta.set_ylabel("Difference in R/N")
    ax_delta.set_xlabel(r"Stationary offered load: multiplier × baseline; $\rho=\lambda/\mu_{LP}$")
    ax_delta.grid(axis="y", color="#E0E4E8", linewidth=.6)
    ax_delta.set_xticks(x, [f"{r['stationary_multiplier']:g}×\nρ={r['peak_rho_vs_shared_lp_capacity']:.3f}"
                            for r in stationary])
    ax_delta.set_xlim(min(x)-.04, max(x)+.04)
    ax_delta.legend(handles=[plt.Line2D([], [], color=CONTRAST_COLORS[n], marker="o",
                                        linestyle="none", label=CONTRAST_LABELS[n])
                             for n in CONTRASTS],
                    frameon=False, ncol=3, loc="lower left", bbox_to_anchor=(0, -0.48))
    load_pdf = outdir / "soctra_hls_new_model_stationary_load_response.pdf"
    load_svg = outdir / "soctra_hls_new_model_stationary_load_response.svg"
    fig.text(.985, .985,
             rf"max nominal stationary $\rho={max_stationary_rho:.3f}$; configured high trigger $1.20$",
             ha="right", va="top", fontsize=7.1, color="#333333")
    fig.savefig(load_pdf, bbox_inches="tight")
    fig.savefig(load_svg, bbox_inches="tight")
    plt.close(fig)

    # Figure 2: nominal mean leader over transient peak-load x duration conditions.
    fig, ax = plt.subplots(1, 1, figsize=(6.5, 3.75))
    fig.subplots_adjust(left=.13, right=.99, top=.86, bottom=.28)
    dx = min(b-a for a, b in zip(rho_values, rho_values[1:]))*.82
    dy = min(b-a for a, b in zip(durations, durations[1:]))*.82
    fills = {"D1": "#D9ECF7", "P1": "#FBE4D7", "HLS-B": "#DDF2E8"}
    ax.axvline(1.20, color="#444444", linewidth=.8, linestyle="--", zorder=2)
    for cell in pulses:
        xx = cell["peak_rho_vs_shared_lp_capacity"]
        yy = cell["pulse_duration_h"]
        leaders = cell["mean_leader_policies"]
        label = " = ".join(leaders)
        score = max(cell["mean_R_over_N_by_policy"].values())
        color = fills[leaders[0]] if len(leaders) == 1 else "#EEEEEE"
        edge = POLICY_COLORS[leaders[0]] if len(leaders) == 1 else "#666666"
        tile = plt.Rectangle((xx-dx/2, yy-dy/2), dx, dy,
            facecolor=color, edgecolor=edge, linewidth=1.0,
            hatch="///" if not cell["leader_pointwise_separated_from_both"] else None)
        ax.add_patch(tile)
        ax.text(xx, yy, f"{label}\n{score:.3f}", ha="center", va="center",
                fontsize=7.7, fontweight="bold" if cell["leader_pointwise_separated_from_both"] else "normal",
                color="#20262B")
    ax.set_xlim(min(rho_values)-dx*.62, max(rho_values)+dx*.62)
    ax.set_ylim(min(durations)-dy*.62, max(durations)+dy*.62)
    ax.set_xticks(rho_values, [f"{v:.3f}" for v in rho_values])
    ax.set_yticks(durations)
    ax.set_xlabel(r"Peak offered load, $\rho_{peak}=\lambda_{peak}/\mu_{LP}$")
    ax.set_ylabel("Pulse duration (h)")
    ax.set_title("Nominal mean leader in transient overload regimes", loc="left",
                 fontweight="bold", pad=7)
    ax.text(1.20, 1.02, "WAPS high trigger", rotation=90,
            transform=ax.get_xaxis_transform(), ha="right", va="bottom",
            fontsize=6.8, color="#444444")
    ax.text(0, -.24,
            "Tile color names the highest mean R/N. Hatching marks cells where the mean leader is not separated from both alternatives by pointwise, unadjusted paired 95% intervals.",
            transform=ax.transAxes, ha="left", va="top", fontsize=7.3, wrap=True)
    map_pdf = outdir / "soctra_hls_new_model_pulse_operating_regimes.pdf"
    map_svg = outdir / "soctra_hls_new_model_pulse_operating_regimes.svg"
    fig.savefig(map_pdf, bbox_inches="tight")
    fig.savefig(map_svg, bbox_inches="tight")
    plt.close(fig)

    # Auditable cell-level table with exact contrasts and estimates.
    csv_path = outdir / "operating_regime_cell_summaries.csv"
    with csv_path.open("w", newline="", encoding="utf-8") as stream:
        fields = ["condition_id", "profile_type", "stationary_multiplier", "pulse_multiplier",
                  "pulse_duration_h", "peak_rho_vs_shared_lp_capacity", "n_seeds",
                  "mean_R_over_N_by_policy", "mean_on_time_SLA_by_policy", "mean_leader",
                  "mean_leader_policies", "leader_pointwise_separated_from_both",
                  "paired_R_over_N_contrasts"]
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        for cell in cell_rows:
            row = dict(cell)
            for k in ("mean_R_over_N_by_policy", "mean_on_time_SLA_by_policy",
                      "paired_R_over_N_contrasts"):
                row[k] = json.dumps(row[k], sort_keys=True)
            writer.writerow(row)
    stationary_multipliers = [x["stationary_multiplier"] for x in stationary]
    stationary_rhos = [x["peak_rho_vs_shared_lp_capacity"] for x in stationary]
    max_pulse_rho = max(x["peak_rho_vs_shared_lp_capacity"] for x in pulses)
    from collections import Counter
    leader_counts = Counter(" = ".join(c["mean_leader_policies"]) for c in pulses)
    sla_counts = Counter()
    for cell in pulses:
        values = cell["mean_on_time_SLA_by_policy"]
        best = max(values.values())
        leaders = [p for p in POLICIES if abs(values[p] - best) <= 1e-12]
        sla_counts[" = ".join(leaders)] += 1
    all_policies_tied = " = ".join(POLICIES)
    separated_counts = Counter(c["mean_leader"] for c in pulses
                               if c["leader_pointwise_separated_from_both"])
    notes = [
        "# New Model operating-regime sensitivity — figure notes", "",
        ("Figure 1a reports mean synthetic R/N and marginal t 95% intervals across 100 seed blocks for stationary multipliers "
         + ", ".join(f"{v:g}" for v in stationary_multipliers)
         + ". Figure 1b reports paired policy contrasts with pointwise t 95% intervals (df=99). The corresponding offered-load ratios are "
         + ", ".join(f"{v:.3f}" for v in stationary_rhos)
         + "; maximum nominal stationary rho=" + f"{max_stationary_rho:.3f}, below the configured 1.20 high trigger. Because arrivals are stochastic, rolling four-hour estimates can transiently cross the trigger even when the nominal offered rate is below it."), "",
        ("Figure 2 reports nominal mean-R/N leaders in 20 transient load-duration cells. The cell-level tally is "
         + ", ".join(f"{k}: {v}" for k, v in sorted(leader_counts.items()))
         + "; pointwise separation from both alternatives is "
         + ", ".join(f"{k}: {v}" for k, v in sorted(separated_counts.items()))
         + ". Ties are printed explicitly with neutral fill. Hatched tiles lack pointwise paired 95% separation; intervals are not multiplicity-adjusted. The dashed line marks the WAPS high trigger rho=1.20. The pulse grid reaches rho_peak="
         + f"{max_pulse_rho:.3f} at 4.5× baseline and crosses the trigger. Stationary 4.0× and 4.5× demand were omitted following blind runtime audit and existing documented intractability, respectively; the stationary curve does not represent nominal offered load above rho=1.005."), "",
        ("On the secondary raw on-time SLA, the highest cell mean is uniquely P1 in "
         + str(sla_counts.get("P1", 0)) + "/20 cells; "
         + str(sla_counts.get(all_policies_tied, 0))
         + " cells are tied at 1.000 for all three policies. These are mean rankings, not adjusted inferential claims."), "",
        "Both figures are supplementary exploratory sensitivities, distinct from the preregistered 1,800-episode pulse confirmation. Results are conditional on the synthetic shared-queue model, one LightGBM A+C operating point and the 19/14,449 label-prevalence proxy. They do not establish human investigative accuracy or field effectiveness.", ""]
    (outdir / "FIGURE_NOTES.md").write_text("\n".join(notes), encoding="utf-8")
    print(f"LOAD_PDF={load_pdf}\nMAP_PDF={map_pdf}\nCSV={csv_path}", flush=True)
    return {"load_pdf": str(load_pdf), "load_svg": str(load_svg),
            "map_pdf": str(map_pdf), "map_svg": str(map_svg), "csv": str(csv_path)}


if __name__ == "__main__":
    render()
