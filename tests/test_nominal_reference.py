import pytest

from hls.rq1_allocation import Alert, Analyst, HLSBConfig, simulate
from hls.rq1_l1_l2 import RoutedAlert, simulate_l1_l2


def _analyst(name="a"):
    return Analyst(name, frozenset({"x"}), {"x": 0.8})


def _run(alerts, schedule, *, service=1.0, seed=7):
    return simulate(
        alerts,
        [_analyst()],
        {"x": service},
        policy="NOMINAL-REF",
        admission_horizon=10,
        drain_period=0,
        random_seed=seed,
        nominal_regimes=schedule,
    )


def test_nominal_schedule_selects_initial_between_exact_and_later_modes():
    alerts = [Alert(f"a{i}", float(i), "x", 20.0) for i in range(8)]
    schedule = ((0.0, "D1"), (2.0, "P1"), (4.0, "D1"), (6.0, "P1"))

    result = _run(alerts, schedule, service=0.25)

    assert [(row.time, row.mode) for row in result.hlsa_history] == [
        (0.0, "D1"), (1.0, "D1"), (2.0, "P1"), (3.0, "P1"),
        (4.0, "D1"), (5.0, "D1"), (6.0, "P1"), (7.0, "P1"),
    ]


def test_nominal_transition_does_not_interrupt_inflight_investigation():
    alerts = [Alert("first", 0.0, "x", 20.0), Alert("waiting", 1.0, "x", 20.0)]

    result = _run(alerts, ((0.0, "D1"), (1.0, "P1")), service=3.0)

    assert [(job.alert_id, job.start, job.completion) for job in result.assignments] == [
        ("first", 0.0, 3.0), ("waiting", 3.0, 6.0),
    ]
    assert [(row.time, row.mode) for row in result.hlsa_history] == [
        (0.0, "D1"), (3.0, "P1"),
    ]


def test_two_pool_wrapper_passes_nominal_calendar_through_l1_and_l2():
    rows = [RoutedAlert(Alert("escalated", 0.0, "x", 10.0), True, True)]
    l1 = [_analyst("l1")]
    l2 = [_analyst("l2")]

    result = simulate_l1_l2(
        rows, l1, l2, {"x": 1.0}, {"x": 1.0},
        policy="NOMINAL-REF", admission_horizon=2.0, drain_period=2.0,
        coordination_latency=0.0,
        decision_mode="hypothetical_recommendation_acceptance",
        nominal_regimes=((0.0, "D1"), (1.0, "P1")),
    )

    assert result.l1_simulation.hlsa_history[0].mode == "D1"
    assert result.l2_simulation.hlsa_history[0].mode == "P1"


def test_nominal_schedule_is_reproducible_for_fixed_seed():
    alerts = [Alert(f"a{i}", i * 0.2, "x", 3.0) for i in range(8)]
    schedule = ((0.0, "D1"), (0.7, "P1"), (1.3, "D1"))

    first = simulate(alerts, [_analyst("a"), _analyst("b")], {"x": 0.5},
                     policy="NOMINAL-REF", admission_horizon=2.0,
                     drain_period=2.0, random_seed=31,
                     nominal_regimes=schedule)
    second = simulate(alerts, [_analyst("a"), _analyst("b")], {"x": 0.5},
                      policy="NOMINAL-REF", admission_horizon=2.0,
                      drain_period=2.0, random_seed=31,
                      nominal_regimes=schedule)

    assert first.assignments == second.assignments
    assert first.at_horizon == second.at_horizon
    assert first.after_drain == second.after_drain
    assert [(r.time, r.mode, r.pending, r.occupied, r.switched)
            for r in first.hlsa_history] == [
        (r.time, r.mode, r.pending, r.occupied, r.switched)
        for r in second.hlsa_history
    ]


@pytest.mark.parametrize("schedule", [
    None,
    (),
    ((1.0, "D1"),),
    ((0.0, "HLS-B"),),
])
def test_nominal_rejects_missing_or_unsupported_calendar(schedule):
    with pytest.raises(ValueError, match="NOMINAL-REF requires"):
        simulate([Alert("a", 0.0, "x", 4.0)], [_analyst()], {"x": 1.0},
                 policy="NOMINAL-REF", admission_horizon=1.0,
                 nominal_regimes=schedule)


@pytest.mark.parametrize("policy", ["D1", "P1", "HLS-B"])
def test_existing_policies_ignore_optional_nominal_calendar(policy):
    alerts = [Alert("z", 0.0, "x", 2.0), Alert("a", 0.1, "x", 4.0)]
    kwargs = dict(admission_horizon=2.0, drain_period=2.0,
                  random_seed=19)
    if policy == "HLS-B":
        kwargs["hlsb_config"] = HLSBConfig(
            window_h=1.0, low=0.5, high=1.0, capacity_per_h=2.0)

    baseline = simulate(alerts, [_analyst()], {"x": 1.0}, policy=policy, **kwargs)
    with_schedule = simulate(
        alerts, [_analyst()], {"x": 1.0}, policy=policy,
        nominal_regimes=((0.0, "P1"), (1.0, "D1")), **kwargs)

    assert baseline == with_schedule
