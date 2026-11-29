"""Recalculate descriptive V3 statistics from seed-level outcome rows."""
from __future__ import annotations

import argparse
import json
import math
import statistics
from collections import Counter, defaultdict
from pathlib import Path

from scipy import stats

POLICIES = ("D1", "P1", "HLS-B")
CONTRASTS = (("HLSB_minus_D1", "HLS-B", "D1"),
             ("HLSB_minus_P1", "HLS-B", "P1"),
             ("P1_minus_D1", "P1", "D1"))


def _paired_summary(values):
    n = len(values)
    mean = statistics.fmean(values)
    sd = statistics.stdev(values)
    half = stats.t.ppf(.975, n - 1) * sd / math.sqrt(n)
    return {"n": n, "mean": mean, "sd": sd,
            "ci95": [mean - half, mean + half],
            "positive": sum(x > 0 for x in values),
            "negative": sum(x < 0 for x in values),
            "zero": sum(x == 0 for x in values)}


def recalculate(input_path: Path, output_path: Path):
    payload = json.loads(input_path.read_text(encoding="utf-8"))
    rows = payload["seed_level_outcomes"]
    by_cell = defaultdict(list)
    for row in rows:
        by_cell[row["profile_id"]].append(row)

    summaries = {}
    for cell, group in sorted(by_cell.items()):
        seed_rows = defaultdict(dict)
        for row in group:
            seed_rows[int(row["seed"])][row["policy"]] = row
        if any(set(trio) != set(POLICIES) for trio in seed_rows.values()):
            raise ValueError(f"incomplete paired policy block in {cell}")
        means = {p: statistics.fmean(r["R_over_N_shared"] for r in group
                                     if r["policy"] == p) for p in POLICIES}
        slas = {p: statistics.fmean(r["sla_fraction_on_time"] for r in group
                                    if r["policy"] == p) for p in POLICIES}
        contrast_results = {}
        for name, left, right in CONTRASTS:
            values = [seed_rows[s][left]["R_over_N_shared"]
                      - seed_rows[s][right]["R_over_N_shared"]
                      for s in sorted(seed_rows)]
            contrast_results[name] = _paired_summary(values)
        seed_wins = Counter()
        exact_pair_ties = Counter()
        for trio in seed_rows.values():
            best = max(trio[p]["R_over_N_shared"] for p in POLICIES)
            winners = [p for p in POLICIES if trio[p]["R_over_N_shared"] == best]
            for policy in winners:
                seed_wins[policy] += 1
            if len(winners) > 1:
                exact_pair_ties[";".join(winners)] += 1
        best_mean = max(means.values())
        mean_winners = [p for p in POLICIES if abs(means[p] - best_mean) <= 1e-12]
        summaries[cell] = {
            "means_R_over_N": means,
            "means_on_time_SLA": slas,
            "paired_R_over_N": contrast_results,
            "per_seed_winner_counts_including_ties": dict(seed_wins),
            "exact_per_seed_tie_patterns": dict(exact_pair_ties),
            "mean_leaders": mean_winners,
            "exact_mean_tie": len(mean_winners) > 1,
        }

    stored = {x["condition_id"]: x for x in payload["cell_summaries"]}
    matches = {}
    for cell, recalc in summaries.items():
        saved = stored[cell]
        ok = recalc["means_R_over_N"] == saved["mean_R_over_N_by_policy"]
        ok &= recalc["means_on_time_SLA"] == saved["mean_on_time_SLA_by_policy"]
        for name, contrast in recalc["paired_R_over_N"].items():
            reference = saved["paired_R_over_N_contrasts"][name]
            ok &= contrast["mean"] == reference["mean_difference"]
            ok &= contrast["sd"] == reference["sd_difference"]
            ok &= contrast["ci95"] == reference["two_sided_t_95_ci"]
            ok &= contrast["positive"] == reference["positive_seed_differences"]
        matches[cell] = ok
    result = {"episodes": len(rows), "cells": len(summaries),
              "summary_recalculation_matches_merge": all(matches.values()),
              "summary_cells_mismatching": [c for c, ok in matches.items() if not ok],
              "results": summaries}
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, required=True,
                        help="merged V3 JSON containing seed_level_outcomes")
    parser.add_argument("--output", type=Path, required=True,
                        help="path for recalculated descriptive statistics JSON")
    args = parser.parse_args()
    result = recalculate(args.input, args.output)
    print(json.dumps({"episodes": result["episodes"], "cells": result["cells"],
                      "summaries_match_merge": result["summary_recalculation_matches_merge"],
                      "output": str(args.output)}, indent=2))


if __name__ == "__main__":
    main()
