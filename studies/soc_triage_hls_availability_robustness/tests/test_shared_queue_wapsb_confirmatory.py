import copy
import json
from pathlib import Path

import numpy as np
import pytest

from studies.soc_triage_hls_availability_robustness.run_shared_queue_wapsb_confirmatory import (
    POLICIES, _holm, _paired_stats, _pairing_is_complete, _runtime_config, analyze,
    _verify_seed_independence,
)


ROOT = Path(__file__).resolve().parents[1]
CONFIG = json.loads((ROOT / "config/SOC_SHARED_QUEUE_WAPSB_CONFIRMATORY_V1.json").read_text())


def test_preregistered_matrix_has_1800_episodes_and_independent_seed_ids():
    assert len(CONFIG["seed_replicates"]) == 100
    assert len(set(CONFIG["seed_replicates"])) == 100
    assert CONFIG["seed_replicates"][0] == 202612010001
    assert CONFIG["seed_replicates"][-1] == 202612010100
    assert len(CONFIG["profiles"]) == 2
    assert len(CONFIG["classifiers"]) == 3
    assert len(CONFIG["policies"]) == 3
    assert CONFIG["planned_episodes"] == 1800


def test_runtime_adapter_preserves_exact_confirmatory_design():
    runtime = _runtime_config(CONFIG)
    assert runtime["seed_replicates"] == CONFIG["seed_replicates"]
    assert [x["id"] for x in runtime["demand_profiles"]] == [
        "pulse_4_5x_24h", "pulse_4x_48h"]
    assert runtime["hlsb_pressure_normalization"]["shared_capacity_lp_reference_per_h"] == 31.40222385540781
    assert runtime["primary_metric"] == CONFIG["primary_metric"]


def test_exact_seed_audit_scans_prior_results_without_collisions():
    audit = _verify_seed_independence(CONFIG["seed_replicates"])
    assert len(audit["result_artifacts_scanned"]) >= 5
    assert audit["exact_collisions"] == []


def test_pairing_validator_checks_seed_blocks_and_all_policies():
    seeds = [11, 12]
    complete = {"condition": {
        11: {policy: {} for policy in POLICIES},
        12: {policy: {} for policy in POLICIES},
    }}
    assert _pairing_is_complete(complete, seeds)
    incomplete = {"condition": {11: {policy: {} for policy in POLICIES}}}
    assert not _pairing_is_complete(incomplete, seeds)


def test_confirmatory_analysis_builds_primary_secondary_and_phase_outputs():
    config = copy.deepcopy(CONFIG)
    config["seed_replicates"] = [11, 12, 13]
    config["uncertainty"]["bootstrap_replicates"] = 20
    episodes = []
    for profile in config["profiles"]:
        for classifier in config["classifiers"]:
            condition = f'{classifier["id"]}|empirical_proxy_19_14449|{profile["id"]}'
            for seed in config["seed_replicates"]:
                for policy, score in (("D1", .50), ("P1", .49), ("HLS-B", .52)):
                    summary = {
                        "condition": condition, "classifier_id": classifier["id"],
                        "profile_id": profile["id"], "seed": seed, "policy": policy,
                        "R_over_N_shared": score + seed * .0001,
                        "sla_fraction_on_time": .9, "sla_fraction_late": .1,
                        "sla_fraction_pending": 0.0, "quality_mean_completed": .7,
                        "quality_mean_on_time": .71, "wait_h": {"mean": .1, "p90": .2, "p99": .3},
                        "resolution_h_completed": {"mean": .3, "p90": .4, "p99": .5},
                        "queue_max_length": 5, "specialized_pending_at_cutoff": 0,
                        "senior_ordinary_work_fraction": .8,
                        "confusion_counts": {"TP": 2, "FP": 4, "TN": 20, "FN": 1},
                        "investigations_by_type": {"ordinary": 24, "specialized": 6},
                        "offered_work_expected_h_by_type": {"ordinary": 5.0, "specialized": 2.0},
                        "executed_work_h_by_role_type_evaluation": {
                            "junior_ordinary": 3.0, "junior_specialized": 0,
                            "senior_ordinary": 1.0, "senior_specialized": 1.0},
                        "specialized_blocking": {"all_seniors_busy_alert_hours": 1.0,
                                                  "all_seniors_busy_juniors_free_alert_hours": .5},
                        "specialized_recommendation_fraction": .2,
                        "realized_need_prevalence": .1, "hlsb_switch_count": 2,
                        "hlsb_modes": {"hours_in_mode": {"D1": 300, "P1": 36},
                                       "switches": [{"time_h": 1, "mode_after_switch": "P1"}]},
                        "cohorts_by_demand_segment": {}, "operating_phases": {},
                    }
                    for phase in ("baseline", "pulse", "recovery"):
                        summary["cohorts_by_demand_segment"][phase] = {
                            "R_over_N_shared": score + seed * .0001,
                            "sla_fraction_on_time": .9, "sla_fraction_late": .1,
                            "sla_fraction_pending": 0.0, "mean_quality_among_completed": .7,
                            "mean_quality_on_time": .71, "arrivals": 10,
                            "wait_h": {"mean": .1, "p90": .2, "p99": .3},
                            "resolution_h_completed": {"mean": .3, "p90": .4, "p99": .5},
                            "service_h_completed": {"mean": .2, "p90": .3, "p99": .4},
                        }
                        summary["operating_phases"][phase] = {
                            "utilization_by_role": {"junior": .3, "senior": .4},
                            "work_h_by_role_type": {"junior_ordinary": 2.0, "junior_specialized": 0,
                                                     "senior_ordinary": 1.0, "senior_specialized": .5},
                            "queue_max_length": 5, "specialized_queue_max_length": 2,
                            "queue_active_hours": 3, "mean_hour_end_queue_length": 1.0,
                            "queue_length_at_phase_end": 0,
                            "senior_ordinary_work_fraction": .7, "arrivals": 10,
                            "confusion_counts": {"TP": 1, "FP": 2, "TN": 7, "FN": 0},
                        }
                    episodes.append({"summary": summary})
    result = analyze({"episodes": episodes}, config)
    assert result["primary_decision"]["accepted"]
    assert len(result["policy_means_by_profile_classifier"]) == 6
    assert len(result["paired_policy_contrasts"]) == 6
    assert len(result["phase_results"]) == 18
    assert len(result["secondary_multiplicity"]["tests"]) == 5


def test_holm_stepdown_is_monotone_and_paired_bootstrap_uses_seed_differences():
    assert _holm([.01, .04, .03, .002, .20]) == [.04, .09, .09, .01, .20]
    differences = [.02, .03, .04, .05]
    indices = np.array([[0, 1, 2, 3], [3, 2, 1, 0], [0, 0, 1, 1]])
    result = _paired_stats(differences, .5, indices)
    assert result["n_paired_seeds"] == 4
    assert result["mean_difference"] == .035
    assert result["one_sided_p_value"] < .05
    assert result["bootstrap_percentile_95_ci"] == pytest.approx([0.0255, 0.035])
    tied = _paired_stats([0.0, 0.0, 0.0], 0.5, np.array([[0, 1, 2], [2, 2, 2]]))
    assert tied["paired_t_statistic"] is None
    assert tied["one_sided_p_value"] == 1.0
