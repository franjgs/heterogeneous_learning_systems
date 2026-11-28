"""Paired, reproducible D1-only load-regime study for the shared queue."""
from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import replace
from hashlib import sha256
import json
from pathlib import Path
import platform
import statistics
import sys
from hashlib import sha256

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "src"), str(ROOT)]

from hls.rq1_allocation import Alert  # noqa: E402
from studies.soc_triage_hls_availability_robustness.run_shared_queue_d1_diagnostic import (  # noqa: E402
    _confusion, _queue_ledger,
)
from studies.soc_triage_hls_availability_robustness.shared_queue import (  # noqa: E402
    ORDINARY, SPECIALIZED, SharedTrace, assess_shared_capacity,
    generate_shared_trace, load_shared_scenario, run_shared_policy,
)

HERE = Path(__file__).resolve().parent
CONFIG_PATH = HERE / "config/SOC_SHARED_QUEUE_D1_LOAD_REGIMES_V1.json"
OUTPUT_PATH = HERE / "results/SOC_SHARED_QUEUE_D1_LOAD_REGIMES_V1.json"


def _quantiles99(values):
    values = sorted(float(x) for x in values)
    if not values:
        return {"mean": None, "p50": None, "p90": None, "p99": None, "max": None}
    def quantile(p):
        index = (len(values) - 1) * p
        lo, hi = int(index), min(int(index) + 1, len(values) - 1)
        return values[lo] + (values[hi] - values[lo]) * (index - lo)
    return {"mean": statistics.fmean(values), "p50": quantile(.50),
            "p90": quantile(.90), "p99": quantile(.99), "max": values[-1]}


def _integral_multiplier(t: float, segments: tuple[tuple[float, float, float], ...]) -> float:
    total = 0.0
    for start, end, multiplier in segments:
        total += max(0.0, min(t, end) - start) * multiplier
    return total


def _invert_integral(value: float, segments: tuple[tuple[float, float, float], ...]) -> float:
    for start, end, multiplier in segments:
        span = (end - start) * multiplier
        if value <= span + 1e-12:
            return start + max(0.0, value) / multiplier
        value -= span
    raise ValueError("time-change coordinate exceeds configured admission horizon")


def _coupled_trace(scenario, seed: int, base_rate: float,
                   segments: tuple[tuple[float, float, float], ...],
                   max_multiplier: float) -> SharedTrace:
    """Time-change the same baseline marked Poisson stream for exact pairing."""
    # Generate at the largest intensity once. Every lower-rate case is a
    # deterministic thinning-by-time-change of this same marked point process.
    source = scenario.source
    demand = dict(source.demand_profile)
    class_mix = demand["class_mix"]
    peak_rate = base_rate * max_multiplier
    demand["regimes"] = ({"name": "paired_peak_stream", "start_h": 0.0,
                          "end_h": float(source.settings.admission_horizon),
                          "arrival_rate_by_class": {
                              project: peak_rate * float(class_mix[project])
                              for project in class_mix}},)
    demand["arrival_intensity_total_per_h"] = peak_rate
    peak_scenario = replace(scenario, source=replace(source, demand_profile=demand))
    trace = generate_shared_trace(peak_scenario, seed)
    source_rate = peak_rate
    alerts = []
    horizon = float(scenario.source.settings.admission_horizon)
    target_exposure = _integral_multiplier(horizon, segments)
    for alert in trace.alerts:
        coordinate = alert.arrival * source_rate / base_rate
        if coordinate > target_exposure:
            continue
        arrival = _invert_integral(coordinate, segments)
        if arrival > horizon:
            # Retain only events in the modeled admission period. All scenarios
            # use the same pre-marked stream and this deterministic time change.
            continue
        offset = alert.deadline - alert.arrival
        alerts.append(Alert(alert.alert_id, arrival, alert.task_class, arrival + offset))
    contexts = {a.alert_id: trace.context_by_alert[a.alert_id] for a in alerts}
    return SharedTrace(tuple(alerts), contexts)


def _segment_work(assignment, cutoff: float) -> float:
    return max(0.0, min(float(assignment.completion), cutoff) -
               max(0.0, float(assignment.start)))


def _trace_digest(trace: SharedTrace) -> str:
    rows = []
    for alert in sorted(trace.alerts, key=lambda x: x.alert_id):
        ctx = trace.context_by_alert[alert.alert_id]
        rows.append((alert.alert_id, alert.arrival, alert.task_class, alert.deadline,
                     ctx.project, ctx.severity, ctx.difficulty, ctx.need_l2,
                     ctx.recommended_l2))
    return sha256(json.dumps(rows, separators=(",", ":"), ensure_ascii=False).encode()).hexdigest()


def _queue_occupancy(timeline, horizon):
    rows = sorted(timeline, key=lambda x: x["time_h"])
    positive = 0.0
    longest = current = 0.0
    queue_type_hours = Counter()
    intervals = []
    for index, row in enumerate(rows[:-1]):
        start, end = float(row["time_h"]), min(float(rows[index + 1]["time_h"]), horizon)
        duration = max(0.0, end - start)
        if row["queue_length"]:
            positive += duration
            current += duration
            queue_type_hours[ORDINARY] += row["ordinary_pending"] * duration
            queue_type_hours[SPECIALIZED] += row["specialized_pending"] * duration
            if index == 0 or not rows[index - 1]["queue_length"]:
                intervals.append({"start_h": start, "end_h": end, "duration_h": duration})
            else:
                intervals[-1]["end_h"] = end
                intervals[-1]["duration_h"] += duration
            longest = max(longest, current)
        else:
            current = 0.0
    return {"queue_positive_time_h": positive,
            "longest_contiguous_queue_episode_h": max((x["duration_h"] for x in intervals), default=0.0),
            "queue_alert_hours_by_type": dict(queue_type_hours),
            "congestion_intervals": intervals}


def _summarize(scenario, trace: SharedTrace, result, label: str, multiplier: float,
               seed: int, segments, base_rate: float) -> dict:
    admission = float(scenario.source.settings.admission_horizon)
    evaluation = float(scenario.source.settings.evaluation_horizon)
    alerts = {a.alert_id: a for a in trace.alerts if a.arrival < admission}
    all_trace_alerts = {a.alert_id: a for a in trace.alerts}
    assignments = {a.alert_id: a for a in result.assignments if a.alert_id in alerts}
    contexts = trace.context_by_alert
    role_by_id = scenario.organization.role_by_analyst
    resources = {r.analyst.analyst_id: r for r in scenario.organization.resources}
    staff = tuple(resources)
    starts_wait, service_full, resolution, completed = [], [], [], set()
    late = Counter()
    service_by_type = Counter()
    service_by_analyst = Counter()
    service_by_role_type = Counter()
    ordinary_senior_jobs = specialized_senior_jobs = 0
    for aid, assignment in assignments.items():
        alert, context = alerts[aid], contexts[aid]
        starts_wait.append(assignment.start - alert.arrival)
        service_full.append(assignment.completion - assignment.start)
        if assignment.completion <= evaluation:
            completed.add(aid)
            resolution.append(assignment.completion - alert.arrival)
            if assignment.completion > alert.deadline:
                late[(context.severity, context.research_type)] += 1
        work = _segment_work(assignment, evaluation)
        service_by_type[context.research_type] += work
        service_by_analyst[assignment.analyst_id] += work
        service_by_role_type[(role_by_id[assignment.analyst_id], context.research_type)] += work
        if role_by_id[assignment.analyst_id] == "senior":
            if context.research_type == ORDINARY:
                ordinary_senior_jobs += 1
            else:
                specialized_senior_jobs += 1

    horizon_hours = {"admission": admission, "evaluation": evaluation}
    people = {}
    for aid in staff:
        resource = resources[aid]
        assigned = [x for x in assignments.values() if x.analyst_id == aid]
        row = {"role": role_by_id[aid], "investigations": len(assigned)}
        for key, cutoff in (("admission", admission), ("evaluation", evaluation)):
            work = sum(_segment_work(x, cutoff) for x in assigned)
            available = cutoff  # Continuous 24x7 calendar, beginning at hour zero.
            row[f"service_h_{key}"] = work
            row[f"available_h_{key}"] = available
            row[f"utilization_{key}"] = work / available
        row["by_project"] = dict(Counter(contexts[x.alert_id].project for x in assigned))
        row["by_severity"] = dict(Counter(contexts[x.alert_id].severity for x in assigned))
        row["by_type"] = dict(Counter(contexts[x.alert_id].research_type for x in assigned))
        people[aid] = row

    confusion = _confusion({aid: contexts[aid] for aid in alerts})
    routes = Counter(contexts[aid].research_type for aid in alerts)
    offered = Counter()
    for aid in alerts:
        alert = all_trace_alerts[aid]
        eligible = [r for r in scenario.organization.resources
                    if alert.task_class in r.analyst.eligible_classes]
        offered[contexts[aid].research_type] += statistics.fmean(
            r.forecast_service_by_class[alert.task_class] for r in eligible)

    queue = _queue_ledger(scenario, trace, result)
    timeline = queue["queue_timeline_after_dispatch"]
    occupancy = _queue_occupancy(timeline, evaluation)
    specialized_wait_exposure = Counter()
    senior_busy_time_while_specialized_queued = Counter()
    for index, row in enumerate(timeline[:-1]):
        duration = max(0.0, min(evaluation, timeline[index + 1]["time_h"]) - row["time_h"])
        pending_specialized = row["specialized_pending"]
        if not pending_specialized or duration == 0:
            continue
        exposure = pending_specialized * duration
        specialized_wait_exposure["all"] += exposure
        if not row["free_seniors"]:
            specialized_wait_exposure["all_seniors_busy"] += exposure
            if row["free_juniors"]:
                specialized_wait_exposure["seniors_busy_juniors_free"] += exposure
        else:
            specialized_wait_exposure["senior_available"] += exposure
        for senior_id in role_by_id:
            if role_by_id[senior_id] != "senior" or senior_id not in row["busy_analysts"]:
                continue
            busy_alert_id = row["busy_analysts"][senior_id]
            busy_type = contexts[busy_alert_id].research_type
            senior_busy_time_while_specialized_queued[busy_type] += duration
    hourly = []
    for hour in range(int(evaluation)):
        states = [x for x in timeline if hour <= x["time_h"] < hour + 1]
        state = max(states, key=lambda x: x["queue_length"], default=None)
        hourly.append({"hour_start_h": hour,
                       "max_queue_length": state["queue_length"] if state else 0,
                       "ordinary_pending": state["ordinary_pending"] if state else 0,
                       "specialized_pending": state["specialized_pending"] if state else 0})

    # Time during which specialized work waits with all seniors occupied;
    # compare with ordinary senior workload to expose shared-resource coupling.
    specialized_wait_overlap = sum(queue["specialized_wait_hours_overlapping_those_intervals"].values())
    admitted = set(alerts)
    pending = admitted - completed
    assert len(admitted) == len(completed) + len(pending)
    sla = []
    for severity in scenario.source.demand_profile["severity_order"]:
        for kind in (ORDINARY, SPECIALIZED):
            cohort = [aid for aid in admitted if contexts[aid].severity == severity and
                      contexts[aid].research_type == kind]
            ontime = sum(aid in assignments and assignments[aid].completion <= evaluation and
                         assignments[aid].completion <= alerts[aid].deadline for aid in cohort)
            late_n = sum(late[(severity, kind)] for _ in (0,))
            pending_n = len(cohort) - ontime - late_n
            sla.append({"severity": severity, "research_type": kind,
                        "arrivals": len(cohort), "completed_on_time": ontime,
                        "completed_late": late_n, "pending_at_cutoff": pending_n})

    capacity = assess_shared_capacity(scenario).maximum_arrivals_per_h
    work_eval = sum(service_by_analyst.values())
    aggregate = {
        "admission_horizon_h": admission, "evaluation_horizon_h": evaluation,
        "staff_count": len(staff),
        "available_staff_h_admission": len(staff) * admission,
        "available_staff_h_evaluation": len(staff) * evaluation,
        "effective_service_h_admission": sum(_segment_work(x, admission) for x in assignments.values()),
        "effective_service_h_evaluation": work_eval,
        "utilization_aggregate_admission": sum(_segment_work(x, admission) for x in assignments.values()) / (len(staff) * admission),
        "utilization_aggregate_evaluation": work_eval / (len(staff) * evaluation),
        "utilization_by_role_admission": {
            role: sum(_segment_work(x, admission) for x in assignments.values()
                      if role_by_id[x.analyst_id] == role) /
            (sum(role_by_id[a] == role for a in staff) * admission)
            for role in ("junior", "senior")},
        "utilization_by_role_evaluation": {
            role: sum(_segment_work(x, evaluation) for x in assignments.values()
                      if role_by_id[x.analyst_id] == role) /
            (sum(role_by_id[a] == role for a in staff) * evaluation)
            for role in ("junior", "senior")},
        "senior_work_h_by_type_evaluation": {
            kind: service_by_role_type[("senior", kind)] for kind in (ORDINARY, SPECIALIZED)},
        "senior_work_fraction_by_type": {
            kind: service_by_role_type[("senior", kind)] /
            max(1e-15, sum(service_by_role_type[("senior", k)] for k in (ORDINARY, SPECIALIZED)))
            for kind in (ORDINARY, SPECIALIZED)},
        "senior_investigations_by_type": {ORDINARY: ordinary_senior_jobs,
                                          SPECIALIZED: specialized_senior_jobs},
        "generated_and_admitted_alerts": len(admitted),
        "completed_by_evaluation": len(completed), "pending_at_evaluation": len(pending),
        "balance_valid": len(admitted) == len(completed) + len(pending),
        "ordinary_investigations": routes[ORDINARY],
        "specialized_investigations": routes[SPECIALIZED],
        "confusion": confusion,
        "offered_work_expected_h_by_type": dict(offered),
        "executed_service_h_by_type_evaluation": dict(service_by_type),
        "arrival_rate_per_h_realized": len(admitted) / admission,
        "arrival_rate_per_h_configured_base_times_multiplier": base_rate * multiplier,
        "capacity_assignable_lp_alerts_per_h": capacity,
        "offered_rate_as_fraction_of_lp": base_rate * multiplier / capacity,
        "queue_max_length": queue["queue_max_length_including_arrival_epochs"],
        "queue_area_alert_h": queue["queue_area_alert_hours"],
        "queue_mean_length_evaluation": queue["time_weighted_mean_queue_length"],
        "queue_positive_time_h": occupancy["queue_positive_time_h"],
        "longest_contiguous_queue_episode_h": occupancy["longest_contiguous_queue_episode_h"],
        "queue_alert_hours_by_type": occupancy["queue_alert_hours_by_type"],
        "specialized_waiting_alert_hours_by_senior_availability": dict(specialized_wait_exposure),
        "senior_busy_staff_hours_while_specialized_queue_by_active_work_type":
            dict(senior_busy_time_while_specialized_queued),
        "queue_hourly_max": hourly,
        "wait_h": _quantiles99(starts_wait), "service_full_h": _quantiles99(service_full),
        "resolution_completed_h": _quantiles99(resolution),
        "sla_by_severity_type": sla,
        "late_count": sum(late.values()), "pending_count": len(pending),
        "specialized_wait_h_while_all_seniors_busy_and_junior_free": specialized_wait_overlap,
        "individuals": people,
    }
    pulse_result = None
    if label.startswith("pulse_"):
        pulse_cfg = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))["pulse"]
        pulse_start, pulse_end = float(pulse_cfg["start_h"]), float(pulse_cfg["end_h"])
        queue_end = next((x["queue_length"] for x in reversed(timeline)
                          if x["time_h"] <= pulse_end), None)
        candidate_clear_times = ([pulse_end] if queue_end == 0 else []) + [
            interval["end_h"] for interval in occupancy["congestion_intervals"]
            if interval["end_h"] >= pulse_end]
        first_clear = None
        for clear_time in sorted(set(candidate_clear_times)):
            next_congestion = next((interval["start_h"] for interval in occupancy["congestion_intervals"]
                                    if interval["start_h"] >= clear_time + 1e-10), None)
            clear_end = next_congestion if next_congestion is not None else evaluation
            if clear_end - clear_time >= 6.0:
                first_clear = clear_time
                break
        pulse_hours = [x for x in hourly if pulse_start <= x["hour_start_h"] < pulse_end]
        pulse_late_by_group = Counter()
        for aid, assignment in assignments.items():
            if (pulse_start <= alerts[aid].arrival < pulse_end and
                    assignment.completion <= evaluation and
                    assignment.completion > alerts[aid].deadline):
                context = contexts[aid]
                pulse_late_by_group[(context.severity, context.research_type)] += 1
        pulse_result = {
            "pulse_start_h": pulse_start, "pulse_end_h": pulse_end,
            "queue_at_pulse_end": queue_end,
            "queue_positive_time_h_during_pulse": sum(
                max(0.0, min(pulse_end, interval["end_h"]) -
                    max(pulse_start, interval["start_h"]))
                for interval in occupancy["congestion_intervals"]),
            "max_queue_during_pulse": max((x["max_queue_length"] for x in pulse_hours), default=0),
            "first_queue_clear_time_after_pulse_h": first_clear,
            "hours_until_first_queue_clear": (first_clear - pulse_end if first_clear is not None else None),
            "post_pulse_recovered_within_evaluation": first_clear is not None,
            "recovery_definition": "queue length remains zero for six consecutive hours after the first clearance",
            "late_arrivals_during_pulse": sum(pulse_late_by_group.values()),
            "late_by_severity_and_type_during_pulse": {
                f"{severity}|{kind}": count
                for (severity, kind), count in pulse_late_by_group.items()},
            "post_pulse_late": sum(1 for aid, assignment in assignments.items()
                                    if alerts[aid].arrival >= pulse_end and
                                    assignment.completion <= evaluation and
                                    assignment.completion > alerts[aid].deadline),
            "post_pulse_pending_at_cutoff": sum(1 for aid in pending
                                                 if alerts[aid].arrival >= pulse_end),
        }
    assignment_rows = [x for x in result.assignments if x.alert_id in admitted]
    unique_assignment_ids = {x.alert_id for x in assignment_rows}
    deadline_offsets = scenario.source.settings.deadlines.offsets_by_severity_h
    deadlines_preserved = all(abs(a.deadline - a.arrival -
                                  deadline_offsets[contexts[a.alert_id].severity]) < 1e-9
                              for a in trace.alerts)
    validation = {"single_shared_queue": scenario.organization.queue_name == "shared_alert_queue",
                  "one_investigation_per_alert": len(assignment_rows) == len(unique_assignment_ids),
                  "no_duplicate_or_second_investigation": len(assignment_rows) <= len(admitted),
                  "assignment_balance": aggregate["balance_valid"],
                  "junior_specialized_count": sum(
                      role_by_id[x.analyst_id] == "junior" and
                      contexts[x.alert_id].research_type == SPECIALIZED
                      for x in assignment_rows),
                  "all_assignments_eligible": all(
                      alerts[x.alert_id].task_class in resources[x.analyst_id].analyst.eligible_classes
                      for x in assignment_rows),
                  "no_analyst_overlap": all(
                      left.completion <= right.start
                      for aid in staff
                      for rows in [[x for x in assignment_rows if x.analyst_id == aid]]
                      for left, right in zip(sorted(rows, key=lambda x: x.start),
                                             sorted(rows, key=lambda x: x.start)[1:])),
                  "deadlines_preserved": deadlines_preserved,
                  "utilization_denominators_match_24x7": all(
                      p["available_h_admission"] == admission and
                      p["available_h_evaluation"] == evaluation
                      for p in people.values())}
    return {"scenario": label, "multiplier": multiplier, "seed": seed,
            "trace_sha256": _trace_digest(trace),
            "segments_multiplier": segments, "demand": aggregate,
            "validation": validation,
            "queue": {"hourly_max": hourly, "pulse_diagnostics": pulse_result,
                      "senior_unavailable_intervals": queue["senior_unavailable_while_junior_free_intervals"]}}


def run(config_path: Path = CONFIG_PATH, output_path: Path = OUTPUT_PATH) -> dict:
    config = json.loads(config_path.read_text(encoding="utf-8"))
    scenario = load_shared_scenario()
    if scenario.policy_default != "D1":
        raise ValueError("source shared-queue config default must remain D1")
    if (scenario.source.settings.admission_horizon != config["admission_horizon_h"] or
            scenario.source.settings.evaluation_horizon != config["evaluation_horizon_h"]):
        raise ValueError("study horizons must match the versioned shared-queue scenario")
    base_rate = float(config["base_arrival_rate_per_h"])
    seeds = tuple(int(x) for x in config["replicate_seeds"])
    baseline_rate = float(scenario.source.demand_profile["arrival_intensity_total_per_h"])
    capacity = assess_shared_capacity(scenario).maximum_arrivals_per_h
    max_multiplier = max(float(x) for x in config["stationary_multipliers"] +
                         [config["pulse"]["pulse_multiplier"]])
    stationary = []
    for multiplier in config["stationary_multipliers"]:
        m = float(multiplier)
        segments = ((0.0, config["admission_horizon_h"], m),)
        for seed in seeds:
            trace = _coupled_trace(scenario, seed, base_rate, segments, max_multiplier)
            result = run_shared_policy(scenario, trace, policy="D1", seed=seed)
            stationary.append(_summarize(scenario, trace, result,
                                         f"stationary_x{m:g}", m, seed, segments, base_rate))
    pulse_cfg = config["pulse"]
    pulse_segments = ((0.0, float(pulse_cfg["start_h"]), float(pulse_cfg["baseline_multiplier"])),
                      (float(pulse_cfg["start_h"]), float(pulse_cfg["end_h"]), float(pulse_cfg["pulse_multiplier"])),
                      (float(pulse_cfg["end_h"]), float(config["admission_horizon_h"]),
                       float(pulse_cfg["baseline_multiplier"])))
    pulse_runs = []
    for seed in seeds:
        trace = _coupled_trace(scenario, seed, base_rate, pulse_segments, max_multiplier)
        result = run_shared_policy(scenario, trace, policy="D1", seed=seed)
        pulse_runs.append(_summarize(scenario, trace, result, "pulse_4x_24h_then_baseline",
                                     float(pulse_cfg["pulse_multiplier"]), seed,
                                     pulse_segments, base_rate))
    output = {
        "study_id": config["study_id"], "policy": "D1",
        "reference_scenario": scenario.scenario_id,
        "base_rate_per_h": base_rate,
        "source_generator_rate_per_h": baseline_rate,
        "lp_capacity_alerts_per_h": capacity,
        "config": config,
        "reproducibility": {"python": platform.python_version(),
                            "config_sha256": sha256(config_path.read_bytes()).hexdigest(),
                            "source_config_sha256": sha256(scenario.config_path.read_bytes()).hexdigest(),
                            "source_scenario_config_sha256": sha256(
                                (scenario.config_path.parent / "SOC_NEW_MODEL_CONOPS_REFERENCE_SOCTRA_SEVERITY_V1.json").read_bytes()).hexdigest(),
                            "runner_sha256": sha256(Path(__file__).read_bytes()).hexdigest(),
                            "paired_trace_method": config["coupling"]},
        "stationary_replicates": stationary,
        "pulse_replicates": pulse_runs,
        "validation_all_pass": all(
            all(value is True for key, value in row["validation"].items()
                if key != "junior_specialized_count") and
            row["validation"]["junior_specialized_count"] == 0
            for row in (*stationary, *pulse_runs)),
    }
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(output, indent=2, ensure_ascii=False, sort_keys=True) + "\n",
                           encoding="utf-8")
    return output


if __name__ == "__main__":
    result = run()
    print(json.dumps({"output": str(OUTPUT_PATH),
                      "capacity_alerts_per_h": result["lp_capacity_alerts_per_h"],
                      "stationary_replicates": len(result["stationary_replicates"]),
                      "pulse_replicates": len(result["pulse_replicates"]),
                      "validation_all_pass": result["validation_all_pass"]}, indent=2))
