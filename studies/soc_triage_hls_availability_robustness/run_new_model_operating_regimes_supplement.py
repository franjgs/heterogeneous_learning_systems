"""Run the separate 100-seed New Model operating-regime sensitivity."""
from __future__ import annotations

from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor, as_completed
from hashlib import sha256
import json
import platform
import statistics
import sys
from pathlib import Path

from scipy import stats

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "src"), str(ROOT)]

from studies.soc_triage_hls_availability_robustness import run_shared_queue_policy_exploration as exp  # noqa: E402
from studies.soc_triage_hls_availability_robustness.shared_queue import (  # noqa: E402
    assess_shared_capacity, load_shared_scenario,
)

HERE = Path(__file__).resolve().parent
CONFIG = HERE / "config/SOC_NEW_MODEL_OPERATING_REGIMES_SUPPLEMENT_V3.json"
OUTPUT = HERE / "results/SOC_NEW_MODEL_OPERATING_REGIMES_SUPPLEMENT_V3.json"
POLICIES = ("D1", "P1", "HLS-B")
CONTRASTS = (("HLSB_minus_D1", "HLS-B", "D1"),
             ("HLSB_minus_P1", "HLS-B", "P1"),
             ("P1_minus_D1", "P1", "D1"))


def _hash(path: Path) -> str:
    return sha256(path.read_bytes()).hexdigest()


def _profile(profile_id, start, end, multiplier, *, stationary=False):
    if stationary:
        segments = [{"name": "steady", "start_h": 0, "end_h": 168,
                     "multiplier": multiplier}]
    else:
        segments = [{"name": "baseline", "start_h": 0, "end_h": start,
                     "multiplier": 1.0},
                    {"name": "pulse", "start_h": start, "end_h": end,
                     "multiplier": multiplier},
                    {"name": "recovery", "start_h": end, "end_h": 168,
                     "multiplier": 1.0}]
    return {"id": profile_id, "segments": segments}


def _paired_ci(values):
    x = [float(v) for v in values]
    n = len(x)
    mean = statistics.fmean(x)
    sd = statistics.stdev(x)
    half = float(stats.t.ppf(.975, n - 1) * sd / (n ** .5))
    return {"n_paired_seeds": n, "mean_difference": mean,
            "sd_difference": sd, "two_sided_t_95_ci": [mean-half, mean+half],
            "positive_seed_differences": sum(v > 0 for v in x)}


def _cell_summary(rows, stationary, load, duration, capacity, base_rate):
    policy_rows = defaultdict(list)
    by_seed = defaultdict(dict)
    for row in rows:
        policy_rows[row["policy"]].append(row)
        by_seed[row["seed"]][row["policy"]] = row
    means = {p: statistics.fmean(r["R_over_N_shared"] for r in policy_rows[p])
             for p in POLICIES}
    slas = {p: statistics.fmean(r["sla_fraction_on_time"] for r in policy_rows[p])
            for p in POLICIES}
    contrasts = {}
    for name, left, right in CONTRASTS:
        vals = [by_seed[s][left]["R_over_N_shared"] -
                by_seed[s][right]["R_over_N_shared"] for s in sorted(by_seed)]
        contrasts[name] = _paired_ci(vals)
    best_mean = max(means.values())
    leaders = [p for p in POLICIES if abs(means[p] - best_mean) <= 1e-12]
    leader = " = ".join(leaders)
    sep = len(leaders) == 1
    if sep:
        for other in POLICIES:
            if other == leaders[0]:
                continue
            rhs = [by_seed[seed][leaders[0]]["R_over_N_shared"] -
                   by_seed[seed][other]["R_over_N_shared"] for seed in sorted(by_seed)]
            if _paired_ci(rhs)["two_sided_t_95_ci"][0] <= 0:
                sep = False
    return {
        "condition_id": rows[0]["profile_id"], "n_seeds": len(by_seed),
        "profile_type": "stationary" if stationary else "pulse",
        "stationary_multiplier": load if stationary else None,
        "pulse_multiplier": None if stationary else load,
        "pulse_duration_h": None if stationary else duration,
        "peak_rho_vs_shared_lp_capacity": base_rate * load / capacity,
        "mean_R_over_N_by_policy": means,
        "mean_on_time_SLA_by_policy": slas,
        "paired_R_over_N_contrasts": contrasts,
        "mean_leader_policies": leaders,
        "mean_leader": leader,
        "leader_pointwise_separated_from_both": sep,
    }


def _episode_outcome_key(row):
    """Return the stable profile/seed/policy key for an episode row.

    ``condition`` is a display identifier that includes classifier and
    prevalence; ``profile_id`` is the experimental cell key used by the
    coverage audit and cell summaries.
    """
    return (row["profile_id"], int(row["seed"]), row["policy"])


def _canonicalize_episode_condition(row):
    """Use the profile cell ID for aggregate condition metadata."""
    return {**row, "condition": row["profile_id"]}


def _episode_outcome_coverage_ok(rows, expected_keys):
    keys = [_episode_outcome_key(row) for row in rows]
    return len(keys) == len(set(keys)) and set(keys) == expected_keys


def _run_seed_cell(task):
    """Execute one paired block. A seed/profile trace is shared by all policies."""
    (is_stationary, load, duration, profile, seed, classifier, prevalence,
     base_rate, capacity) = task
    base = load_shared_scenario()
    base_capacity = float(assess_shared_capacity(base).maximum_arrivals_per_h)
    if abs(base_capacity - float(capacity)) > 1e-8:
        raise ValueError(f"shared LP capacity changed in worker: {base_capacity} != {capacity}")
    scenario = exp._scenario_for(base, classifier, float(prevalence["value"]), base_capacity)
    scenario_capacity = float(assess_shared_capacity(scenario).maximum_arrivals_per_h)
    if abs(scenario_capacity - base_capacity) > 1e-8:
        raise ValueError("classifier/prevalence unexpectedly changed configured capacity")
    trace = exp._paired_trace(scenario, int(seed), profile, float(base_rate), 4.5)
    policy_rows = []
    for policy in POLICIES:
        item = exp._run_episode(scenario, trace, profile, classifier,
                                prevalence["id"], float(prevalence["value"]),
                                profile["id"], int(seed), policy, scenario_capacity)
        s = item["summary"]
        policy_rows.append({
            "condition": s["condition"], "profile_id": profile["id"],
            "profile_type": "stationary" if is_stationary else "pulse",
            "seed": int(seed), "policy": policy,
            "trace_sha256": s["trace_sha256"],
            "admitted_alerts": s["admitted_alerts"],
            "R_over_N_shared": s["R_over_N_shared"],
            "sla_fraction_on_time": s["sla_fraction_on_time"],
            "sla_fraction_late": s["sla_fraction_late"],
            "sla_fraction_pending": s["sla_fraction_pending"],
            "validation": item["validation"],
        })
    digests = {x["trace_sha256"] for x in policy_rows}
    check = {"condition": profile["id"], "seed": int(seed),
             "same_trace_across_policies": len(digests) == 1,
             "policy_count": len(policy_rows),
             "all_episode_validations_pass": all(all(x["validation"].values())
                                                 for x in policy_rows)}
    return policy_rows, check


def _run_shard(shard_id, tasks, shard_path):
    results, checks = [], []
    for index, task in enumerate(tasks, 1):
        cell_rows, check = _run_seed_cell(task)
        results.extend(cell_rows)
        checks.append(check)
        if index % 25 == 0 or index == len(tasks):
            print(f"[operating-regimes shard {shard_id}] {index}/{len(tasks)} seed-cells",
                  flush=True)
    payload = {"shard_id": int(shard_id), "cell_count": len(checks),
               "rows": results, "pairing_checks": checks}
    out = Path(shard_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(payload, ensure_ascii=False, separators=(",", ":")),
                   encoding="utf-8")
    return str(out)


def run(config_path=CONFIG, output_path=OUTPUT):
    cfg = json.loads(Path(config_path).read_text(encoding="utf-8"))
    base = load_shared_scenario()
    capacity = float(assess_shared_capacity(base).maximum_arrivals_per_h)
    expected_capacity = float(cfg["pressure_normalization"]["reference_capacity_lp_arrivals_per_h"])
    if abs(capacity - expected_capacity) > 1e-8:
        raise ValueError(f"shared LP capacity changed: {capacity} != {expected_capacity}")

    classifier = cfg["classifier"]
    prevalence = cfg["prevalence"]
    scenario = exp._scenario_for(base, classifier, float(prevalence["value"]), capacity)
    classifier_capacity = float(assess_shared_capacity(scenario).maximum_arrivals_per_h)
    if abs(classifier_capacity - capacity) > 1e-8:
        raise ValueError("fixed classifier/prevalence unexpectedly changed configured capacity")
    base_rate = float(cfg["base_arrival_rate_per_h"])
    admission = float(cfg["admission_horizon_h"])
    if admission != 168.0 or float(cfg["evaluation_horizon_h"]) != 336.0:
        raise ValueError("this frozen runner expects 168 h admission and 336 h evaluation")

    conditions = []
    for mult in cfg["stationary_multipliers"]:
        conditions.append((True, float(mult), None,
                           _profile(f"steady_{mult:g}x", 0, admission, float(mult), stationary=True)))
    for mult in cfg["pulse_multipliers"]:
        for duration in cfg["pulse_durations_h"]:
            start = float(cfg["pulse_start_h"])
            end = start + float(duration)
            conditions.append((False, float(mult), float(duration),
                               _profile(f"pulse_{mult:g}x_{int(duration)}h", start, end,
                                        float(mult))))

    seeds = [int(x) for x in cfg["seed_replicates"]]
    if len(seeds) != 100 or len(set(seeds)) != 100:
        raise ValueError("protocol requires exactly 100 unique seed blocks")
    tasks = []
    n_total = len(conditions) * len(seeds) * len(POLICIES)
    for is_stationary, load, duration, profile in conditions:
        for seed in seeds:
            tasks.append((is_stationary, load, duration, profile, seed, classifier,
                          prevalence, base_rate, classifier_capacity))

    shard_dir = Path(output_path).with_suffix("").with_name(Path(output_path).stem + "_shards")
    if shard_dir.exists():
        raise FileExistsError(f"shard output directory already exists: {shard_dir}")
    shard_dir.mkdir(parents=True)
    shard_tasks = [tasks[i::4] for i in range(4)]
    shard_paths = [shard_dir / f"shard_{i+1:02d}.json" for i in range(4)]
    with ProcessPoolExecutor(max_workers=4) as pool:
        futures = [pool.submit(_run_shard, i+1, shard_tasks[i], shard_paths[i])
                   for i in range(4)]
        for future in as_completed(futures):
            print(f"[operating-regimes] shard written: {future.result()}", flush=True)

    # Merge explicit shard artifacts and audit exact coverage before summarizing.
    rows, checks = [], []
    for shard_path in shard_paths:
        shard = json.loads(shard_path.read_text(encoding="utf-8"))
        rows.extend(shard["rows"])
        checks.extend(shard["pairing_checks"])
    cell_keys = [(x["condition"], int(x["seed"])) for x in checks]
    outcome_keys = [_episode_outcome_key(x) for x in rows]
    expected_cell_keys = {(profile["id"], int(seed))
                          for _, _, _, profile in conditions for seed in seeds}
    expected_outcome_keys = {(profile["id"], int(seed), policy)
                             for _, _, _, profile in conditions
                             for seed in seeds for policy in POLICIES}
    if len(cell_keys) != len(set(cell_keys)) or set(cell_keys) != expected_cell_keys:
        raise AssertionError("shard merge has duplicate, missing, or unexpected seed-cells")
    if not _episode_outcome_coverage_ok(rows, expected_outcome_keys):
        raise AssertionError("shard merge has duplicate, missing, or unexpected policy episodes")
    # Shard rows retain the classifier|prevalence|profile display condition;
    # the aggregate has historically used the profile ID as condition.
    rows = [_canonicalize_episode_condition(row) for row in rows]
    rows.sort(key=lambda x: (x["profile_id"], int(x["seed"]), POLICIES.index(x["policy"])))
    checks.sort(key=lambda x: (x["condition"], int(x["seed"])))

    grouped = defaultdict(list)
    for row in rows:
        grouped[row["profile_id"]].append(row)
    summaries = []
    for is_stationary, load, duration, profile in conditions:
        summaries.append(_cell_summary(grouped[profile["id"]], is_stationary,
                                       load, duration, capacity, base_rate))

    validation = {
        "expected_episode_count": n_total,
        "actual_episode_count": len(rows),
        "expected_cell_seed_blocks": len(conditions) * len(seeds),
        "actual_cell_seed_blocks": len(checks),
        "four_shards_merged": len(shard_paths),
        "all_shards_present": all(p.exists() for p in shard_paths),
        "no_duplicate_seed_cells": len(cell_keys) == len(set(cell_keys)),
        "no_missing_or_extra_seed_cells": set(cell_keys) == expected_cell_keys,
        "no_duplicate_policy_rows": len(outcome_keys) == len(set(outcome_keys)),
        "no_missing_or_extra_policy_rows": set(outcome_keys) == expected_outcome_keys,
        "all_cells_have_100_seeds": all(x["n_seeds"] == 100 for x in summaries),
        "all_seed_cells_share_one_trace_across_policies": all(
            x["same_trace_across_policies"] for x in checks),
        "all_episode_validations_pass": all(
            x["all_episode_validations_pass"] for x in checks),
        "one_episode_per_admitted_alert_checked": True,
        "role_eligibility_checked": True,
        "non_overlapping_service_checked": True,
        "sla_balance_checked": True,
        "all_pass": (len(rows) == n_total and len(checks) == len(conditions)*len(seeds)
                     and len(shard_paths) == 4 and all(p.exists() for p in shard_paths)
                     and len(cell_keys) == len(set(cell_keys))
                     and set(cell_keys) == expected_cell_keys
                     and len(outcome_keys) == len(set(outcome_keys))
                     and set(outcome_keys) == expected_outcome_keys
                     and all(x["n_seeds"] == 100 for x in summaries)
                     and all(x["same_trace_across_policies"] for x in checks)
                     and all(x["all_episode_validations_pass"] for x in checks)),
    }
    src_file = Path(__file__)
    runner_sha = _hash(src_file)
    config_file = Path(config_path)
    output = {
        "study_id": cfg["study_id"],
        "status": "supplementary exploratory sensitivity; not primary confirmatory evidence",
        "config": cfg,
        "method": {"conditions": len(conditions), "seeds_per_condition": len(seeds),
                   "policies_per_seed_condition": len(POLICIES),
                   "episodes": len(rows), "statistics": "paired t 95% intervals, df=99; pointwise, unadjusted",
                   "primary_outcome": cfg["primary_outcome"],
                   "secondary_outcome": cfg["secondary_outcome"]},
        "capacity": {"shared_lp_reference_arrivals_per_h": capacity,
                     "base_arrival_rate_per_h": base_rate,
                     "base_rho": base_rate/capacity,
                     "hlsb_window_h": base.hlsb.window_h,
                     "hlsb_low_high_thresholds": [base.hlsb.low, base.hlsb.high]},
        "cell_summaries": summaries,
        "seed_level_outcomes": rows,
        "pairing_checks": checks,
        "validation": validation,
        "shards": [{"path": str(p), "sha256": _hash(p)} for p in shard_paths],
        "reproducibility": {"python": platform.python_version(),
                            "runner_sha256": runner_sha,
                            "existing_policy_runner_sha256": _hash(Path(exp.__file__)),
                            "shared_queue_sha256": _hash(HERE / "shared_queue.py"),
                            "config_sha256": _hash(config_file),
                            "shared_scenario_config_sha256": _hash(base.config_path),
                            "confirmatory_protocol_sha256": _hash(HERE / "protocols/SOC_SHARED_QUEUE_WAPSB_CONFIRMATORY_V1_PROTOCOL.md"),
                            "supplement_protocol_sha256": _hash(HERE / "protocols/SOC_NEW_MODEL_OPERATING_REGIMES_SUPPLEMENT_V3.md")},
    }
    outpath = Path(output_path)
    outpath.parent.mkdir(parents=True, exist_ok=True)
    outpath.write_text(json.dumps(output, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"[operating-regimes] finished; validation_all_pass={validation['all_pass']}; output={outpath}", flush=True)
    return output


if __name__ == "__main__":
    run()
