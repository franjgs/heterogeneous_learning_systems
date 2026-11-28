"""Run the preregistered, paired shared-queue WAPS confirmation study."""
from __future__ import annotations

from collections import defaultdict
from hashlib import sha256
import gzip
import json
from pathlib import Path
import shutil
import statistics
import sys
import tempfile

import numpy as np
from scipy import stats

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from studies.soc_triage_hls_availability_robustness import run_shared_queue_policy_exploration as exploration


HERE = Path(__file__).resolve().parent
CONFIG_PATH = HERE / "config/SOC_SHARED_QUEUE_WAPSB_CONFIRMATORY_V1.json"
PROTOCOL_PATH = HERE / "protocols/SOC_SHARED_QUEUE_WAPSB_CONFIRMATORY_V1_PROTOCOL.md"
OUTPUT_PATH = HERE / "results/SOC_SHARED_QUEUE_WAPSB_CONFIRMATORY_V1_RESULTS.json.gz"
ANALYSIS_PATH = HERE / "results/SOC_SHARED_QUEUE_WAPSB_CONFIRMATORY_V1_ANALYSIS.json"
MANIFEST_PATH = HERE / "results/SOC_SHARED_QUEUE_WAPSB_CONFIRMATORY_V1_MANIFEST.json"
POLICIES = ("D1", "P1", "HLS-B")
T_CONTRASTS = (("HLSB_minus_D1", "HLS-B", "D1"),
               ("HLSB_minus_P1", "HLS-B", "P1"),
               ("P1_minus_D1", "P1", "D1"))


def _sha256(path: Path) -> str:
    h = sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def _visit_seed_values(value, targets, found):
    if isinstance(value, dict):
        for key, child in value.items():
            try:
                seed = int(key)
                if seed in targets:
                    found.add(seed)
            except (ValueError, TypeError):
                pass
            _visit_seed_values(child, targets, found)
    elif isinstance(value, list):
        for child in value:
            _visit_seed_values(child, targets, found)
    elif isinstance(value, (int, str)):
        try:
            seed = int(value)
            if seed in targets:
                found.add(seed)
        except (ValueError, TypeError):
            pass


def _verify_seed_independence(seeds):
    targets = set(map(int, seeds))
    found, scanned = set(), []
    excluded = {OUTPUT_PATH.resolve(), ANALYSIS_PATH.resolve(), MANIFEST_PATH.resolve()}
    studies_root = HERE.parent
    result_dirs = sorted(p for p in studies_root.rglob("results") if p.is_dir())
    result_paths = []
    for result_dir in result_dirs:
        result_paths.extend(result_dir.rglob("*.json"))
        result_paths.extend(result_dir.rglob("*.json.gz"))
    for path in sorted(set(result_paths)):
        if path.resolve() in excluded:
            continue
        try:
            opener = gzip.open if path.name.endswith(".gz") else open
            with opener(path, "rt", encoding="utf-8") as stream:
                _visit_seed_values(json.load(stream), targets, found)
            scanned.append(str(path.relative_to(studies_root)))
        except (json.JSONDecodeError, UnicodeDecodeError):
            continue
    if found:
        raise ValueError(f"confirmatory seeds already occur in prior artifacts: {sorted(found)}")
    return {"result_artifacts_scanned": scanned, "exact_collisions": []}


def _runtime_config(config):
    prevalence_id = "empirical_proxy_19_14449"
    return {
        "schema_version": config["schema_version"],
        "study_id": config["study_id"],
        "seed_replicates": config["seed_replicates"],
        "admission_horizon_h": config["admission_horizon_h"],
        "evaluation_horizon_h": config["evaluation_horizon_h"],
        "base_arrival_rate_per_h": config["base_arrival_rate_per_h"],
        "policies": config["policies"],
        "classifiers": config["classifiers"],
        "prevalence_scenarios": [{"id": prevalence_id,
                                  "value": config["prevalence"]["value"],
                                  "status": config["prevalence"]["interpretation"]}],
        "demand_profiles": config["profiles"],
        "design": {
            "full_factorial_prevalence_id": prevalence_id,
            "full_factorial_profiles": [x["id"] for x in config["profiles"]],
            "higher_prevalence_ids": [], "higher_prevalence_profiles": [],
            "replications_per_condition": len(config["seed_replicates"]),
            "paired_common_random_numbers": "same marked trace and environmental realization across D1, P1, HLS-B for every seed x profile x classifier",
            "confirmatory": True,
        },
        "hlsb_pressure_normalization": {
            "source_capacity_per_h": 15.0,
            "shared_capacity_lp_reference_per_h": config["waps_pressure"]["capacity_per_h"],
            "formula": "observed trailing-window arrival rate / shared LP max assignable arrival rate",
        },
        "primary_metric": config["primary_metric"],
    }


def _describe(values):
    values = [float(x) for x in values if x is not None]
    return {"n": len(values), "mean": statistics.fmean(values) if values else None,
            "sd": statistics.stdev(values) if len(values) > 1 else (0.0 if values else None)}


def _paired_stats(differences, comparator_mean, bootstrap_indices):
    x = np.asarray(differences, dtype=float)
    n = len(x)
    mean = float(np.mean(x))
    sd = float(np.std(x, ddof=1)) if n > 1 else 0.0
    sem = sd / np.sqrt(n) if n else 0.0
    if sem == 0.0:
        t_stat = None
        p_one_sided = 0.0 if mean > 0 else (1.0 if mean <= 0 else None)
        ci = [mean, mean]
        cohen_dz = None
    else:
        t_stat = mean / sem
        p_one_sided = float(stats.t.sf(t_stat, df=n - 1))
        half = float(stats.t.ppf(.975, df=n - 1) * sem)
        ci = [mean - half, mean + half]
        cohen_dz = mean / sd
    bootstrap_means = np.mean(x[bootstrap_indices], axis=1)
    bootstrap_ci = np.quantile(bootstrap_means, [.025, .975]).tolist()
    return {
        "n_paired_seeds": n, "mean_difference": mean, "sd_difference": sd,
        "paired_t_statistic": float(t_stat) if t_stat is not None else None,
        "one_sided_p_value": p_one_sided,
        "two_sided_t_95_ci": ci,
        "relative_effect_percent_of_comparator_mean":
            (100 * mean / comparator_mean) if comparator_mean else None,
        "cohen_dz_paired": float(cohen_dz) if cohen_dz is not None else None,
        "paired_seed_differences": x.tolist(),
        "bootstrap_percentile_95_ci": bootstrap_ci,
    }


def _holm(p_values):
    ordered = sorted(enumerate(p_values), key=lambda item: item[1])
    adjusted = [None] * len(p_values)
    running = 0.0
    m = len(p_values)
    for rank, (original_index, p_value) in enumerate(ordered):
        running = max(running, (m - rank) * p_value)
        adjusted[original_index] = min(1.0, running)
    return adjusted


def _episode_map(episodes):
    conditions = defaultdict(dict)
    for row in episodes:
        s = row["summary"]
        conditions[s["condition"]].setdefault(int(s["seed"]), {})[s["policy"]] = s
    return conditions


def _pairing_is_complete(conditions, seeds):
    expected_seeds = set(map(int, seeds))
    return bool(conditions) and all(
        set(seed_rows) == expected_seeds and
        all(set(policy_rows) == set(POLICIES) for policy_rows in seed_rows.values())
        for seed_rows in conditions.values())


def analyze(result, config):
    seeds = list(map(int, config["seed_replicates"]))
    index_matrix = np.random.default_rng(config["uncertainty"]["bootstrap_seed"]).integers(
        0, len(seeds), size=(int(config["uncertainty"]["bootstrap_replicates"]), len(seeds)))
    conditions = _episode_map(result["episodes"])
    table, paired, phase_table, classifier_mechanisms = [], [], [], []
    primary_key = (config["primary_contrast"]["classifier_id"],
                   config["prevalence"]["value"], config["primary_contrast"]["profile_id"])
    secondary_joint_p, secondary_labels = [], []

    for condition, per_seed in sorted(conditions.items()):
        rows = [per_seed[s] for s in seeds]
        first = rows[0]["D1"]
        classifier_id, prevalence_id, profile_id = condition.split("|")
        policy_stats = {}
        for policy in POLICIES:
            policy_rows = [x[policy] for x in rows]
            metrics = {
                "R_over_N_shared": "R_over_N_shared",
                "sla_on_time": "sla_fraction_on_time",
                "sla_late": "sla_fraction_late",
                "sla_pending": "sla_fraction_pending",
                "quality_completed": "quality_mean_completed",
                "quality_on_time": "quality_mean_on_time",
                "wait_mean_h": ("wait_h", "mean"),
                "wait_p90_h": ("wait_h", "p90"),
                "wait_p99_h": ("wait_h", "p99"),
                "resolution_mean_h": ("resolution_h_completed", "mean"),
                "resolution_p90_h": ("resolution_h_completed", "p90"),
                "queue_max": "queue_max_length",
                "specialized_pending": "specialized_pending_at_cutoff",
                "senior_ordinary_work_fraction": "senior_ordinary_work_fraction",
            }
            policy_stats[policy] = {}
            for label, key in metrics.items():
                values = []
                for episode in policy_rows:
                    value = episode[key[0]][key[1]] if isinstance(key, tuple) else episode[key]
                    values.append(value)
                policy_stats[policy][label] = _describe(values)
            for key in ("confusion_counts", "investigations_by_type",
                        "offered_work_expected_h_by_type", "executed_work_h_by_role_type_evaluation",
                        "specialized_blocking"):
                union = sorted(set().union(*(x[key].keys() for x in policy_rows)))
                if key in ("confusion_counts", "investigations_by_type"):
                    policy_stats[policy][key] = {name: _describe([x[key].get(name, 0) for x in policy_rows])
                                                 for name in union}
                elif key in ("offered_work_expected_h_by_type", "executed_work_h_by_role_type_evaluation"):
                    policy_stats[policy][key] = {name: _describe([x[key].get(name, 0) for x in policy_rows])
                                                 for name in union}
                else:
                    policy_stats[policy][key] = {name: _describe([x[key].get(name, 0) for x in policy_rows])
                                                 for name in union}
        table.append({"condition": condition, "profile_id": profile_id,
                      "classifier_id": classifier_id, "n_seeds": len(rows),
                      "policies": policy_stats})

        contrast_results = {}
        for contrast_name, left, right in T_CONTRASTS:
            differences = [per_seed[s][left]["R_over_N_shared"] -
                           per_seed[s][right]["R_over_N_shared"] for s in seeds]
            comparator_mean = statistics.fmean(per_seed[s][right]["R_over_N_shared"] for s in seeds)
            contrast_results[contrast_name] = _paired_stats(differences, comparator_mean, index_matrix)
        is_primary = (classifier_id == primary_key[0] and profile_id == primary_key[2])
        iut_p = max(contrast_results["HLSB_minus_D1"]["one_sided_p_value"],
                    contrast_results["HLSB_minus_P1"]["one_sided_p_value"])
        paired.append({"condition": condition, "profile_id": profile_id,
                       "classifier_id": classifier_id,
                       "analysis_role": "primary" if is_primary else "secondary",
                       "contrasts": contrast_results,
                       "intersection_union_raw_p": iut_p,
                       "primary_joint_success": bool(is_primary and
                           contrast_results["HLSB_minus_D1"]["mean_difference"] > 0 and
                           contrast_results["HLSB_minus_P1"]["mean_difference"] > 0 and iut_p < .05)})
        if not is_primary:
            secondary_joint_p.append(iut_p)
            secondary_labels.append(condition)

        # Per-arrival-cohort outcomes and per-calendar-phase queue/occupancy.
        for phase in ("baseline", "pulse", "recovery"):
            cohort_policy = {}
            phase_policy = {}
            for policy in POLICIES:
                cohort_rows = [per_seed[s][policy]["cohorts_by_demand_segment"][phase] for s in seeds]
                operating_rows = [per_seed[s][policy]["operating_phases"][phase] for s in seeds]
                cohort_policy[policy] = {
                    metric: _describe([x.get(metric) for x in cohort_rows])
                    for metric in ("R_over_N_shared", "sla_fraction_on_time", "sla_fraction_late",
                                   "sla_fraction_pending", "mean_quality_among_completed",
                                   "mean_quality_on_time", "arrivals")}
                for source_key, prefix in (("wait_h", "wait"),
                                           ("resolution_h_completed", "resolution"),
                                           ("service_h_completed", "service")):
                    for quantile in ("mean", "p90", "p99"):
                        cohort_policy[policy][f"{prefix}_{quantile}_h"] = _describe([
                            x.get(source_key, {}).get(quantile) for x in cohort_rows])
                phase_policy[policy] = {
                    metric: _describe([x.get(metric) for x in operating_rows])
                    for metric in ("queue_max_length", "specialized_queue_max_length", "queue_active_hours",
                                   "mean_hour_end_queue_length", "queue_length_at_phase_end",
                                   "senior_ordinary_work_fraction", "arrivals")}
                # Flatten nested role/type/count maps into reproducible per-key summaries.
                for nested in ("utilization_by_role", "work_h_by_role_type", "confusion_counts"):
                    names = sorted(set().union(*(x[nested].keys() for x in operating_rows)))
                    phase_policy[policy][nested] = {
                        name: _describe([x[nested].get(name, 0) for x in operating_rows])
                        for name in names}
            phase_contrasts = {}
            for contrast_name, left, right in T_CONTRASTS:
                differences = [per_seed[s][left]["cohorts_by_demand_segment"][phase]["R_over_N_shared"] -
                               per_seed[s][right]["cohorts_by_demand_segment"][phase]["R_over_N_shared"]
                               for s in seeds]
                comparator_mean = statistics.fmean(
                    per_seed[s][right]["cohorts_by_demand_segment"][phase]["R_over_N_shared"]
                    for s in seeds)
                phase_contrasts[contrast_name] = _paired_stats(differences, comparator_mean, index_matrix)
            phase_table.append({"condition": condition, "phase": phase,
                                "arrival_cohort_outcomes": cohort_policy,
                                "calendar_phase_queue_and_occupancy": phase_policy,
                                "paired_cohort_R_over_N": phase_contrasts})

        # Confusion counts are common to all policies; retain one per seed.
        classifier_mechanisms.append({
            "condition": condition,
            "mean_confusion_counts": {
                key: _describe([per_seed[s]["D1"]["confusion_counts"][key] for s in seeds])
                for key in ("TP", "FP", "TN", "FN")},
            "mean_specialized_recommendation_fraction": _describe([
                per_seed[s]["D1"]["specialized_recommendation_fraction"] for s in seeds]),
            "mean_need_prevalence_realized": _describe([
                per_seed[s]["D1"]["realized_need_prevalence"] for s in seeds]),
            "senior_work_by_policy": {policy: {
                key: _describe([per_seed[s][policy]["executed_work_h_by_role_type_evaluation"].get(key, 0)
                                for s in seeds])
                for key in ("senior_ordinary", "senior_specialized")}
                for policy in POLICIES},
            "specialized_blocking_by_policy": {policy: {
                key: _describe([per_seed[s][policy]["specialized_blocking"].get(key, 0)
                                for s in seeds])
                for key in ("all_seniors_busy_alert_hours",
                            "all_seniors_busy_juniors_free_alert_hours")}
                for policy in POLICIES},
            "hlsb_modes": {
                "switches": _describe([per_seed[s]["HLS-B"]["hlsb_switch_count"] for s in seeds]),
                "hours_in_D1": _describe([per_seed[s]["HLS-B"]["hlsb_modes"]["hours_in_mode"].get("D1", 0)
                                           for s in seeds]),
                "hours_in_P1": _describe([per_seed[s]["HLS-B"]["hlsb_modes"]["hours_in_mode"].get("P1", 0)
                                           for s in seeds]),
                "transitions_by_seed": [
                    {"seed": s, "switches": per_seed[s]["HLS-B"]["hlsb_modes"]["switches"]}
                    for s in seeds],
            },
        })

    adjusted = _holm(secondary_joint_p)
    for row, adjusted_p in zip((x for x in paired if x["analysis_role"] == "secondary"), adjusted):
        row["intersection_union_holm_adjusted_p"] = adjusted_p
        row["secondary_joint_success_after_holm"] = adjusted_p < .05
    primary_row = next(x for x in paired if x["analysis_role"] == "primary")
    return {
        "primary_decision": {
            "condition": primary_row["condition"],
            "alpha": .05,
            "component_p_values": {
                key: primary_row["contrasts"][key]["one_sided_p_value"]
                for key in ("HLSB_minus_D1", "HLSB_minus_P1")},
            "intersection_union_p": primary_row["intersection_union_raw_p"],
            "accepted": primary_row["primary_joint_success"],
            "rule": "both one-sided paired t tests reject at alpha=.05 and both mean differences are positive",
        },
        "policy_means_by_profile_classifier": table,
        "paired_policy_contrasts": paired,
        "phase_results": phase_table,
        "triage_and_senior_mechanisms": classifier_mechanisms,
        "secondary_multiplicity": {
            "method": "Holm step-down on five IUT p=max(p_HLSB-D1,p_HLSB-P1)",
            "familywise_alpha": .05,
            "tests": [{"condition": label, "raw_joint_p": p, "holm_adjusted_p": adj}
                      for label, p, adj in zip(secondary_labels, secondary_joint_p, adjusted)],
        },
        "bootstrap": {"replicates": int(config["uncertainty"]["bootstrap_replicates"]),
                      "seed": int(config["uncertainty"]["bootstrap_seed"]),
                      "method": "paired seed-block percentile interval with shared resample indices across all conditions and phases"},
    }


def run():
    config_bytes = CONFIG_PATH.read_bytes()
    config = json.loads(config_bytes)
    protocol_hash = _sha256(PROTOCOL_PATH)
    source_config = HERE / "config" / config["source_exploration_config"]
    if _sha256(source_config) != config["source_exploration_config_sha256"]:
        raise ValueError("exploration config hash does not match the preregistration")
    seed_audit = _verify_seed_independence(config["seed_replicates"])
    print(f"Preflight passed: {len(config['seed_replicates'])} new seeds; "
          f"scanned {len(seed_audit['result_artifacts_scanned'])} prior result files.", flush=True)

    runtime_config = _runtime_config(config)
    t_critical = float(stats.t.ppf(.975, len(config["seed_replicates"]) - 1))
    temp_dir = Path(tempfile.mkdtemp(prefix="soctra_hls_confirmatory_"))
    temp_result = temp_dir / "runtime_result.json"
    result = exploration.run(config_path=_write_runtime_config(runtime_config, temp_dir),
                             output_path=temp_result, progress=True,
                             progress_every=10, t_critical=t_critical)
    expected = len(config["profiles"]) * len(config["classifiers"]) * \
        len(config["policies"]) * len(config["seed_replicates"])
    if len(result["episodes"]) != expected:
        raise AssertionError(f"expected {expected} episodes, got {len(result['episodes'])}")
    if not result["validation_all_pass"] or not result["method"]["same_trace_validation"]:
        raise AssertionError("episode invariants or trace pairing failed")
    if not result["method"]["backend_equivalence_smoke"]["all_pass"]:
        raise AssertionError("continuous/calendar backend equivalence smoke failed")
    episode_map = _episode_map(result["episodes"])
    if len(episode_map) != len(config["profiles"]) * len(config["classifiers"]) or \
            not _pairing_is_complete(episode_map, config["seed_replicates"]):
        raise AssertionError("policy pairing is incomplete")

    result["config"] = config
    result["method"]["statistics"] = "100 paired seed blocks; one-sided paired t tests; two-sided t 95% CIs; bootstrap percentile CIs from 10,000 paired seed-block resamples; Holm on five secondary IUT tests"
    result["method"]["seed_independence_audit"] = seed_audit
    result["reproducibility"]["confirmatory_config_sha256"] = sha256(config_bytes).hexdigest()
    result["reproducibility"]["protocol_sha256"] = protocol_hash
    result["reproducibility"]["confirmatory_runner_sha256"] = _sha256(Path(__file__))
    result["reproducibility"]["exploration_engine_sha256"] = _sha256(Path(exploration.__file__))
    result["analysis"] = analyze(result, config)

    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    with OUTPUT_PATH.open("wb") as raw:
        with gzip.GzipFile(filename="", mode="wb", fileobj=raw, mtime=0, compresslevel=6) as stream:
            stream.write(json.dumps(result, ensure_ascii=False, separators=(",", ":"),
                                    sort_keys=True, allow_nan=False).encode("utf-8"))
    manifest = {
        "study_id": config["study_id"],
        "episodes": expected,
        "conditions": len(config["profiles"]) * len(config["classifiers"]),
        "seeds": config["seed_replicates"],
        "seed_independence": seed_audit,
        "all_episode_validations_pass": result["validation_all_pass"],
        "same_trace_across_policies": result["method"]["same_trace_validation"],
        "backend_equivalence_smoke": result["method"]["backend_equivalence_smoke"],
        "primary_decision": result["analysis"]["primary_decision"],
        "config_sha256": result["reproducibility"]["confirmatory_config_sha256"],
        "protocol_sha256": protocol_hash,
        "runner_sha256": result["reproducibility"]["confirmatory_runner_sha256"],
        "exploration_engine_sha256": result["reproducibility"]["exploration_engine_sha256"],
        "result_file": OUTPUT_PATH.name,
        "result_sha256": _sha256(OUTPUT_PATH),
    }
    ANALYSIS_PATH.write_text(json.dumps(result["analysis"], indent=2, sort_keys=True) + "\n",
                             encoding="utf-8")
    manifest["analysis_sha256"] = _sha256(ANALYSIS_PATH)
    MANIFEST_PATH.write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n",
                             encoding="utf-8")
    print(json.dumps({"result": str(OUTPUT_PATH), "analysis": str(ANALYSIS_PATH),
                      "manifest": str(MANIFEST_PATH), "episodes": expected,
                      "primary_decision": manifest["primary_decision"],
                      "result_sha256": manifest["result_sha256"]}, indent=2))
    shutil.rmtree(temp_dir)
    return manifest


def _write_runtime_config(config, directory):
    path = Path(directory) / "runtime_config.json"
    path.write_text(json.dumps(config, sort_keys=True), encoding="utf-8")
    return path


def reanalyze_saved_results():
    """Rebuild the analysis and hashes from the saved episodes, without simulating."""
    with gzip.open(OUTPUT_PATH, "rt", encoding="utf-8") as stream:
        result = json.load(stream)
    config = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    result["analysis"] = analyze(result, config)
    current_runner_hash = _sha256(Path(__file__))
    result["reproducibility"]["confirmatory_runner_sha256"] = current_runner_hash
    with OUTPUT_PATH.open("wb") as raw:
        with gzip.GzipFile(filename="", mode="wb", fileobj=raw, mtime=0, compresslevel=6) as stream:
            stream.write(json.dumps(result, ensure_ascii=False, separators=(",", ":"),
                                    sort_keys=True, allow_nan=False).encode("utf-8"))
    ANALYSIS_PATH.write_text(json.dumps(result["analysis"], indent=2, sort_keys=True) + "\n",
                             encoding="utf-8")
    manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    manifest["primary_decision"] = result["analysis"]["primary_decision"]
    manifest["runner_sha256"] = current_runner_hash
    manifest["analysis_sha256"] = _sha256(ANALYSIS_PATH)
    manifest["result_sha256"] = _sha256(OUTPUT_PATH)
    MANIFEST_PATH.write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n",
                             encoding="utf-8")
    return manifest


if __name__ == "__main__":
    if sys.argv[1:] == ["--analyze-existing"]:
        report = reanalyze_saved_results()
        print(json.dumps({"analysis": str(ANALYSIS_PATH),
                          "manifest": str(MANIFEST_PATH),
                          "result_sha256": report["result_sha256"]}, indent=2))
    else:
        run()
