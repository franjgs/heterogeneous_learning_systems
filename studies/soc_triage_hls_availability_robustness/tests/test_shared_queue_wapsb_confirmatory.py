import json
from pathlib import Path

import numpy as np
import pytest

from studies.soc_triage_hls_availability_robustness.run_shared_queue_wapsb_confirmatory import (
    POLICIES, _holm, _paired_stats, _pairing_is_complete, _runtime_config,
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


def test_holm_stepdown_is_monotone_and_paired_bootstrap_uses_seed_differences():
    assert _holm([.01, .04, .03, .002, .20]) == [.04, .09, .09, .01, .20]
    differences = [.02, .03, .04, .05]
    indices = np.array([[0, 1, 2, 3], [3, 2, 1, 0], [0, 0, 1, 1]])
    result = _paired_stats(differences, .5, indices)
    assert result["n_paired_seeds"] == 4
    assert result["mean_difference"] == .035
    assert result["one_sided_p_value"] < .05
    assert result["bootstrap_percentile_95_ci"] == pytest.approx([0.0255, 0.035])
