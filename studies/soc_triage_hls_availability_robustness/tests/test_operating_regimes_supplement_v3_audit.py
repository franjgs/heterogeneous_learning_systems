from studies.soc_triage_hls_availability_robustness.run_new_model_operating_regimes_supplement import (
    _canonicalize_episode_condition,
    _episode_outcome_coverage_ok,
    _episode_outcome_key,
)


def test_v3_outcome_audit_uses_profile_id_when_condition_is_composite():
    row = {
        "condition": "standardized_lightgbm_apc_symmetric|empirical_proxy_19_14449|steady_1x",
        "profile_id": "steady_1x",
        "seed": 900000101,
        "policy": "D1",
    }
    expected = {("steady_1x", 900000101, "D1")}

    assert (row["condition"], row["seed"], row["policy"]) not in expected
    assert _episode_outcome_key(row) == ("steady_1x", 900000101, "D1")
    assert _episode_outcome_coverage_ok([row], expected)
    assert _canonicalize_episode_condition(row)["condition"] == "steady_1x"
    assert row["condition"].startswith("standardized_lightgbm")


def test_v3_outcome_audit_rejects_duplicate_or_missing_keys():
    row = {
        "condition": "classifier|prevalence|steady_1x",
        "profile_id": "steady_1x",
        "seed": 900000101,
        "policy": "D1",
    }
    expected = {("steady_1x", 900000101, "D1"), ("steady_1x", 900000101, "P1")}

    assert not _episode_outcome_coverage_ok([row, row], expected)
    assert not _episode_outcome_coverage_ok([row], expected)
