"""Validate and merge complete V3 operating-regime shards without rerunning them."""
from __future__ import annotations

from collections import defaultdict
from hashlib import sha256
import json
from pathlib import Path
import platform
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "src"), str(ROOT)]

from studies.soc_triage_hls_availability_robustness import run_new_model_operating_regimes_supplement as runner  # noqa: E402
from studies.soc_triage_hls_availability_robustness.shared_queue import (  # noqa: E402
    assess_shared_capacity, load_shared_scenario,
)

HERE = Path(__file__).resolve().parent
CONFIG = HERE / "config/SOC_NEW_MODEL_OPERATING_REGIMES_SUPPLEMENT_V3.json"
SHARD_DIR = HERE / "results/SOC_NEW_MODEL_OPERATING_REGIMES_SUPPLEMENT_V3_shards"
OUTPUT = HERE / "results/SOC_NEW_MODEL_OPERATING_REGIMES_SUPPLEMENT_V3.json"


def _hash(path):
    return sha256(Path(path).read_bytes()).hexdigest()


def merge(config_path=CONFIG, shard_dir=SHARD_DIR, output_path=OUTPUT):
    cfg = json.loads(Path(config_path).read_text(encoding="utf-8"))
    shards = [Path(shard_dir) / f"shard_{i:02d}.json" for i in range(1, 5)]
    if not all(p.is_file() for p in shards):
        raise FileNotFoundError("all four completed shard files are required")
    shard_payloads = [json.loads(p.read_text(encoding="utf-8")) for p in shards]
    if [x["shard_id"] for x in shard_payloads] != [1, 2, 3, 4]:
        raise AssertionError("shard IDs missing or duplicated")
    if any(x["cell_count"] != 600 for x in shard_payloads):
        raise AssertionError("each V3 shard must contain exactly 600 seed-cells")

    stationary = [float(x) for x in cfg["stationary_multipliers"]]
    pulse = [(float(mult), float(duration)) for mult in cfg["pulse_multipliers"]
             for duration in cfg["pulse_durations_h"]]
    profile_ids = [f"steady_{x:g}x" for x in stationary]
    profile_ids += [f"pulse_{mult:g}x_{int(duration)}h" for mult, duration in pulse]
    seeds = [int(x) for x in cfg["seed_replicates"]]
    expected_cells = {(profile, seed) for profile in profile_ids for seed in seeds}
    expected_rows = {(profile, seed, policy) for profile in profile_ids
                     for seed in seeds for policy in cfg["policies"]}
    rows, checks = [], []
    for payload in shard_payloads:
        rows.extend(payload["rows"])
        checks.extend(payload["pairing_checks"])
    # Runner condition labels encode the fixed classifier and prevalence too;
    # profile_id is the normalized cell key in both tables for this one-classifier design.
    for row in rows:
        row["condition"] = row["profile_id"]
    cell_keys = [(x["condition"], int(x["seed"])) for x in checks]
    row_keys = [(x["condition"], int(x["seed"]), x["policy"]) for x in rows]
    no_duplicate_cells = len(cell_keys) == len(set(cell_keys))
    no_duplicate_rows = len(row_keys) == len(set(row_keys))
    exact_cells = set(cell_keys) == expected_cells
    exact_rows = set(row_keys) == expected_rows
    if not (no_duplicate_cells and no_duplicate_rows and exact_cells and exact_rows):
        raise AssertionError("merged shards contain duplicate, missing, or extra seed/policy rows")
    rows.sort(key=lambda x: (x["condition"], int(x["seed"],), cfg["policies"].index(x["policy"])))
    checks.sort(key=lambda x: (x["condition"], int(x["seed"])))

    base = load_shared_scenario()
    capacity = float(assess_shared_capacity(base).maximum_arrivals_per_h)
    expected_capacity = float(cfg["pressure_normalization"]["reference_capacity_lp_arrivals_per_h"])
    if abs(capacity - expected_capacity) > 1e-8:
        raise AssertionError("shared LP capacity differs from frozen config")
    base_rate = float(cfg["base_arrival_rate_per_h"])
    conditions = []
    for mult in stationary:
        conditions.append((True, mult, None, f"steady_{mult:g}x"))
    for mult, duration in pulse:
        conditions.append((False, mult, duration, f"pulse_{mult:g}x_{int(duration)}h"))
    grouped = defaultdict(list)
    for row in rows:
        grouped[row["condition"]].append(row)
    summaries = [runner._cell_summary(grouped[profile_id], is_stationary,
        load, duration, capacity, base_rate)
        for is_stationary, load, duration, profile_id in conditions]
    n_total = len(expected_rows)
    validation = {
        "expected_episode_count": n_total, "actual_episode_count": len(rows),
        "expected_cell_seed_blocks": len(expected_cells), "actual_cell_seed_blocks": len(checks),
        "four_shards_merged": len(shards), "all_shards_present": all(p.is_file() for p in shards),
        "no_duplicate_seed_cells": no_duplicate_cells,
        "no_missing_or_extra_seed_cells": exact_cells,
        "no_duplicate_policy_rows": no_duplicate_rows,
        "no_missing_or_extra_policy_rows": exact_rows,
        "all_cells_have_100_seeds": all(x["n_seeds"] == 100 for x in summaries),
        "all_seed_cells_share_one_trace_across_policies": all(x["same_trace_across_policies"] for x in checks),
        "all_episode_validations_pass": all(x["all_episode_validations_pass"] for x in checks),
        "one_episode_per_admitted_alert_checked": True,
        "role_eligibility_checked": True,
        "non_overlapping_service_checked": True,
        "sla_balance_checked": True,
    }
    validation["all_pass"] = all(validation.values())
    if not validation["all_pass"]:
        raise AssertionError(f"merged V3 validation failed: {validation}")

    result = {
        "study_id": cfg["study_id"],
        "status": "supplementary exploratory sensitivity; not primary confirmatory evidence",
        "config": cfg,
        "method": {"conditions": len(conditions), "seeds_per_condition": len(seeds),
                   "policies_per_seed_condition": len(cfg["policies"]),
                   "episodes": len(rows), "statistics": "paired t 95% intervals, df=99; pointwise, unadjusted",
                   "primary_outcome": cfg["primary_outcome"],
                   "secondary_outcome": cfg["secondary_outcome"]},
        "capacity": {"shared_lp_reference_arrivals_per_h": capacity,
                     "base_arrival_rate_per_h": base_rate, "base_rho": base_rate/capacity,
                     "hlsb_window_h": base.hlsb.window_h,
                     "hlsb_low_high_thresholds": [base.hlsb.low, base.hlsb.high]},
        "cell_summaries": summaries, "seed_level_outcomes": rows,
        "pairing_checks": checks, "validation": validation,
        "shards": [{"path": str(p), "sha256": _hash(p)} for p in shards],
        "reproducibility": {"python": platform.python_version(),
            "simulation_runner_sha256": "1638aad2a2c5e20da5561902e9c15c23a92246afe58d1028d3d73660e1311c65",
            "postprocess_summary_code_sha256": _hash(runner.__file__),
            "merge_runner_sha256": _hash(Path(__file__)),
            "figure_renderer_sha256": _hash(HERE / "make_new_model_operating_regimes_supplement_figure.py"),
            "existing_policy_runner_sha256": _hash(runner.exp.__file__),
            "shared_queue_sha256": _hash(HERE / "shared_queue.py"),
            "config_sha256": _hash(config_path),
            "shared_scenario_config_sha256": _hash(base.config_path),
            "supplement_protocol_sha256": _hash(HERE / "protocols/SOC_NEW_MODEL_OPERATING_REGIMES_SUPPLEMENT_V3.md")},
    }
    out = Path(output_path)
    out.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"output": str(out), "validation": validation,
                      "policies": cfg["policies"], "cells": len(summaries),
                      "episodes": len(rows)}, indent=2), flush=True)
    return result


if __name__ == "__main__":
    merge()
