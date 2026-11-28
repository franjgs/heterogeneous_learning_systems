from studies.soc_triage_hls_availability_robustness.analyze_shared_queue_d1_load_regimes import (
    _coupled_trace, _queue_occupancy, _trace_digest, load_shared_scenario,
)


def test_piecewise_time_change_and_queue_occupancy_are_exact():
    timeline = [
        {"time_h": 0, "queue_length": 1, "ordinary_pending": 1, "specialized_pending": 0},
        {"time_h": 2, "queue_length": 2, "ordinary_pending": 1, "specialized_pending": 1},
        {"time_h": 3, "queue_length": 0, "ordinary_pending": 0, "specialized_pending": 0},
        {"time_h": 5, "queue_length": 1, "ordinary_pending": 0, "specialized_pending": 1},
        {"time_h": 7, "queue_length": 0, "ordinary_pending": 0, "specialized_pending": 0},
    ]
    result = _queue_occupancy(timeline, 8)
    assert result["queue_positive_time_h"] == 5
    assert result["longest_contiguous_queue_episode_h"] == 3
    assert result["queue_alert_hours_by_type"] == {"ordinary": 3, "specialized": 3}


def test_paired_marked_stream_is_reproducible_and_nested_by_rate():
    scenario = load_shared_scenario()
    baseline = 9.019
    low_segments = ((0.0, 168.0, 0.25),)
    high_segments = ((0.0, 168.0, 0.75),)
    low = _coupled_trace(scenario, 2026112801, baseline, low_segments, 4.0)
    low_repeat = _coupled_trace(scenario, 2026112801, baseline, low_segments, 4.0)
    high = _coupled_trace(scenario, 2026112801, baseline, high_segments, 4.0)
    assert _trace_digest(low) == _trace_digest(low_repeat)
    assert {x.alert_id for x in low.alerts} <= {x.alert_id for x in high.alerts}
    assert all(low.context_by_alert[x.alert_id] == high.context_by_alert[x.alert_id]
               for x in low.alerts)
    assert all(x.arrival < 168 for x in low.alerts + high.alerts)
