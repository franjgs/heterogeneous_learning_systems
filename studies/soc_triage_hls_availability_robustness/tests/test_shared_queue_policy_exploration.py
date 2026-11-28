import json
from pathlib import Path

from studies.soc_triage_hls_availability_robustness.run_shared_queue_policy_exploration import (
    _paired_trace, _scenario_for,
)
from studies.soc_triage_hls_availability_robustness.shared_queue import (
    assess_shared_capacity, load_shared_scenario,
)


ROOT = Path(__file__).resolve().parents[1]
CONFIG = json.loads((ROOT / "config/SOC_SHARED_QUEUE_D1_P1_HLSB_EXPLORATION_V1.json").read_text())


def test_hlsb_pressure_uses_shared_lp_capacity_and_frozen_hysteresis():
    base = load_shared_scenario()
    capacity = assess_shared_capacity(base).maximum_arrivals_per_h
    configured = CONFIG["hlsb_pressure_normalization"]
    assert capacity == configured["shared_capacity_lp_reference_per_h"]
    scenario = _scenario_for(base, CONFIG["classifiers"][0],
                             CONFIG["prevalence_scenarios"][0]["value"], capacity)
    assert scenario.hlsb.capacity_per_h == capacity
    assert (scenario.hlsb.window_h, scenario.hlsb.low, scenario.hlsb.high) == (4.0, 1.05, 1.2)
    assert capacity * scenario.hlsb.high > 9.019 * 4.0


def test_classifier_contrasts_share_arrivals_truth_complexity_and_severity():
    base = load_shared_scenario()
    capacity = assess_shared_capacity(base).maximum_arrivals_per_h
    prevalence = CONFIG["prevalence_scenarios"][0]["value"]
    profile = next(x for x in CONFIG["demand_profiles"] if x["id"] == "steady_1x")
    seed = CONFIG["seed_replicates"][0]
    traces = []
    for classifier in CONFIG["classifiers"][:2]:
        scenario = _scenario_for(base, classifier, prevalence, capacity)
        traces.append(_paired_trace(scenario, seed, profile,
                                    CONFIG["base_arrival_rate_per_h"], 4.5))
    first, second = traces
    assert [x.alert_id for x in first.alerts] == [x.alert_id for x in second.alerts]
    assert [(x.arrival, x.task_class.split("::")[0], x.deadline) for x in first.alerts] == [
        (x.arrival, x.task_class.split("::")[0], x.deadline) for x in second.alerts]
    for aid in first.context_by_alert:
        left, right = first.context_by_alert[aid], second.context_by_alert[aid]
        assert (left.project, left.severity, left.difficulty, left.need_l2) == (
            right.project, right.severity, right.difficulty, right.need_l2)


def test_prevalence_contrast_reuses_exogenous_alert_marks():
    base = load_shared_scenario()
    capacity = assess_shared_capacity(base).maximum_arrivals_per_h
    classifier = CONFIG["classifiers"][0]
    profile = next(x for x in CONFIG["demand_profiles"] if x["id"] == "steady_1x")
    seed = CONFIG["seed_replicates"][0]
    traces = []
    for prevalence_row in CONFIG["prevalence_scenarios"][:2]:
        scenario = _scenario_for(base, classifier, prevalence_row["value"], capacity)
        traces.append(_paired_trace(scenario, seed, profile,
                                    CONFIG["base_arrival_rate_per_h"], 4.5))
    low, high = traces
    assert [x.alert_id for x in low.alerts] == [x.alert_id for x in high.alerts]
    assert [(x.arrival, x.task_class.split("::")[0], x.deadline) for x in low.alerts] == [
        (x.arrival, x.task_class.split("::")[0], x.deadline) for x in high.alerts]
    for aid in low.context_by_alert:
        assert low.context_by_alert[aid].difficulty == high.context_by_alert[aid].difficulty
        assert low.context_by_alert[aid].severity == high.context_by_alert[aid].severity
        assert low.context_by_alert[aid].project == high.context_by_alert[aid].project
    assert any(low.context_by_alert[aid].need_l2 != high.context_by_alert[aid].need_l2
               for aid in low.context_by_alert)
