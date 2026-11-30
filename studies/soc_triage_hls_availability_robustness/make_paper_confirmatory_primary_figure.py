"""Render the paper's confirmatory primary-outcomes figure from frozen analysis JSON."""

import json
from pathlib import Path

import matplotlib.pyplot as plt
from scipy.stats import t


ROOT = Path(__file__).resolve().parents[2]
ANALYSIS = ROOT / "studies/soc_triage_hls_availability_robustness/results/SOC_SHARED_QUEUE_WAPSB_CONFIRMATORY_V1_ANALYSIS.json"
OUTPUT = ROOT / "docs/paper/SOCTRA_HLS_Electronics_New_Model/Figures/soctra_hls_confirmatory_primary.pdf"


def mean_ci(summary):
    n = int(summary["n"])
    half_width = t.ppf(0.975, n - 1) * float(summary["sd"]) / n**0.5
    mean = float(summary["mean"])
    return mean, half_width


def main():
    analysis = json.loads(ANALYSIS.read_text())
    profiles = ["pulse_4_5x_24h", "pulse_4x_48h"]
    classifiers = ["standardized_lightgbm_apc_symmetric"]
    policies = ["D1", "P1", "HLS-B"]
    colors = {"D1": "#356A9A", "P1": "#D9822B", "HLS-B": "#34865B"}
    markers = {"D1": "o", "P1": "s", "HLS-B": "^"}
    offsets = {"D1": -0.045, "P1": 0.0, "HLS-B": 0.045}
    profile_labels = ["4.5× / 24 h", "4× / 48 h"]
    cells = {}
    for row in analysis["policy_means_by_profile_classifier"]:
        if row["classifier_id"] != classifiers[0]:
            continue
        for profile in profiles:
            if profile in row["condition"]:
                cells[profile] = row["policies"]
    if set(cells) != set(profiles):
        raise ValueError(f"Expected both LightGBM A+C pulse profiles; found {sorted(cells)}")

    plt.rcParams.update({"font.size": 9, "axes.titlesize": 10, "axes.labelsize": 9,
                         "legend.fontsize": 8, "pdf.fonttype": 42, "ps.fonttype": 42})
    fig, axes = plt.subplots(1, 2, figsize=(7.2, 3.1), constrained_layout=False)
    x = [0, 1]
    measures = [
        ("R_over_N_shared", "Mean $R/N$", (0.49, 0.64), 1.0),
        ("sla_on_time", "Raw on-time SLA", (0.70, 0.94), 1.0),
    ]
    for ax, (key, ylabel, ylim, scale) in zip(axes, measures):
        for policy in policies:
            means, errors = [], []
            for profile in profiles:
                m, e = mean_ci(cells[profile][policy][key])
                means.append(m * scale)
                errors.append(e * scale)
            x_policy = [v + offsets[policy] for v in x]
            ax.errorbar(x_policy, means, yerr=errors, color=colors[policy], marker=markers[policy],
                        linestyle="none", markersize=5, capsize=3, label=policy)
        ax.set_xticks(x, profile_labels)
        ax.set_ylabel(ylabel)
        ax.set_ylim(*ylim)
        ax.grid(axis="y", color="#D7DDE2", linewidth=0.7)
        ax.spines[["top", "right"]].set_visible(False)
    axes[0].set_title("Synthetic quality–punctuality composite")
    axes[1].set_title("Deadline completion")
    axes[1].yaxis.set_major_formatter(plt.FuncFormatter(lambda v, _: f"{100*v:.0f}%"))
    handles, labels = axes[0].get_legend_handles_labels()
    fig.legend(handles, labels, loc="upper center", ncol=3, frameon=False,
               bbox_to_anchor=(0.5, 0.995))
    fig.tight_layout(rect=[0, 0, 1, 0.89])
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(OUTPUT, bbox_inches="tight")
    print(OUTPUT)


if __name__ == "__main__":
    main()
