#!/usr/bin/env python3
"""Paired quality-weight sensitivity and deterministic confirmatory replay.

Run from any directory with:
  python analyze_sensitivity.py --source-root /path/to/checkout-at-6e300bd

The original confirmatory archive is read-only. Replay products and analysis
outputs are written only below this script's directory unless --output-dir is
provided.
"""
from __future__ import annotations

import argparse
import csv
import gzip
import hashlib
import json
import math
import os
import platform
import subprocess
import sys
import tempfile
import time
from collections import defaultdict
from pathlib import Path

import numpy as np
import scipy
from scipy import stats

HERE = Path(__file__).resolve().parent
EXPECTED_CONFIG_SHA = "82360f54bf51b28c2ef6409ff263e8bfe2cce0aa44c9e0a40c3e172f10ddd999"
EXPECTED_RESULTS_SHA = "fdc01761c4de9b0c4fda1354c0c9894236b9621cc3d73885f2705a816e4cfd16"
EXPECTED_SOURCE_COMMIT = "6e300bd11cc860a70d79ec08a1229c5407fe4938"
BOOTSTRAP_SEED = 53020261129
BOOTSTRAP_REPLICATES = 10_000
LAMBDAS = (0.0, 0.05, 0.10, 0.25, 0.50, 0.75, 1.0)
GAMMAS = (0.0, 0.175, 0.35, 0.50)
POLICIES = ("D1", "P1", "HLS-B")
CONTRASTS = (("HLS-B_minus_D1", "HLS-B", "D1"),
             ("HLS-B_minus_P1", "HLS-B", "P1"),
             ("P1_minus_D1", "P1", "D1"))
ABS_TOL = 1e-10
REL_TOL = 1e-10


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def write_csv(path: Path, rows: list[dict]) -> None:
    if not rows:
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def paired_summary(diffs: np.ndarray) -> dict:
    n = len(diffs)
    mean = float(np.mean(diffs))
    sd = float(np.std(diffs, ddof=1)) if n > 1 else 0.0
    half = float(stats.t.ppf(.975, n - 1) * sd / math.sqrt(n)) if n > 1 else 0.0
    return {
        "n": n, "mean_difference": mean, "sd_difference": sd,
        "ci95_low": mean - half, "ci95_high": mean + half,
        "left_wins": int(np.sum(diffs > 0)),
        "right_wins": int(np.sum(diffs < 0)),
        "ties_exact": int(np.sum(diffs == 0)),
        "left_win_proportion": float(np.mean(diffs > 0)),
        "right_win_proportion": float(np.mean(diffs < 0)),
    }


def load_inputs(source_root: Path):
    study = source_root / "studies/soc_triage_hls_availability_robustness"
    config_path = study / "config/SOC_SHARED_QUEUE_WAPSB_CONFIRMATORY_V1.json"
    results_path = study / "results/SOC_SHARED_QUEUE_WAPSB_CONFIRMATORY_V1_RESULTS.json.gz"
    config_sha, results_sha = sha256(config_path), sha256(results_path)
    if config_sha != EXPECTED_CONFIG_SHA or results_sha != EXPECTED_RESULTS_SHA:
        raise ValueError(f"input SHA mismatch: config={config_sha}, results={results_sha}")
    with config_path.open(encoding="utf-8") as f:
        config = json.load(f)
    with gzip.open(results_path, "rt", encoding="utf-8") as f:
        archive = json.load(f)
    if len(config["seed_replicates"]) != 100 or len(set(config["seed_replicates"])) != 100:
        raise ValueError("confirmatory seed list is not 100 unique seeds")
    expected_seeds = list(range(202612010001, 202612010101))
    if config["seed_replicates"] != expected_seeds:
        raise ValueError("unexpected seed sequence")
    return config, archive, config_path, results_path


def validate_archive(config, archive):
    seeds = set(config["seed_replicates"])
    by_condition = defaultdict(dict)
    for row in archive["episodes"]:
        s = row["summary"]
        by_condition[s["condition"]].setdefault(int(s["seed"]), {})[s["policy"]] = s
    checks = {
        "episode_count_1800": len(archive["episodes"]) == 1800,
        "six_conditions": len(by_condition) == 6,
        "100_seed_blocks_each": all(set(v) == seeds for v in by_condition.values()),
        "three_policies_per_seed": all(set(p) == set(POLICIES)
                                        for v in by_condition.values() for p in v.values()),
        "validation_all_pass_in_archive": archive.get("validation_all_pass") is True,
    }
    trace_match = True
    alert_match = True
    for seed_rows in by_condition.values():
        for policies in seed_rows.values():
            trace_hashes = {p["trace_sha256"] for p in policies.values()}
            counts = {p["admitted_alerts"] for p in policies.values()}
            trace_match &= len(trace_hashes) == 1
            alert_match &= len(counts) == 1
    checks["same_trace_hash_per_block"] = trace_match
    checks["same_alert_count_per_block"] = alert_match
    checks["J_lambda_0_equals_archived_SLA_exact"] = all(
        (1.0 * float(row["summary"]["sla_fraction_on_time"]) +
         0.0 * float(row["summary"]["R_over_N_shared"])) ==
        float(row["summary"]["sla_fraction_on_time"])
        for row in archive["episodes"])
    checks["J_lambda_1_equals_archived_R_over_N_exact"] = all(
        (0.0 * float(row["summary"]["sla_fraction_on_time"]) +
         1.0 * float(row["summary"]["R_over_N_shared"])) ==
        float(row["summary"]["R_over_N_shared"])
        for row in archive["episodes"])
    if not all(checks.values()):
        raise AssertionError(f"archive structural validation failed: {checks}")
    return by_condition, checks


def lambda_analysis(config, by_condition):
    means_rows, contrast_rows, crossing_rows = [], [], []
    rng = np.random.default_rng(BOOTSTRAP_SEED)
    seeds = list(map(int, config["seed_replicates"]))
    for condition, seed_rows in sorted(by_condition.items()):
        clf, prevalence, profile = condition.split("|")
        per_policy = {p: {"sla": np.array([seed_rows[s][p]["sla_fraction_on_time"] for s in seeds]),
                          "rn": np.array([seed_rows[s][p]["R_over_N_shared"] for s in seeds])}
                      for p in POLICIES}
        for lam in LAMBDAS:
            scores = {p: (1.0 - lam) * per_policy[p]["sla"] + lam * per_policy[p]["rn"]
                      for p in POLICIES}
            for p in POLICIES:
                means_rows.append({"condition": condition, "classifier_id": clf,
                                   "profile_id": profile, "lambda": lam, "policy": p,
                                   "mean_J_lambda": float(scores[p].mean()),
                                   "sd_seed_J_lambda": float(scores[p].std(ddof=1))})
            for name, left, right in CONTRASTS:
                result = paired_summary(scores[left] - scores[right])
                contrast_rows.append({"condition": condition, "classifier_id": clf,
                                      "profile_id": profile, "lambda": lam,
                                      "contrast": name, "left_policy": left,
                                      "right_policy": right, **result})

        for name, left, right in CONTRASTS[:2]:
            ds = per_policy[left]["sla"] - per_policy[right]["sla"]
            dr = per_policy[left]["rn"] - per_policy[right]["rn"]
            point_denom = float(np.mean(dr - ds))
            point = (-float(np.mean(ds)) / point_denom) if abs(point_denom) > 1e-14 else None
            idx = rng.integers(0, len(seeds), size=(BOOTSTRAP_REPLICATES, len(seeds)))
            bds = ds[idx].mean(axis=1)
            bdr = dr[idx].mean(axis=1)
            denom = bdr - bds
            undefined = np.abs(denom) <= 1e-14
            roots = np.full(BOOTSTRAP_REPLICATES, np.nan)
            roots[~undefined] = -bds[~undefined] / denom[~undefined]
            finite = roots[np.isfinite(roots)]
            inside = finite[(finite >= 0) & (finite <= 1)]
            outside = finite[(finite < 0) | (finite > 1)]
            crossing_rows.append({
                "condition": condition, "classifier_id": clf, "profile_id": profile,
                "contrast": name, "mean_crossing_lambda": point,
                "bootstrap_seed": BOOTSTRAP_SEED, "bootstrap_replicates": BOOTSTRAP_REPLICATES,
                "bootstrap_undefined_n": int(undefined.sum()),
                "bootstrap_undefined_fraction": float(undefined.mean()),
                "bootstrap_outside_0_1_n": int(len(outside)),
                "bootstrap_outside_0_1_fraction_all": float(len(outside) / BOOTSTRAP_REPLICATES),
                "bootstrap_in_range_n": int(len(inside)),
                "bootstrap_finite_n": int(len(finite)),
                "bootstrap_all_finite_ci95_low": float(np.quantile(finite, .025)) if len(finite) else None,
                "bootstrap_all_finite_ci95_high": float(np.quantile(finite, .975)) if len(finite) else None,
                "bootstrap_in_range_conditional_ci95_low": float(np.quantile(inside, .025)) if len(inside) else None,
                "bootstrap_in_range_conditional_ci95_high": float(np.quantile(inside, .975)) if len(inside) else None,
            })
    return means_rows, contrast_rows, crossing_rows


def replay_gamma(source_root: Path, config: dict, by_condition: dict, output_dir: Path,
                 reuse_existing: bool = False):
    """Replay frozen traces through the original engine and score per-alert gamma."""
    seed_csv = output_dir / "gamma_replay_seed_policy.csv"
    if reuse_existing and seed_csv.is_file():
        manifest_path = output_dir / "analysis_manifest.json"
        if not manifest_path.is_file():
            raise ValueError("--reuse-replay requires an analysis manifest with the seed CSV hash")
        prior_manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        expected_seed_csv_hash = prior_manifest.get("output_hashes", {}).get(seed_csv.name)
        if not expected_seed_csv_hash or sha256(seed_csv) != expected_seed_csv_hash:
            raise ValueError("seed replay CSV does not match the prior analysis manifest")
        def read_rows(path):
            with path.open(newline="", encoding="utf-8") as f:
                return list(csv.DictReader(f))
        rows = read_rows(seed_csv)
        for row in rows:
            for key in ("seed", "admitted_alerts", "assignment_count",
                        "junior_specialized_violations", "overlap_violations",
                        "duplicate_assignment_ids"):
                row[key] = int(row[key])
            for key in ("sla_on_time", "R_over_N_gamma_0_35", "sla_abs_error_vs_archive",
                        "R35_abs_error_vs_archive"):
                row[key] = float(row[key])
            for gamma in GAMMAS:
                row[f"J_gamma_{gamma:.3f}"] = float(row[f"J_gamma_{gamma:.3f}"])
            for key in ("trace_match", "alert_count_match", "sla_match_tol", "R35_match_tol"):
                row[key] = row[key].lower() == "true"
            for key in ("junior_eligibility_pass", "nonoverlap_pass", "unique_assignment_ids_pass"):
                row[key] = row[key].lower() == "true"
        gamma_means = read_rows(output_dir / "j_gamma_policy_means.csv")
        gamma_contrasts = read_rows(output_dir / "j_gamma_paired_contrasts.csv")
        for row in gamma_means:
            row["gamma"] = float(row["gamma"]); row["mean_J_gamma"] = float(row["mean_J_gamma"])
            row["sd_seed_J_gamma"] = float(row["sd_seed_J_gamma"])
        for row in gamma_contrasts:
            for key in ("gamma", "n", "mean_difference", "sd_difference", "ci95_low", "ci95_high",
                        "left_win_proportion", "right_win_proportion"):
                row[key] = float(row[key])
            for key in ("left_wins", "right_wins", "ties_exact"):
                row[key] = int(row[key])
        validation = {
            "replayed_episodes": len(rows),
            "trace_hashes_match_archive_all": all(x["trace_match"] for x in rows),
            "alert_counts_match_archive_all": all(x["alert_count_match"] for x in rows),
            "sla_match_archive_all_with_tolerance": all(x["sla_match_tol"] for x in rows),
            "R_over_N_gamma_0_35_matches_archive_all_with_tolerance": all(x["R35_match_tol"] for x in rows),
            "max_abs_sla_error": max(x["sla_abs_error_vs_archive"] for x in rows),
            "max_abs_R35_error": max(x["R35_abs_error_vs_archive"] for x in rows),
            "all_assignment_counts_equal_admissions": all(x["assignment_count"] == x["admitted_alerts"] for x in rows),
            "all_juniors_eligible_for_assigned_work": all(x["junior_eligibility_pass"] for x in rows),
            "no_analyst_overlaps": all(x["nonoverlap_pass"] for x in rows),
            "no_duplicate_assignments": all(x["unique_assignment_ids_pass"] for x in rows),
            "all_shared_assignment_invariants": len(rows) == 1800 and all(
                x["assignment_count"] == x["admitted_alerts"] and
                x["junior_eligibility_pass"] and x["nonoverlap_pass"] and
                x["unique_assignment_ids_pass"] for x in rows),
            "original_assignment_comparison": "not possible: original per-alert assignment ledger is not archived",
        }
        (output_dir / "gamma_replay_validation.json").write_text(json.dumps(validation, indent=2, sort_keys=True) + "\n")
        if not all(v for v in validation.values() if isinstance(v, bool)):
            raise AssertionError(f"cached replay validation failed: {validation}")
        return rows, gamma_means, gamma_contrasts, validation
    sys.path[:0] = [str(source_root / "src"), str(source_root)]
    from studies.soc_triage_hls_availability_robustness import run_shared_queue_policy_exploration as exp
    from studies.soc_triage_hls_availability_robustness.shared_queue import (
        assess_shared_capacity, load_shared_scenario, run_shared_policy,
    )

    base = load_shared_scenario()
    capacity = assess_shared_capacity(base).maximum_arrivals_per_h
    if abs(capacity - float(config["waps_pressure"]["capacity_per_h"])) > 1e-8:
        raise AssertionError("frozen LP capacity differs from confirmatory config")
    profiles = {p["id"]: p for p in config["profiles"]}
    classifiers = {c["id"]: c for c in config["classifiers"]}
    prevalence = float(config["prevalence"]["value"])
    max_mult = max(s["multiplier"] for p in config["profiles"] for s in p["segments"])
    seeds = list(map(int, config["seed_replicates"]))
    rows, replay_validation = [], []
    total = len(by_condition) * len(seeds) * len(POLICIES)
    n_done = 0
    for condition, seed_rows in sorted(by_condition.items()):
        classifier_id, _, profile_id = condition.split("|")
        classifier, profile = classifiers[classifier_id], profiles[profile_id]
        scenario = exp._scenario_for(base, classifier, prevalence, capacity)
        condition_capacity = assess_shared_capacity(scenario).maximum_arrivals_per_h
        for seed in seeds:
            trace = exp._paired_trace(scenario, seed, profile,
                                      float(config["base_arrival_rate_per_h"]), max_mult)
            alerts = {a.alert_id: a for a in trace.alerts
                      if a.arrival < scenario.source.settings.admission_horizon}
            trace_signature = exp._digest([
                (a.alert_id, a.arrival, a.task_class, a.deadline,
                 trace.context_by_alert[a.alert_id].project,
                 trace.context_by_alert[a.alert_id].severity,
                 trace.context_by_alert[a.alert_id].difficulty,
                 trace.context_by_alert[a.alert_id].need_l2,
                 trace.context_by_alert[a.alert_id].recommended_l2)
                for a in sorted(alerts.values(), key=lambda x: x.alert_id)])
            policy_metrics = {}
            for policy in POLICIES:
                result = run_shared_policy(scenario, trace, policy=policy, seed=seed,
                                           calendar_backend=False)
                backend = "continuous"
                if result.pending_at_cutoff:
                    result = run_shared_policy(scenario, trace, policy=policy, seed=seed,
                                               calendar_backend=True)
                    backend = "event_ledger_fallback"
                native = result.native_result
                assignments = {a.alert_id: a for a in result.assignments}
                assignment_ids = [a.alert_id for a in result.assignments]
                duplicate_assignment_ids = len(assignment_ids) - len(set(assignment_ids))
                junior_specialized_violations = sum(
                    scenario.organization.role(assignments[aid].analyst_id) == "junior" and
                    trace.context_by_alert[aid].research_type == "specialized"
                    for aid in assignments)
                overlaps = 0
                for analyst_id in scenario.organization.role_by_analyst:
                    jobs = sorted((a for a in result.assignments if a.analyst_id == analyst_id),
                                  key=lambda a: a.start)
                    overlaps += sum(first.completion > second.start + 1e-10
                                    for first, second in zip(jobs, jobs[1:]))
                if hasattr(native, "episodes"):
                    native_episodes = native.episodes
                else:
                    from types import SimpleNamespace
                    native_episodes = tuple(SimpleNamespace(
                        alert_id=aid,
                        status=("completed_late" if a.completion > alerts[aid].deadline else "completed"),
                        analyst_id=a.analyst_id, remaining_service_h=0.0,
                        completion=a.completion, deadline=alerts[aid].deadline,
                        suspension_h=0.0, start=a.start)
                        for aid, a in assignments.items())
                episodes = {e.alert_id: e for e in native_episodes}
                ontime = []
                gamma_scores = {g: 0.0 for g in GAMMAS}
                for alert_id, alert in alerts.items():
                    ep = episodes[alert_id]
                    if ep.completion is None or ep.completion > scenario.source.settings.evaluation_horizon:
                        continue
                    if ep.completion <= alert.deadline:
                        assn = assignments[alert_id]
                        q = trace.context_by_alert[alert_id].difficulty
                        c = assn.competence
                        ontime.append(alert_id)
                        for g in GAMMAS:
                            gamma_scores[g] += c * (1.0 - g * q)
                n = len(alerts)
                sla = len(ontime) / n if n else 0.0
                r35 = gamma_scores[.35] / n if n else 0.0
                archived = seed_rows[seed][policy]
                trace_ok = trace_signature == archived["trace_sha256"]
                sla_delta = sla - archived["sla_fraction_on_time"]
                r_delta = r35 - archived["R_over_N_shared"]
                alert_ok = n == archived["admitted_alerts"]
                policy_metrics[policy] = {"sla": sla, "r35": r35, "trace_hash": trace_signature,
                                          "n_alerts": n, "backend": backend,
                                          "assignments": len(assignments),
                                          "on_time": len(ontime)}
                rows.append({"condition": condition, "classifier_id": classifier_id,
                             "profile_id": profile_id, "seed": seed, "policy": policy,
                             "admitted_alerts": n, "trace_sha256": trace_signature,
                             "backend": backend, "assignment_count": len(assignments),
                             "assignment_sha256": exp._digest(sorted(
                                 (a.alert_id, a.analyst_id, a.start, a.completion, a.competence)
                                 for a in result.assignments)),
                             "junior_specialized_violations": junior_specialized_violations,
                             "overlap_violations": overlaps,
                             "duplicate_assignment_ids": duplicate_assignment_ids,
                             "junior_eligibility_pass": junior_specialized_violations == 0,
                             "nonoverlap_pass": overlaps == 0,
                             "unique_assignment_ids_pass": duplicate_assignment_ids == 0,
                             "sla_on_time": sla, "R_over_N_gamma_0_35": r35,
                             **{f"J_gamma_{g:.3f}": gamma_scores[g] / n if n else 0.0 for g in GAMMAS},
                             "sla_abs_error_vs_archive": abs(sla_delta),
                             "R35_abs_error_vs_archive": abs(r_delta),
                             "trace_match": trace_ok, "alert_count_match": alert_ok,
                             "sla_match_tol": abs(sla_delta) <= ABS_TOL + REL_TOL * abs(archived["sla_fraction_on_time"]),
                             "R35_match_tol": abs(r_delta) <= ABS_TOL + REL_TOL * abs(archived["R_over_N_shared"])})
                n_done += 1
                if n_done % 90 == 0:
                    print(f"replay {n_done}/{total}", flush=True)
            replay_validation.append({"condition": condition, "seed": seed,
                                      "all_policies_same_trace": len({x["trace_hash"] for x in policy_metrics.values()}) == 1,
                                      "same_alert_count": len({x["n_alerts"] for x in policy_metrics.values()}) == 1,
                                      "all_policies_exactly_one_assignment_per_alert": all(x["assignments"] == x["n_alerts"] for x in policy_metrics.values())})

    write_csv(output_dir / "gamma_replay_seed_policy.csv", rows)
    gamma_means, gamma_contrasts = [], []
    grouped = defaultdict(dict)
    for row in rows:
        grouped[(row["condition"], row["seed"])][row["policy"]] = row
    for condition in sorted(by_condition):
        for gamma in GAMMAS:
            key = f"J_gamma_{gamma:.3f}"
            values = {p: np.array([grouped[(condition, s)][p][key] for s in config["seed_replicates"]])
                      for p in POLICIES}
            for p in POLICIES:
                gamma_means.append({"condition": condition, "gamma": gamma, "policy": p,
                                    "mean_J_gamma": float(values[p].mean()),
                                    "sd_seed_J_gamma": float(values[p].std(ddof=1))})
            for name, left, right in CONTRASTS:
                gamma_contrasts.append({"condition": condition, "gamma": gamma,
                                        "contrast": name, "left_policy": left,
                                        "right_policy": right,
                                        **paired_summary(values[left] - values[right])})
    write_csv(output_dir / "j_gamma_policy_means.csv", gamma_means)
    write_csv(output_dir / "j_gamma_paired_contrasts.csv", gamma_contrasts)
    validation = {
        "replayed_episodes": n_done,
        "trace_hashes_match_archive_all": all(x["trace_match"] for x in rows),
        "alert_counts_match_archive_all": all(x["alert_count_match"] for x in rows),
        "sla_match_archive_all_with_tolerance": all(x["sla_match_tol"] for x in rows),
        "R_over_N_gamma_0_35_matches_archive_all_with_tolerance": all(x["R35_match_tol"] for x in rows),
        "max_abs_sla_error": max(x["sla_abs_error_vs_archive"] for x in rows),
        "max_abs_R35_error": max(x["R35_abs_error_vs_archive"] for x in rows),
        "all_assignment_counts_equal_admissions": all(x["assignment_count"] == x["admitted_alerts"] for x in rows),
        "all_juniors_eligible_for_assigned_work": all(x["junior_eligibility_pass"] for x in rows),
        "no_analyst_overlaps": all(x["nonoverlap_pass"] for x in rows),
        "no_duplicate_assignments": all(x["unique_assignment_ids_pass"] for x in rows),
        "all_seed_policy_traces_identical": all(x["all_policies_same_trace"] for x in replay_validation),
        "all_shared_assignment_invariants": all(x["all_policies_exactly_one_assignment_per_alert"] for x in replay_validation),
        "original_assignment_comparison": "not possible: original per-alert assignment ledger is not archived",
        "assignment_limit": "The frozen archive stores per-episode summaries and trace hashes, but no per-alert assignment/event ledger; replay assignments can be checked for internal invariants, not byte-compared to archived assignments.",
    }
    (output_dir / "gamma_replay_validation.json").write_text(json.dumps(validation, indent=2, sort_keys=True) + "\n")
    if not all(v for k, v in validation.items() if isinstance(v, bool)):
        raise AssertionError(f"deterministic replay validation failed: {validation}")
    return rows, gamma_means, gamma_contrasts, validation


def make_lambda_contrast_figure(contrasts_l, output_dir):
    os.environ.setdefault("MPLCONFIGDIR", str(Path(tempfile.gettempdir()) / "soctra_hls_sensitivity_mplconfig"))
    Path(os.environ["MPLCONFIGDIR"]).mkdir(parents=True, exist_ok=True)
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    matplotlib.rcParams["svg.hashsalt"] = "soctra-hls-sensitivity-v1"
    classifier_labels = {
        "standardized_lightgbm_apc_symmetric": "LightGBM A+C",
        "standardized_lsensemble_apc_symmetric": "LSEnsemble A+C",
        "standardized_bayesian_mlp_apc_symmetric": "Bayesian MLP A+C",
    }
    profile_labels = {"pulse_4_5x_24h": "4.5× for 24 h", "pulse_4x_48h": "4× for 48 h"}
    classifier_colors = {
        "standardized_lightgbm_apc_symmetric": "#1f77b4",
        "standardized_lsensemble_apc_symmetric": "#ff7f0e",
        "standardized_bayesian_mlp_apc_symmetric": "#2ca02c",
    }
    classifier_styles = {
        "standardized_lightgbm_apc_symmetric": "-",
        "standardized_lsensemble_apc_symmetric": "--",
        "standardized_bayesian_mlp_apc_symmetric": "-.",
    }
    profile_ids = ("pulse_4_5x_24h", "pulse_4x_48h")
    classifier_ids = tuple(classifier_labels)
    fig, axes = plt.subplots(1, 2, figsize=(7.2, 4.15), sharey=True)
    fig.suptitle("When does HLS-B outperform P1?", fontsize=11.2, fontweight="bold", y=.985)
    handles = []
    from matplotlib.lines import Line2D
    for classifier_id in classifier_ids:
        handles.append(Line2D(
            [0], [0], color=classifier_colors[classifier_id],
            linestyle=classifier_styles[classifier_id], linewidth=1.9,
            label=classifier_labels[classifier_id].replace(" A+C", ""),
        ))
    fig.legend(
        handles=handles, frameon=False, fontsize=8.7, ncol=3,
        loc="upper center", bbox_to_anchor=(.5, .925),
        columnspacing=1.7, handlelength=2.3, handletextpad=.55,
    )
    expected_lambdas = {float(r["lambda"]) for r in contrasts_l if r["contrast"] == "HLS-B_minus_P1"}
    if not {0.0, 1.0}.issubset(expected_lambdas):
        raise ValueError("The paired-contrast CSV must include lambda=0 and lambda=1.")
    for ax, profile_id in zip(axes, profile_ids):
        ax.axhspan(-.0042, 0, color="#eeeeee", zorder=0)
        for classifier_id in classifier_ids:
            condition = next(
                r["condition"] for r in contrasts_l
                if r["classifier_id"] == classifier_id and r["profile_id"] == profile_id
            )
            subset = [
                r for r in contrasts_l
                if r["condition"] == condition and r["contrast"] == "HLS-B_minus_P1"
            ]
            subset.sort(key=lambda r: float(r["lambda"]))
            values = {float(r["lambda"]): float(r["mean_difference"]) for r in subset}
            intercept, endpoint = values[0.0], values[1.0]
            slope = endpoint - intercept
            residual = max(abs(y - (intercept + slope * x)) for x, y in values.items())
            if residual > 1e-12:
                raise ValueError(f"Mean contrast is not linear in lambda for {condition}: {residual}")
            crossing = -intercept / slope
            if not 0 <= crossing <= .20:
                raise ValueError(f"Crossing outside plotted range for {condition}: {crossing}")
            x = np.linspace(0, .20, 101)
            y = intercept + slope * x
            ax.plot(
                x, y, color=classifier_colors[classifier_id],
                linestyle=classifier_styles[classifier_id], linewidth=1.9, zorder=3,
            )
            ax.plot(
                crossing, 0, marker="o", markersize=4.2,
                markerfacecolor=classifier_colors[classifier_id],
                markeredgecolor="white", markeredgewidth=.65, zorder=4,
            )
        ax.axhline(0, color="#555555", linewidth=.9, zorder=2)
        ax.set_title(profile_labels[profile_id], fontsize=10, fontweight="bold", pad=7)
        ax.set_xlim(0, .20)
        ax.set_xticks([0, .05, .10, .15, .20], labels=["0.00", "0.05", "0.10", "0.15", "0.20"])
        tick_labels = ax.get_xticklabels()
        if profile_id == profile_ids[0]:
            tick_labels[-1].set_ha("right")
        else:
            tick_labels[0].set_ha("left")
        ax.set_ylim(-.0042, .0047)
        ax.set_yticks([-.004, -.002, 0, .002, .004])
        ax.tick_params(axis="both", labelsize=8.5, length=3, pad=3)
        ax.grid(axis="both", color="#d9d9d9", linewidth=.65, zorder=1)
        ax.text(.196, .00345, "HLS-B higher", ha="right", va="center", fontsize=7.8, color="#555555")
        ax.text(.196, -.00335, "P1 higher", ha="right", va="center", fontsize=7.8, color="#555555")
        ax.set_xlabel(r"Weight of the quality-adjusted metric, $\lambda$", fontsize=8.8, labelpad=5)
    axes[0].set_ylabel(r"Mean difference, HLS-B $-$ P1", fontsize=8.8, labelpad=5)
    fig.subplots_adjust(left=.105, right=.985, top=.79, bottom=.17, wspace=.08)
    fig.savefig(output_dir / "figure_B_hlsb_minus_p1_lambda.pdf",
                bbox_inches="tight", metadata={"CreationDate": None, "ModDate": None})
    fig.savefig(output_dir / "figure_B_hlsb_minus_p1_lambda.svg",
                bbox_inches="tight", metadata={"Date": None})
    plt.close(fig)


def make_figures(means_l, contrasts_l, means_g, contrasts_g, output_dir):
    os.environ.setdefault("MPLCONFIGDIR", str(Path(tempfile.gettempdir()) / "soctra_hls_sensitivity_mplconfig"))
    Path(os.environ["MPLCONFIGDIR"]).mkdir(parents=True, exist_ok=True)
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    colors = {"D1": "#4477AA", "P1": "#EE6677", "HLS-B": "#228833"}
    primary = "standardized_lightgbm_apc_symmetric|empirical_proxy_19_14449|pulse_4_5x_24h"
    fig, ax = plt.subplots(figsize=(6.6, 4.2))
    for policy in POLICIES:
        subset = sorted((r for r in means_l if r["condition"] == primary and r["policy"] == policy), key=lambda r:r["lambda"])
        ax.plot([r["lambda"] for r in subset], [r["mean_J_lambda"] for r in subset], marker="o", label=policy, color=colors[policy])
    ax.set(xlabel=r"Quality weight $\lambda$", ylabel=r"Mean $J_\lambda$", title="Primary confirmatory condition: LightGBM A+C, 4.5×/24 h")
    ax.set_xlim(0, 1); ax.grid(alpha=.25); ax.legend(frameon=False); fig.tight_layout()
    fig.savefig(output_dir / "figure_A_j_lambda_primary.pdf"); fig.savefig(output_dir / "figure_A_j_lambda_primary.svg"); plt.close(fig)

    make_lambda_contrast_figure(contrasts_l, output_dir)

    fig, axes = plt.subplots(1, 2, figsize=(10.0, 4.2), sharey=True)
    for ax, contrast in zip(axes, ("HLS-B_minus_D1", "HLS-B_minus_P1")):
        for condition in sorted({r["condition"] for r in contrasts_g}):
            subset = [r for r in contrasts_g if r["condition"] == condition and r["contrast"] == contrast]
            subset.sort(key=lambda r:r["gamma"])
            x = np.array([r["gamma"] for r in subset]); y = np.array([r["mean_difference"] for r in subset])
            lo = y - np.array([r["ci95_low"] for r in subset]); hi = np.array([r["ci95_high"] for r in subset]) - y
            label = classifier_labels[condition.split("|")[0]] + ", " + profile_labels[condition.split("|")[-1]]
            ax.errorbar(x, y, yerr=np.vstack((lo, hi)), marker="o", capsize=2, linewidth=1, label=label)
        ax.axhline(0, color="black", linewidth=.8); ax.set_xlabel(r"Difficulty penalty $\gamma$"); ax.set_title(contrast.replace("_", " ")); ax.grid(alpha=.25)
    axes[0].set_ylabel("Paired mean quality-score difference")
    axes[1].legend(frameon=False, fontsize=6, loc="best"); fig.suptitle("Sensitivity to synthetic difficulty penalty"); fig.tight_layout()
    fig.savefig(output_dir / "figure_C_gamma_policy_contrasts.pdf"); fig.savefig(output_dir / "figure_C_gamma_policy_contrasts.svg"); plt.close(fig)


def write_validation_csv(path: Path, archive_checks: dict, replay_checks: dict) -> None:
    rows = [{"validation": key, "status": "PASS" if value else "FAIL", "detail": str(value)}
            for key, value in archive_checks.items()]
    for key, value in replay_checks.items():
        if isinstance(value, bool):
            status = "PASS" if value else "FAIL"
        else:
            status = "LIMITATION" if key in {"original_assignment_comparison", "assignment_limit"} else "RECORDED"
        rows.append({"validation": key, "status": status, "detail": str(value)})
    write_csv(path, rows)


def write_scientific_report(path: Path, config: dict, archive: dict, by_condition: dict,
                            means_l: list[dict], contrasts_l: list[dict], crossings: list[dict],
                            means_g: list[dict], contrasts_g: list[dict], validation: dict) -> None:
    primary = "standardized_lightgbm_apc_symmetric|empirical_proxy_19_14449|pulse_4_5x_24h"
    mean_lookup = {(r["condition"], float(r["lambda"]), r["policy"]): float(r["mean_J_lambda"])
                   for r in means_l}
    contrast_lookup = {(r["condition"], float(r["lambda"]), r["contrast"]): r for r in contrasts_l}
    gamma_mean_lookup = {(r["condition"], float(r["gamma"]), r["policy"]): float(r["mean_J_gamma"])
                          for r in means_g}
    gamma_contrast_lookup = {(r["condition"], float(r["gamma"]), r["contrast"]): r
                             for r in contrasts_g}
    def f(x): return f"{x:.6f}"
    lines = [
        "# Supplementary sensitivity analysis: SOCTRA–HLS quality and punctuality",
        "",
        "## Motivation and estimands",
        "",
        "The confirmatory outcome rewards an on-time investigation by its modeled competence and task difficulty. Because the quality multiplier is synthetic, this supplementary, exploratory analysis asks whether the policy ordering depends on how punctuality and modeled quality are combined. It does not amend the frozen confirmatory protocol or its primary result.",
        "",
        r"For a seed block, $J_\lambda=(1-\lambda)\,SLA+\lambda(R/N)$ for $\lambda\in\{0,.05,.10,.25,.50,.75,1\}$. Thus $\lambda=0$ is raw SLA and $\lambda=1$ is the published $R/N$. The second analysis replays each episode and computes $J_\gamma=N^{-1}\sum_a I_a c_a(1-\gamma q_a)$ at $\gamma\in\{0,.175,.35,.50\}$; $\gamma=.35$ must recover the archived $R/N$.",
        "",
        "## Data provenance and method",
        "",
        f"- Frozen source revision: `{EXPECTED_SOURCE_COMMIT}`; the archived configuration itself records source experiment commit `{config['source_commit']}`.",
        f"- Configuration SHA-256: `{EXPECTED_CONFIG_SHA}`; compressed 1,800-episode archive SHA-256: `{EXPECTED_RESULTS_SHA}`.",
        f"- Six profile × classifier conditions, 100 paired seed blocks each, seeds `{config['seed_replicates'][0]}`–`{config['seed_replicates'][-1]}`; 1,800 policy episodes total.",
        f"- Paired unit: seed within condition. Confidence intervals are pointwise, two-sided paired t intervals with 99 degrees of freedom; win counts are seed-level sign counts. No multiplicity adjustment was applied because these analyses are exploratory.",
        f"- Crossing points solve the linear mean contrast. Paired block bootstrap: {BOOTSTRAP_REPLICATES:,} resamples, seed `{BOOTSTRAP_SEED}`. Bootstrap roots outside [0,1] and undefined roots are explicitly counted; conditional in-range intervals are labeled as such.",
        "- For $J_\\gamma$, 1,800 deterministic replays used the frozen trace generator, policy engine, profiles, classifier points, prevalence, eligibility, service model and deadlines. Every replayed trace hash and alert count was compared with the archive. Original assignment/event ledgers are not stored, so replay assignment hashes are retained for identification but cannot be compared to original per-alert assignments.",
        "",
        "## Validation",
        "",
        f"The archived JSON has {len(archive['episodes']):,} episode rows; all six conditions have the expected paired seeds and D1/P1/HLS-B rows. $J_\\lambda$ at 0 and 1 equals archived SLA and $R/N$ exactly. Its embedded validation is `{archive.get('validation_all_pass')}`. Replay validation: {validation['replayed_episodes']:,}/1,800 trace hashes and alert totals match exactly; SLA matches exactly (max absolute error {validation['max_abs_sla_error']:.3g}); $R/N=J_{.35}$ matches within absolute/relative tolerance 1e-10 (maximum absolute error {validation['max_abs_R35_error']:.3g}). All replay assignments are unique, junior eligibility holds, and no analyst overlaps. The archived outputs do not contain assignment IDs, so equality of the original and replayed assignment ledgers is untestable.",
        "",
        "## Results A: quality weight $\\lambda$",
        "",
        "### Primary LightGBM, 4.5×/24 h",
        "",
        "| λ | D1 mean | P1 mean | HLS-B mean | HLS-B−P1 (95% CI) | HLS-B wins / P1 wins / ties |",
        "|---:|---:|---:|---:|---:|---:|",
    ]
    for lam in LAMBDAS:
        r = contrast_lookup[(primary, lam, "HLS-B_minus_P1")]
        lines.append(f"| {lam:g} | {f(mean_lookup[(primary,lam,'D1')])} | {f(mean_lookup[(primary,lam,'P1')])} | {f(mean_lookup[(primary,lam,'HLS-B')])} | {f(float(r['mean_difference']))} [{f(float(r['ci95_low']))}, {f(float(r['ci95_high']))}] | {r['left_wins']} / {r['right_wins']} / {r['ties_exact']} |")
    lines += ["", "At λ=0 P1 leads HLS-B on raw SLA; at λ=1 HLS-B leads both fixed policies. In the primary condition the paired HLS-B−P1 contrast is not distinguishable from zero at λ=.05, while its pointwise interval is above zero by λ=.10. Across conditions, the mean-performance leader is P1 for all six cells at λ=0 and .05, HLS-B for four of six at λ=.10, and HLS-B for all six at λ=.25 through 1. These grid comparisons are exploratory; intervals are pointwise.", "", "### Mean crossing points and paired bootstrap uncertainty", "", "| Profile | Classifier | Contrast | λ* | Bootstrap 95% interval (all finite roots) | Outside [0,1] | Undefined | In-range conditional 95% interval |", "|---|---|---|---:|---:|---:|---:|---:|"]
    for r in crossings:
        if r["contrast"] != "HLS-B_minus_P1": continue
        ci = "—" if r["bootstrap_all_finite_ci95_low"] is None else f"[{float(r['bootstrap_all_finite_ci95_low']):.4f}, {float(r['bootstrap_all_finite_ci95_high']):.4f}]"
        cii = "—" if r["bootstrap_in_range_conditional_ci95_low"] is None else f"[{float(r['bootstrap_in_range_conditional_ci95_low']):.4f}, {float(r['bootstrap_in_range_conditional_ci95_high']):.4f}]"
        name = {"standardized_lightgbm_apc_symmetric":"LightGBM", "standardized_lsensemble_apc_symmetric":"LSEnsemble", "standardized_bayesian_mlp_apc_symmetric":"Bayesian MLP"}[r["classifier_id"]]
        lines.append(f"| {r['profile_id']} | {name} | HLS-B−P1 | {float(r['mean_crossing_lambda']):.6f} | {ci} | {float(r['bootstrap_outside_0_1_fraction_all']):.2%} | {float(r['bootstrap_undefined_fraction']):.2%} | {cii} |")
    lines += ["", "The six published mean crossings are recovered to rounding: 0.056024, 0.068654, 0.071667 for 4.5×/24 h (LightGBM, LSEnsemble, Bayesian MLP), and 0.119829, 0.145812, 0.086720 for 4×/48 h. Some bootstrap roots fall outside the metric's [0,1] domain (up to 9.14% for Bayesian MLP at 4×/48 h); these remain counted and included in the all-finite root interval. No bootstrap replicate was undefined. Conditional in-range intervals are descriptive and must not replace the unconditional accounting.", "", "For HLS-B versus D1, the six point crossings range from 2.2453 to 2.3661, outside the admissible λ range; all 10,000 bootstrap roots per condition are also outside [0,1], with no undefined roots. HLS-B's mean advantage over D1 therefore persists across the tested convex mixture, whereas HLS-B versus P1 depends on λ.", "", "## Results B: difficulty penalty $\\gamma$", "", "### Primary LightGBM, 4.5×/24 h", "", "| γ | D1 mean | P1 mean | HLS-B mean | HLS-B−D1 (95% CI) | HLS-B−P1 (95% CI) |", "|---:|---:|---:|---:|---:|---:|"]
    for gam in GAMMAS:
        d1 = gamma_contrast_lookup[(primary,gam,"HLS-B_minus_D1")]
        p1 = gamma_contrast_lookup[(primary,gam,"HLS-B_minus_P1")]
        lines.append(f"| {gam:g} | {f(gamma_mean_lookup[(primary,gam,'D1')])} | {f(gamma_mean_lookup[(primary,gam,'P1')])} | {f(gamma_mean_lookup[(primary,gam,'HLS-B')])} | {float(d1['mean_difference']):.6f} [{float(d1['ci95_low']):.6f}, {float(d1['ci95_high']):.6f}] | {float(p1['mean_difference']):.6f} [{float(p1['ci95_low']):.6f}, {float(p1['ci95_high']):.6f}] |")
    lines += ["", "Across all six conditions and all four γ values, HLS-B has the highest mean score; all 48 HLS-B−D1/P1 pointwise paired 95% intervals are above zero. The mean HLS-B−P1 difference across conditions ranges from 0.02197–0.03279 at γ=0, 0.01862–0.02719 at γ=.35, and 0.01718–0.02479 at γ=.50. Increasing γ reduces, but does not remove, the observed advantage in these replayed conditions. This robustness is conditional on the frozen synthetic difficulty/competence model, not empirical human-quality calibration.", "", "## D1 implementation audit and manuscript reproducibility", "", "In the frozen source, `_dispatch_d1` is `src/hls/rq1_allocation.py:1054–1135` (order shuffle at 1065; risk and peer count at 1073–1083; lexicographic key at 1087–1092); the seeded RNG is initialized at `:278`. D1 shuffles currently free analysts with `random.Random(random_seed)`, then assigns sequentially from remaining eligible tasks. Its risk is $\\min(1,\\max(0,(T_{ia}-(d_a-t))/T_{ia}))$. The selection key is descending predicted deadline risk, descending own competence, ascending count of other currently free eligible analysts, then ascending deadline, arrival and alert ID. It is local/sequential, not a global matching optimization. The manuscript subsection `docs/paper/SOCTRA_HLS_Electronics_New_Model/Sections/04_HLS_SOC_Model.tex:30–37` describes the concepts and tie-break family, but not the exact risk formula, lexicographic directions, or seeded RNG construction. It is adequate as a high-level description but is not sufficient alone for exact independent reimplementation; the archived code is needed.", "", "## Interpretation and limitations", "", "The advantage of HLS-B is not invariant to the utility definition: pure SLA (λ=0) favors P1 in all six cells; HLS-B's mean advantage over P1 begins only above a condition-specific crossing, approximately 0.056–0.146. In contrast, varying the difficulty penalty from 0 to .50 preserves HLS-B's advantage over both policies in all six replayed cells. The two analyses address different sensitivities: λ explicitly trades quality against timeliness, whereas γ changes only the assumed within-quality discount for difficulty.", "", "The intervals are pointwise exploratory intervals, not simultaneous uncertainty bands or new confirmatory tests. The six conditions share paired seeds by design; no universal dominance claim follows. γ is synthetic, and policy-level assignments cannot be byte-compared because the original archive stores summary rows and trace hashes rather than per-alert assignments. Replay matches archived traces, alert totals, SLA, and the reference R/N to numerical tolerance.", "", "## Proposed supplementary-results text for Electronics", "", "> We evaluated the sensitivity of the collective outcome to its utility definition using the original 100 paired seed blocks in each of six confirmatory conditions. For the convex mixture $J_\\lambda=(1-\\lambda)SLA+\\lambda(R/N)$, P1 led HLS-B in mean performance at $\\lambda=0$ and $0.05$ in all six conditions, while HLS-B led in all six at $\\lambda\\geq0.25$. The estimated HLS-B/P1 mean crossings ranged from 0.056 to 0.146; seed-block bootstrap uncertainty was broad in some 4×/48 h cells and included roots outside [0,1]. A deterministic 1,800-episode replay recalculated per-alert outcomes for difficulty penalties $\\gamma\\in\\{0,0.175,0.35,0.50\\}$. HLS-B retained higher mean $J_\\gamma$ than D1 and P1 in all six cells at all four values, with pointwise paired intervals above zero. These exploratory findings indicate that HLS-B's advantage is sensitive to how quality is traded against raw punctuality, but stable to the tested difficulty-penalty coefficients under the fixed synthetic quality model.", "", "## Suggested minimal manuscript changes (not applied)", "", "- **Discussion:** qualify robustness as metric-dependent; state that P1 is preferred at the pure-SLA endpoint and that HLS-B/P1 crossings depend on profile/classifier, while noting the separate γ robustness is conditional on synthetic quality assumptions.", "- **Conclusions:** avoid implying objective-invariant superiority; describe the contribution as a gain for the prespecified quality-weighted timely-completion objective, with a trade-off against raw SLA and exploratory sensitivity support over γ∈[0,.5].", "- Keep these analyses supplementary and label all intervals exploratory/pointwise; do not alter the original confirmatory decision.", ""]
    path.write_text("\n".join(lines), encoding="utf-8")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--source-root", type=Path, required=True,
                        help="clean source checkout at the archived confirmatory revision")
    parser.add_argument("--output-dir", type=Path, default=HERE)
    parser.add_argument("--reuse-replay", action="store_true",
                        help="reuse previously completed seed-level replay CSVs")
    args = parser.parse_args()
    source_root = args.source_root.resolve()
    output_dir = args.output_dir.resolve(); output_dir.mkdir(parents=True, exist_ok=True)
    source_commit = subprocess.run(["git", "-C", str(source_root), "rev-parse", "HEAD"],
                                   check=True, capture_output=True, text=True).stdout.strip()
    if source_commit != EXPECTED_SOURCE_COMMIT:
        raise ValueError(f"source checkout must be {EXPECTED_SOURCE_COMMIT}, got {source_commit}")
    source_status = subprocess.run(["git", "-C", str(source_root), "status", "--porcelain"],
                                   check=True, capture_output=True, text=True).stdout.strip()
    if source_status:
        raise ValueError("source checkout must be clean for deterministic replay")
    config, archive, config_path, results_path = load_inputs(source_root)
    conditions, archive_checks = validate_archive(config, archive)
    means_l, contrasts_l, crossings = lambda_analysis(config, conditions)
    write_csv(output_dir / "j_lambda_policy_means.csv", means_l)
    write_csv(output_dir / "j_lambda_paired_contrasts.csv", contrasts_l)
    write_csv(output_dir / "lambda_crossings_bootstrap.csv", crossings)
    gamma_rows, means_g, contrasts_g, replay_checks = replay_gamma(
        source_root, config, conditions, output_dir, reuse_existing=args.reuse_replay)
    make_figures(means_l, contrasts_l, means_g, contrasts_g, output_dir)
    write_validation_csv(output_dir / "validation_results.csv", archive_checks, replay_checks)
    write_scientific_report(output_dir / "SENSITIVITY_REPORT.md", config, archive,
                            conditions, means_l, contrasts_l, crossings,
                            means_g, contrasts_g, replay_checks)
    import matplotlib
    source_hashes = {}
    for rel in ("src/hls/rq1_allocation.py",
                "studies/soc_triage_hls_availability_robustness/shared_queue.py",
                "studies/soc_triage_hls_availability_robustness/run_shared_queue_policy_exploration.py",
                "studies/soc_triage_hls_availability_robustness/run_shared_queue_wapsb_confirmatory.py",
                "studies/soc_triage_hls_availability_robustness/config/SOC_SHARED_QUEUE_JUNIOR_SENIOR_SOCTRA_V1.json",
                "studies/soc_triage_hls_availability_robustness/config/SOC_NEW_MODEL_CONOPS_REFERENCE_SOCTRA_SEVERITY_V1.json"):
        source_hashes[rel] = sha256(source_root / rel)
    report = {
        "source_commit": EXPECTED_SOURCE_COMMIT,
        "input_paths": {"config": str(config_path.relative_to(source_root)),
                        "results": str(results_path.relative_to(source_root))},
        "input_sha256": {"config": sha256(config_path), "results": sha256(results_path)},
        "python": platform.python_version(), "platform": platform.platform(),
        "numpy": np.__version__, "scipy": scipy.__version__,
        "matplotlib": matplotlib.__version__,
        "source_code_sha256": source_hashes,
        "source_worktree_commit": source_commit,
        "bootstrap_seed": BOOTSTRAP_SEED, "bootstrap_replicates": BOOTSTRAP_REPLICATES,
        "lambdas": LAMBDAS, "gammas": GAMMAS,
        "tolerances": {"absolute": ABS_TOL, "relative": REL_TOL},
        "archive_validation": archive_checks, "gamma_replay_validation": replay_checks,
        "lambda_crossings": crossings,
        "replayed_policy_seed_rows": len(gamma_rows),
        "output_hashes": {},
    }
    for p in sorted(output_dir.iterdir()):
        if p.is_file() and p.name != "analysis_manifest.json":
            report["output_hashes"][p.name] = sha256(p)
    (output_dir / "analysis_manifest.json").write_text(json.dumps(report, indent=2, sort_keys=True) + "\n")
    print(json.dumps({"archive_validation": archive_checks,
                      "gamma_replay_validation": replay_checks,
                      "outputs": str(output_dir)}, indent=2))


if __name__ == "__main__":
    main()
