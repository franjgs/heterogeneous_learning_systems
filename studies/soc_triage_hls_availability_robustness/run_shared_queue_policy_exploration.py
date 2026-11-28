"""Paired D1/P1/HLS-B exploration on the shared junior/senior queue only."""
from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import replace
from hashlib import sha256
import json
from math import isclose
from pathlib import Path
import platform
import statistics
import sys
from types import MappingProxyType
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "src"), str(ROOT)]

from studies.soc_triage_hls_availability_robustness.scenario_loader import (  # noqa: E402
    ClassifierOperatingPoint,
)
from studies.soc_triage_hls_availability_robustness.shared_queue import (  # noqa: E402
    ORDINARY, SPECIALIZED, SharedTrace, _beta22_conditional_means,
    _conditional_mean, _routing_probabilities, assess_shared_capacity,
    generate_shared_trace, load_shared_scenario, run_shared_policy, task_class,
)

HERE = Path(__file__).resolve().parent
CONFIG_PATH = HERE / "config/SOC_SHARED_QUEUE_D1_P1_HLSB_EXPLORATION_V1.json"
OUTPUT_PATH = HERE / "results/SOC_SHARED_QUEUE_D1_P1_HLSB_EXPLORATION_V1.json"
POLICIES = ("D1", "P1", "HLS-B")
T_CRITICAL_DF4 = 2.7764451051977987


def _digest(value) -> str:
    return sha256(json.dumps(value, sort_keys=True, separators=(",", ":"),
                           default=str).encode()).hexdigest()


def _quantiles(values):
    values = sorted(float(x) for x in values)
    if not values:
        return {"mean": None, "p50": None, "p90": None, "p99": None, "max": None}
    def q(p):
        index = (len(values) - 1) * p
        lo, hi = int(index), min(int(index) + 1, len(values) - 1)
        return values[lo] + (values[hi] - values[lo]) * (index - lo)
    return {"mean": statistics.fmean(values), "p50": q(.5), "p90": q(.9),
            "p99": q(.99), "max": values[-1]}


def _segments(profile, admission):
    return tuple((float(x["start_h"]), float(x["end_h"]), float(x["multiplier"]))
                 for x in profile["segments"])


def _target_exposure(t, segments):
    return sum(max(0.0, min(float(t), end) - start) * mult
               for start, end, mult in segments)


def _invert_exposure(value, segments):
    for start, end, mult in segments:
        exposure = (end - start) * mult
        if value <= exposure + 1e-12:
            return start + max(0.0, value) / mult
        value -= exposure
    raise ValueError("paired point process exceeds the target exposure")


def _scenario_for(base_scenario, classifier, prevalence, capacity):
    source = base_scenario.source
    generation = dict(source.generation)
    points = dict(generation["classifiers"])
    point = ClassifierOperatingPoint(
        classifier["id"], classifier["name"], "A+C", float(classifier["pD"]),
        float(classifier["pFA"]), float(classifier["BA"]))
    points[point.id] = point
    generation["classifier_default"] = point.id
    generation["classifiers"] = MappingProxyType(points)
    demand = dict(source.demand_profile)
    projects = tuple(demand["class_mix"])
    demand["sensitivity_by_class"] = MappingProxyType({p: point.p_detection for p in projects})
    demand["false_positive_rate_by_class"] = MappingProxyType({p: point.p_false_alarm for p in projects})
    selected_source = replace(source, generation=MappingProxyType(generation),
                              demand_profile=MappingProxyType(demand))
    need_prevalence = MappingProxyType({p: float(prevalence) for p in projects})

    p_need_mean, p_ordinary_mean = _beta22_conditional_means(float(prevalence))
    params = selected_source.generation["parameters"]
    alpha = float(params.get("alpha", 1.0))
    beta = float(params.get("difficulty_service_beta", 0.0))
    gamma = float(params.get("gamma", 1.0))
    resources = []
    for resource in base_scenario.organization.resources:
        forecast = {}
        for project_name in projects:
            for kind, cells in ((ORDINARY, ("TN", "FN")),
                                (SPECIALIZED, ("TP", "FP"))):
                key = task_class(project_name, kind)
                if key not in resource.service_by_class:
                    continue
                p_cell = _routing_probabilities(float(prevalence), point.p_detection,
                                                point.p_false_alarm)
                conditional_q = _conditional_mean(p_cell, p_need_mean,
                                                  p_ordinary_mean, cells)
                mass = sum(p_cell[cell] for cell in cells)
                if kind == ORDINARY:
                    route_factor = ((p_cell["TN"] + p_cell["FN"] * gamma) / mass
                                    if mass else 1.0)
                else:
                    route_factor = ((p_cell["TP"] + p_cell["FP"] * alpha) / mass
                                    if mass else 1.0)
                forecast[key] = (float(resource.service_by_class[key]) *
                                 (1 + beta * (conditional_q - .5)) * route_factor)
        resources.append(replace(resource, forecast_service_by_class=MappingProxyType(forecast)))
    organization = replace(base_scenario.organization, resources=tuple(resources))
    hlsb = replace(base_scenario.hlsb, capacity_per_h=float(capacity))
    return replace(base_scenario, source=selected_source, organization=organization,
                   hlsb=hlsb, prevalence_by_project=need_prevalence)


def _paired_trace(scenario, seed, profile, base_rate, max_multiplier):
    source = scenario.source
    demand = dict(source.demand_profile)
    peak_rate = base_rate * max_multiplier
    class_mix = demand["class_mix"]
    demand["regimes"] = ({"name": "paired_peak", "start_h": 0.0,
                          "end_h": float(source.settings.admission_horizon),
                          "arrival_rate_by_class": MappingProxyType({
                              project: peak_rate * float(class_mix[project])
                              for project in class_mix})},)
    demand["arrival_intensity_total_per_h"] = peak_rate
    peak_source = replace(source, demand_profile=MappingProxyType(demand))
    peak_scenario = replace(scenario, source=peak_source)
    marked = generate_shared_trace(peak_scenario, seed)
    source_rate = peak_rate
    admission = float(source.settings.admission_horizon)
    segments = _segments(profile, admission)
    target_exposure = _target_exposure(admission, segments)
    alerts = []
    for alert in marked.alerts:
        coordinate = alert.arrival * source_rate / base_rate
        if coordinate > target_exposure:
            continue
        arrival = _invert_exposure(coordinate, segments)
        offset = alert.deadline - alert.arrival
        from hls.rq1_allocation import Alert
        alerts.append(Alert(alert.alert_id, arrival, alert.task_class, arrival + offset))
    contexts = {a.alert_id: marked.context_by_alert[a.alert_id] for a in alerts}
    return SharedTrace(tuple(alerts), contexts)


def _queue_series(scenario, trace, native, horizon):
    alerts = {a.alert_id: a for a in trace.alerts if a.arrival < scenario.source.settings.admission_horizon}
    contexts = trace.context_by_alert
    episodes = {x.alert_id: x for x in native.episodes if x.alert_id in alerts}
    arrivals, starts, completes = defaultdict(list), defaultdict(list), defaultdict(list)
    for aid, alert in alerts.items():
        arrivals[alert.arrival].append(aid)
    for aid, episode in episodes.items():
        if episode.start is not None and episode.start <= horizon:
            starts[episode.start].append(aid)
        if episode.completion is not None and episode.completion <= horizon:
            completes[episode.completion].append(aid)
    times = sorted({0.0, horizon, *arrivals, *starts, *completes})
    pending, busy = set(), {}
    rows, max_q = [], 0
    integral = Counter()
    blocked = Counter()
    for ix, now in enumerate(times):
        for aid in arrivals.get(now, ()):
            pending.add(aid)
            max_q = max(max_q, len(pending))
        for aid in completes.get(now, ()):
            episode = episodes[aid]
            busy.pop(episode.analyst_id, None)
        for aid in starts.get(now, ()):
            pending.discard(aid)
            busy[episodes[aid].analyst_id] = aid
        q_types = Counter(contexts[aid].research_type for aid in pending)
        free_junior = [aid for aid, role in scenario.organization.role_by_analyst.items()
                       if role == "junior" and aid not in busy]
        free_senior = [aid for aid, role in scenario.organization.role_by_analyst.items()
                       if role == "senior" and aid not in busy]
        rows.append({"time_h": now, "queue_length": len(pending),
                     "ordinary_pending": q_types[ORDINARY],
                     "specialized_pending": q_types[SPECIALIZED],
                     "free_juniors": len(free_junior), "free_seniors": len(free_senior),
                     "busy_analysts": dict(busy)})
        if ix + 1 < len(times):
            end = min(horizon, times[ix + 1])
            dt = max(0.0, end - now)
            integral["queue_alert_hours"] += len(pending) * dt
            integral["ordinary_alert_hours"] += q_types[ORDINARY] * dt
            integral["specialized_alert_hours"] += q_types[SPECIALIZED] * dt
            if q_types[SPECIALIZED] and not free_senior:
                exposure = q_types[SPECIALIZED] * dt
                blocked["all_seniors_busy_alert_hours"] += exposure
                if free_junior:
                    blocked["all_seniors_busy_juniors_free_alert_hours"] += exposure
                else:
                    blocked["all_staff_busy_alert_hours"] += exposure
            elif q_types[SPECIALIZED] and free_senior:
                blocked["specialized_wait_with_senior_free_alert_hours"] += q_types[SPECIALIZED] * dt
    hourly = []
    for hour in range(int(horizon)):
        states = [x for x in rows if hour <= x["time_h"] < hour + 1]
        worst = max(states, key=lambda x: x["queue_length"], default=None)
        at_end = next((x for x in reversed(rows) if x["time_h"] <= hour + 1), None)
        hourly.append({"hour": hour, "max_queue": worst["queue_length"] if worst else 0,
                       "end_queue": at_end["queue_length"] if at_end else 0,
                       "max_specialized_queue": max((x["specialized_pending"] for x in states), default=0)})
    return {"max_queue_including_arrival_epochs": max_q,
            "queue_alert_hours": dict(integral),
            "specialized_blocking": dict(blocked),
            "hourly": hourly, "event_states": rows}


def _mode_durations(native, horizon):
    mode, cursor = "D1", 0.0
    hours = Counter()
    switches = []
    decisions = (native.switches if hasattr(native, "switches") else
                 tuple(x for x in native.hlsa_history if x.switched))
    for decision in decisions:
        t = min(float(horizon), max(cursor, float(decision.time)))
        hours[mode] += t - cursor
        mode = decision.mode
        cursor = t
        switches.append({"time_h": decision.time, "mode_after_switch": decision.mode,
                         "pressure": decision.pressure, "pending": decision.pending,
                         "occupied": decision.occupied, "switched": decision.switched})
    hours[mode] += max(0.0, horizon - cursor)
    return {"switch_count": len(switches), "switches": switches,
            "hours_in_mode": dict(hours),
            "fraction_in_mode": {k: v / horizon for k, v in hours.items()}}


def _segment_cohorts(scenario, trace, profile):
    admitted = [a for a in trace.alerts if a.arrival < scenario.source.settings.admission_horizon]
    result = {}
    for segment in profile["segments"]:
        start, end = float(segment["start_h"]), float(segment["end_h"])
        result[segment["name"]] = {a.alert_id for a in admitted if start <= a.arrival < end}
    return result


def _run_episode(scenario, trace, profile, classifier, prevalence_id, prevalence,
                 profile_id, seed, policy, capacity_lp):
    # Use the frozen continuous engine for the normal path. If it reports
    # unfinished work at the evaluation cut, rerun this same deterministic
    # episode through the event-ledger adapter so queued/running jobs remain
    # observable. Backend identity was checked under stress by the smoke test.
    result = run_shared_policy(scenario, trace, policy=policy, seed=seed,
                               calendar_backend=False)
    used_event_ledger = False
    if result.pending_at_cutoff:
        result = run_shared_policy(scenario, trace, policy=policy, seed=seed,
                                   calendar_backend=True)
        used_event_ledger = True
    native = result.native_result
    horizon = float(scenario.source.settings.evaluation_horizon)
    admission = float(scenario.source.settings.admission_horizon)
    alerts = {a.alert_id: a for a in trace.alerts if a.arrival < admission}
    contexts = trace.context_by_alert
    assignments = {x.alert_id: x for x in result.assignments if x.alert_id in alerts}
    if hasattr(native, "episodes"):
        native_episodes = native.episodes
    else:
        native_episodes = tuple(SimpleNamespace(
            alert_id=aid,
            status=("completed_late" if assignment.completion > alerts[aid].deadline else "completed"),
            analyst_id=assignment.analyst_id, remaining_service_h=0.0,
            completion=assignment.completion, deadline=alerts[aid].deadline,
            suspension_h=0.0, start=assignment.start)
            for aid, assignment in assignments.items())
    episodes = {x.alert_id: x for x in native_episodes if x.alert_id in alerts}
    if len(episodes) != len(alerts):
        raise AssertionError("native episode ledger must contain every admitted alert")
    status_count = Counter(x.status for x in episodes.values())
    confusion = Counter("TP" if contexts[aid].need_l2 and contexts[aid].recommended_l2 else
                        "FN" if contexts[aid].need_l2 else
                        "FP" if contexts[aid].recommended_l2 else "TN" for aid in alerts)
    route = Counter(contexts[aid].research_type for aid in alerts)
    q_on_time, q_completed = [], []
    waits, resolutions, services = [], [], []
    sla = {}
    scores_by_id = {}
    for aid, episode in episodes.items():
        context = contexts[aid]
        assignment = assignments.get(aid)
        if episode.start is not None:
            waits.append(episode.start - alerts[aid].arrival)
        if episode.completion is not None:
            resolutions.append(episode.completion - alerts[aid].arrival)
            services.append(episode.completion - (episode.start or 0.0))
            quality = max(0.0, min(1.0, assignment.competence * (1 - .35 * context.difficulty)))
            q_completed.append(quality)
            if episode.completion <= alerts[aid].deadline and episode.completion <= horizon:
                q_on_time.append(quality)
            scores_by_id[aid] = {"quality": quality,
                                 "timely": episode.completion <= alerts[aid].deadline and episode.completion <= horizon}
        key = (context.severity, context.research_type)
        row = sla.setdefault(key, {"arrivals": 0, "on_time": 0, "late": 0, "pending": 0})
        row["arrivals"] += 1
        if episode.completion is None or episode.completion > horizon:
            row["pending"] += 1
        elif episode.completion <= alerts[aid].deadline:
            row["on_time"] += 1
        else:
            row["late"] += 1
    for severity in scenario.source.demand_profile["severity_order"]:
        for kind in (ORDINARY, SPECIALIZED):
            sla.setdefault((severity, kind), {"arrivals": 0, "on_time": 0, "late": 0, "pending": 0})

    work_by_analyst = Counter()
    work_by_role_type = Counter()
    admission_work_by_analyst = Counter()
    # Native work segments include finished and in-progress jobs, clipped to
    # the exact reported horizon windows; no planned future work is counted.
    work_segments = (native.work_segments if hasattr(native, "work_segments") else
                     tuple((x.alert_id, x.analyst_id, x.start, x.completion)
                           for x in result.assignments))
    for aid, analyst_id, start, end in work_segments:
        alert_context = contexts[aid]
        work_eval = max(0.0, min(horizon, end) - max(0.0, start))
        work_adm = max(0.0, min(admission, end) - max(0.0, start))
        work_by_analyst[analyst_id] += work_eval
        admission_work_by_analyst[analyst_id] += work_adm
        role = scenario.organization.role(analyst_id)
        work_by_role_type[(role, alert_context.research_type)] += work_eval
    capacities = {"admission_h": admission, "evaluation_h": horizon}
    individual = {}
    for resource in scenario.organization.resources:
        aid = resource.analyst.analyst_id
        staff_assignments = [episodes[x.alert_id] for x in episodes.values()
                             if x.analyst_id == aid]
        individual[aid] = {
            "role": scenario.organization.role(aid),
            "investigations_started": len(staff_assignments),
            "service_h_admission": admission_work_by_analyst[aid],
            "service_h_evaluation": work_by_analyst[aid],
            "available_h_admission": capacities["admission_h"],
            "available_h_evaluation": capacities["evaluation_h"],
            "utilization_admission": admission_work_by_analyst[aid] / admission,
            "utilization_evaluation": work_by_analyst[aid] / horizon,
            "work_h_by_type_evaluation": {
                kind: sum(max(0.0, min(horizon, end) - max(0.0, start))
                          for alert_id, analyst_id, start, end in work_segments
                          if analyst_id == aid and contexts[alert_id].research_type == kind)
                for kind in (ORDINARY, SPECIALIZED)},
        }
    queue = _queue_series(scenario, trace,
                          SimpleNamespace(episodes=tuple(episodes.values())), horizon)
    group_ids = _segment_cohorts(scenario, trace, profile)
    cohort_results = {}
    for name, ids in group_ids.items():
        cohort_on_time = [scores_by_id[x]["quality"] for x in ids
                          if x in scores_by_id and scores_by_id[x]["timely"]]
        cohort_wait = [episodes[x].start - alerts[x].arrival for x in ids
                       if episodes[x].start is not None]
        cohort_resolution = [episodes[x].completion - alerts[x].arrival for x in ids
                             if episodes[x].completion is not None and
                             episodes[x].completion <= horizon]
        cohort_service = [episodes[x].completion - episodes[x].start for x in ids
                          if episodes[x].completion is not None and
                          episodes[x].completion <= horizon and episodes[x].start is not None]
        cohort_completed_quality = [scores_by_id[x]["quality"] for x in ids
                                    if x in scores_by_id and
                                    episodes[x].completion is not None and
                                    episodes[x].completion <= horizon]
        n = len(ids)
        cohort_ontime_count = sum(episodes[x].completion is not None and
                                  episodes[x].completion <= alerts[x].deadline and
                                  episodes[x].completion <= horizon for x in ids)
        cohort_late_count = sum(episodes[x].completion is not None and
                                episodes[x].completion <= horizon and
                                episodes[x].completion > alerts[x].deadline for x in ids)
        cohort_pending_count = sum(episodes[x].completion is None or
                                   episodes[x].completion > horizon for x in ids)
        cohort_results[name] = {
            "arrivals": n,
            "R_over_N_shared": sum(cohort_on_time) / n if n else 0.0,
            "on_time_count": cohort_ontime_count,
            "late_count": cohort_late_count,
            "pending_count": cohort_pending_count,
            "sla_fraction_on_time": cohort_ontime_count / n if n else 0.0,
            "sla_fraction_late": cohort_late_count / n if n else 0.0,
            "sla_fraction_pending": cohort_pending_count / n if n else 0.0,
            "mean_quality_among_completed": statistics.fmean(cohort_completed_quality) if cohort_completed_quality else None,
            "mean_quality_on_time": statistics.fmean(cohort_on_time) if cohort_on_time else None,
            "wait_h": _quantiles(cohort_wait),
            "resolution_h_completed": _quantiles(cohort_resolution),
            "service_h_completed": _quantiles(cohort_service),
        }
    operational_phases = {}
    for segment in profile["segments"]:
        phase = segment["name"]
        start_h, end_h = float(segment["start_h"]), float(segment["end_h"])
        duration_h = end_h - start_h
        phase_rows = [x for x in queue["hourly"] if start_h <= x["hour"] < end_h]
        phase_work = Counter()
        for alert_id, analyst_id, work_start, work_end in work_segments:
            overlap = max(0.0, min(end_h, work_end) - max(start_h, work_start))
            if overlap:
                role = scenario.organization.role(analyst_id)
                phase_work[(role, contexts[alert_id].research_type)] += overlap
        phase_arrivals = [aid for aid in alerts if start_h <= alerts[aid].arrival < end_h]
        phase_confusion = Counter("TP" if contexts[aid].need_l2 and contexts[aid].recommended_l2 else
                                  "FN" if contexts[aid].need_l2 else
                                  "FP" if contexts[aid].recommended_l2 else "TN"
                                  for aid in phase_arrivals)
        phase_senior_total = sum(phase_work[("senior", kind)] for kind in (ORDINARY, SPECIALIZED))
        operational_phases[phase] = {
            "start_h": start_h, "end_h": end_h,
            "arrivals": len(phase_arrivals),
            "confusion_counts": {k: phase_confusion.get(k, 0) for k in ("TP", "FP", "TN", "FN")},
            "work_h_by_role_type": {f"{role}_{kind}": phase_work[(role, kind)]
                                     for role in ("junior", "senior")
                                     for kind in (ORDINARY, SPECIALIZED)},
            "utilization_by_role": {
                role: sum(phase_work[(role, kind)] for kind in (ORDINARY, SPECIALIZED)) /
                (duration_h * sum(scenario.organization.role(r.analyst.analyst_id) == role
                                  for r in scenario.organization.resources))
                for role in ("junior", "senior")},
            "senior_ordinary_work_fraction": phase_work[("senior", ORDINARY)] / phase_senior_total
            if phase_senior_total else None,
            "queue_max_length": max((x["max_queue"] for x in phase_rows), default=0),
            "specialized_queue_max_length": max((x["max_specialized_queue"] for x in phase_rows), default=0),
            "queue_active_hours": sum(x["max_queue"] > 0 for x in phase_rows),
            "mean_hour_end_queue_length": statistics.fmean(x["end_queue"] for x in phase_rows)
            if phase_rows else 0.0,
            "queue_length_at_phase_end": phase_rows[-1]["end_queue"] if phase_rows else 0,
        }
    n = len(alerts)
    senior_work = sum(work_by_role_type[("senior", k)] for k in (ORDINARY, SPECIALIZED))
    primary = sum(q_on_time) / n if n else 0.0
    counts = {k: confusion.get(k, 0) for k in ("TP", "FP", "TN", "FN")}
    summary = {
        "condition": f"{classifier['id']}|{prevalence_id}|{profile_id}",
        "classifier_id": classifier["id"], "classifier_name": classifier["name"],
        "prevalence_id": prevalence_id, "configured_need_prevalence": prevalence,
        "profile_id": profile_id, "policy": policy, "seed": seed,
        "admitted_alerts": n,
        "trace_sha256": _digest([(a.alert_id, a.arrival, a.task_class, a.deadline,
                                  contexts[a.alert_id].project, contexts[a.alert_id].severity,
                                  contexts[a.alert_id].difficulty, contexts[a.alert_id].need_l2,
                                  contexts[a.alert_id].recommended_l2)
                                 for a in sorted(alerts.values(), key=lambda x: x.alert_id)]),
        "confusion_counts": counts,
        "realized_need_prevalence": (counts["TP"] + counts["FN"]) / n if n else 0,
        "specialized_recommendation_fraction": (counts["TP"] + counts["FP"]) / n if n else 0,
        "investigations_by_type": {ORDINARY: route[ORDINARY], SPECIALIZED: route[SPECIALIZED]},
        "status_counts": {k: status_count.get(k, 0) for k in
                          ("completed", "completed_late", "running", "queued")},
        "balance_admitted_equals_statuses": sum(status_count.values()) == n,
        "R_over_N_shared": primary,
        "sla_fraction_on_time": sum(row["on_time"] for row in sla.values()) / n if n else 0,
        "sla_fraction_late": sum(row["late"] for row in sla.values()) / n if n else 0,
        "sla_fraction_pending": sum(row["pending"] for row in sla.values()) / n if n else 0,
        "quality_mean_completed": statistics.fmean(q_completed) if q_completed else None,
        "quality_mean_on_time": statistics.fmean(q_on_time) if q_on_time else None,
        "wait_h": _quantiles(waits), "service_h_completed": _quantiles(services),
        "resolution_h_completed": _quantiles(resolutions),
        "offered_work_expected_h_by_type": dict(result.offered_work_by_type_h),
        "executed_work_h_by_role_type_evaluation": {
            f"{role}_{kind}": work_by_role_type[(role, kind)]
            for role in ("junior", "senior") for kind in (ORDINARY, SPECIALIZED)},
        "senior_ordinary_work_fraction": work_by_role_type[("senior", ORDINARY)] / senior_work if senior_work else 0,
        "utilization_by_analyst": individual,
        "utilization_by_role": {
            role: {
                "admission": sum(admission_work_by_analyst[aid] for aid, r in scenario.organization.role_by_analyst.items() if r == role) /
                            (sum(r == role for r in scenario.organization.role_by_analyst.values()) * admission),
                "evaluation": sum(work_by_analyst[aid] for aid, r in scenario.organization.role_by_analyst.items() if r == role) /
                             (sum(r == role for r in scenario.organization.role_by_analyst.values()) * horizon),
            } for role in ("junior", "senior")},
        "sla_by_severity_and_type": [
            {"severity": key[0], "research_type": key[1], **value}
            for key, value in sorted(sla.items())],
        "specialized_pending_at_cutoff": sum(
            contexts[aid].research_type == SPECIALIZED and
            (ep.completion is None or ep.completion > horizon)
            for aid, ep in episodes.items()),
        "ordinary_pending_at_cutoff": sum(
            contexts[aid].research_type == ORDINARY and
            (ep.completion is None or ep.completion > horizon)
            for aid, ep in episodes.items()),
        "queue_max_length": queue["max_queue_including_arrival_epochs"],
        "queue_alert_hours": queue["queue_alert_hours"],
        "specialized_blocking": queue["specialized_blocking"],
        "queue_hourly": queue["hourly"],
        "cohorts_by_demand_segment": cohort_results,
        "operating_phases": operational_phases,
        "hlsb_modes": _mode_durations(native, horizon) if policy == "HLS-B" else None,
        "hlsb_switch_count": (len(native.switches) if hasattr(native, "switches") else
                              sum(x.switched for x in native.hlsa_history)),
        "dispatch_epochs": (native.dispatch_epochs if hasattr(native, "dispatch_epochs")
                            else native.dispatch_decisions),
        "p1_dispatch_epochs": (native.p1_dispatch_epochs if hasattr(native, "p1_dispatch_epochs")
                               else native.dispatch_decisions if policy == "P1" else
                               sum(x.mode == "P1" for x in native.hlsa_history)),
        "capacity_lp_for_classifier_prevalence": capacity_lp,
        "pressure_reference_capacity_per_h": scenario.hlsb.capacity_per_h,
    }
    validations = {
        "all_alerts_have_exactly_one_episode": len(episodes) == n and sum(status_count.values()) == n,
        "no_duplicate_terminal_assignments": len(assignments) == len(result.assignments),
        "junior_never_specialized": all(
            not (scenario.organization.role(assignments[aid].analyst_id) == "junior" and
                 contexts[aid].research_type == SPECIALIZED) for aid in assignments),
        "one_analyst_never_overlaps": all(
            (first.completion if first.completion is not None else horizon) <= second.start + 1e-10
            for analyst_id in scenario.organization.role_by_analyst
            for rows in [[e for e in episodes.values() if e.analyst_id == analyst_id and e.start is not None]]
            for first, second in zip(sorted(rows, key=lambda x: x.start),
                                     sorted(rows, key=lambda x: x.start)[1:])),
        "route_matches_recommendation": all(
            (contexts[aid].research_type == SPECIALIZED) == contexts[aid].recommended_l2
            for aid in alerts),
        "sla_groups_balance": all(
            row["arrivals"] == row["on_time"] + row["late"] + row["pending"]
            for row in sla.values()),
        "service_utilization_within_available_capacity": all(
            0 <= x["utilization_evaluation"] <= 1 + 1e-8 for x in individual.values()),
        "no_alert_transfers": len(assignments) <= n,
    }
    if not all(validations.values()):
        raise AssertionError(f"shared queue policy validation failed: {validations}")
    summary["event_ledger_fallback_used"] = used_event_ledger
    return {"summary": summary, "validation": validations,
            }


def _backend_equivalence_smoke(base, config, capacity):
    """Compare both existing 24x7 adapters on a switching stress trace."""
    classifier = config["classifiers"][0]
    prevalence_row = next(x for x in config["prevalence_scenarios"]
                          if x["id"] == config["design"]["full_factorial_prevalence_id"])
    prevalence = float(prevalence_row["value"])
    profile = next(x for x in config["demand_profiles"] if x["id"] == "pulse_4_5x_24h")
    seed = int(config["seed_replicates"][0])
    scenario = _scenario_for(base, classifier, prevalence, capacity)
    trace = _paired_trace(scenario, seed, profile,
                          float(config["base_arrival_rate_per_h"]), 4.5)
    checks = {}
    for policy in POLICIES:
        direct = run_shared_policy(scenario, trace, policy=policy, seed=seed,
                                   calendar_backend=False)
        observable = run_shared_policy(scenario, trace, policy=policy, seed=seed,
                                       calendar_backend=True)
        expected_metrics = direct.native_result.after_drain
        observed_sla = observable.sla_by_severity_type
        sla_on_time = sum(x.completed_within_sla for x in observed_sla)
        sla_late = sum(x.completed_late for x in observed_sla)
        sla_pending = sum(x.pending for x in observed_sla)
        direct_utils = dict(expected_metrics.utilization_by_analyst)
        assignments_equal = direct.assignments == observable.assignments
        utilization_equal = all(isclose(direct_utils[k], observable.utilization_by_analyst[k],
                                        rel_tol=0, abs_tol=1e-10)
                                for k in direct_utils)
        switch_equal = True
        if policy == "HLS-B":
            direct_switches = [x for x in direct.native_result.hlsa_history if x.switched]
            calendar_switches = list(observable.native_result.switches)
            switch_equal = len(direct_switches) == len(calendar_switches) and all(
                a == b for a, b in zip(direct_switches, calendar_switches))
        checks[policy] = {
            "assignments_identical": assignments_equal,
            "sla_group_totals_match_direct_after_drain":
                (sla_on_time == expected_metrics.completed_within_sla and
                 sla_late == expected_metrics.completed_late and
                 sla_pending == expected_metrics.pending),
            "pending_count_matches": observable.pending_at_cutoff == expected_metrics.pending,
            "utilization_per_analyst_abs_tol_1e_10": utilization_equal,
            "wait_service_resolution_match_abs_tol_1e_10": all(
                isclose(x, y, rel_tol=0, abs_tol=1e-10)
                for x, y in ((direct.mean_wait_h, observable.mean_wait_h),
                             (direct.mean_service_h, observable.mean_service_h),
                             (direct.mean_resolution_h, observable.mean_resolution_h))),
            "hlsb_switches_match": switch_equal,
        }
        if not all(checks[policy].values()):
            raise AssertionError(f"continuous/calendar adapter divergence for {policy}: {checks[policy]}")
    return {"trace_sha256": _digest([(a.alert_id, a.arrival, a.task_class, a.deadline)
                                     for a in trace.alerts]),
            "profile": profile["id"], "seed": seed, "policies": checks,
            "all_pass": all(all(x.values()) for x in checks.values())}


def _paired_summary(episodes, t_critical=None):
    by_condition = defaultdict(dict)
    for item in episodes:
        s = item["summary"]
        by_condition[s["condition"]].setdefault(s["seed"], {})[s["policy"]] = s
    summaries = []
    for condition, seed_rows in sorted(by_condition.items()):
        policy_summaries = {}
        for policy in POLICIES:
            rows = [v[policy] for _, v in sorted(seed_rows.items())]
            def desc(key):
                values = [r[key] for r in rows if r[key] is not None]
                if not values:
                    return {"n": 0, "mean": None, "sd": None}
                return {"n": len(values), "mean": statistics.fmean(values),
                        "sd": statistics.stdev(values) if len(values) > 1 else 0.0}
            policy_summaries[policy] = {
                key: desc(key) for key in ("R_over_N_shared", "sla_fraction_on_time",
                                          "sla_fraction_late", "sla_fraction_pending",
                                          "quality_mean_completed", "quality_mean_on_time",
                                          "queue_max_length",
                                          "senior_ordinary_work_fraction",
                                          "specialized_pending_at_cutoff")}
            for metric in ("wait_h", "resolution_h_completed"):
                for quantile in ("mean", "p90", "p99"):
                    vals = [r[metric][quantile] for r in rows if r[metric][quantile] is not None]
                    policy_summaries[policy][f"{metric}_{quantile}"] = {
                        "n": len(vals), "mean": statistics.fmean(vals) if vals else None,
                        "sd": statistics.stdev(vals) if len(vals) > 1 else (0.0 if vals else None)}
            policy_summaries[policy]["hlsb_switches_per_episode"] = desc("hlsb_switch_count")
        paired = {}
        for contrast, left, right in (("HLSB_minus_D1", "HLS-B", "D1"),
                                      ("HLSB_minus_P1", "HLS-B", "P1"),
                                      ("P1_minus_D1", "P1", "D1")):
            diffs = [seed_rows[s][left]["R_over_N_shared"] - seed_rows[s][right]["R_over_N_shared"]
                     for s in sorted(seed_rows)]
            mean = statistics.fmean(diffs)
            sd = statistics.stdev(diffs) if len(diffs) > 1 else 0.0
            critical = T_CRITICAL_DF4 if t_critical is None else float(t_critical)
            half = critical * sd / (len(diffs) ** .5) if len(diffs) > 1 else 0.0
            paired[contrast] = {"n_paired_seeds": len(diffs), "mean_difference": mean,
                                "sd_difference": sd,
                                "exploratory_t_95_ci": [mean - half, mean + half],
                                "positive_seed_differences": sum(x > 0 for x in diffs),
                                "per_seed_differences": diffs}
        signatures_match = all(
            all(v[p]["trace_sha256"] == v["D1"]["trace_sha256"] for p in POLICIES)
            for v in seed_rows.values())
        summaries.append({"condition": condition, "n_seeds": len(seed_rows),
                          "policies": policy_summaries, "paired_R_over_N": paired,
                          "same_trace_across_policies": signatures_match})
    return summaries


def run(config_path=CONFIG_PATH, output_path=OUTPUT_PATH, *, progress=True,
        progress_every=1, t_critical=None):
    config = json.loads(Path(config_path).read_text(encoding="utf-8"))
    base = load_shared_scenario()
    base_capacity = assess_shared_capacity(base).maximum_arrivals_per_h
    expected_capacity = float(config["hlsb_pressure_normalization"]["shared_capacity_lp_reference_per_h"])
    if abs(base_capacity - expected_capacity) > 1e-8:
        raise ValueError(f"shared LP reference capacity changed: {base_capacity} != {expected_capacity}")
    scenario_rows = {p["id"]: p for p in config["demand_profiles"]}
    prevalence_rows = {p["id"]: p for p in config["prevalence_scenarios"]}
    core_p = config["design"]["full_factorial_prevalence_id"]
    matrix = [(core_p, clf, profile_id)
              for clf in config["classifiers"]
              for profile_id in config["design"]["full_factorial_profiles"]]
    matrix += [(prev_id, clf, profile_id)
               for prev_id in config["design"]["higher_prevalence_ids"]
               for clf in config["classifiers"]
               for profile_id in config["design"]["higher_prevalence_profiles"]]
    max_multiplier = max(seg["multiplier"] for p in config["demand_profiles"]
                         for seg in p["segments"])
    episodes = []
    pair_checks = []
    capacity_cache = {}
    for prevalence_id, classifier, profile_id in matrix:
        p_value = float(prevalence_rows[prevalence_id]["value"])
        profile = scenario_rows[profile_id]
        segments = _segments(profile, config["admission_horizon_h"])
        for seed in config["seed_replicates"]:
            completed = len(episodes)
            seed_index = config["seed_replicates"].index(seed)
            if progress and (seed_index % max(1, int(progress_every)) == 0 or
                             seed_index + 1 == len(config["seed_replicates"])):
                print(f"[exploration] {completed}/{len(matrix) * len(config['seed_replicates']) * len(POLICIES)} "
                      f"condition={profile_id} classifier={classifier['id']} "
                      f"prevalence={prevalence_id} seed={seed}", flush=True)
            scenario = _scenario_for(base, classifier, p_value, base_capacity)
            capacity_key = (classifier["id"], prevalence_id)
            if capacity_key not in capacity_cache:
                capacity_cache[capacity_key] = assess_shared_capacity(scenario).maximum_arrivals_per_h
            condition_capacity = capacity_cache[capacity_key]
            trace = _paired_trace(scenario, int(seed), profile,
                                  float(config["base_arrival_rate_per_h"]), max_multiplier)
            per_policy = []
            for policy in POLICIES:
                item = _run_episode(scenario, trace, profile, classifier, prevalence_id,
                                    p_value, profile_id, int(seed), policy, condition_capacity)
                per_policy.append(item)
                episodes.append(item)
            hashes = {x["summary"]["trace_sha256"] for x in per_policy}
            if len(hashes) != 1:
                raise AssertionError("policy runs did not share the exact trace")
            pair_checks.append({"condition": per_policy[0]["summary"]["condition"],
                                "seed": int(seed), "trace_sha256": hashes.pop(),
                                "policies": list(POLICIES), "same_trace": True})
    summaries = _paired_summary(episodes, t_critical=t_critical)
    backend_smoke = _backend_equivalence_smoke(base, config, base_capacity)
    result = {
        "study_id": config["study_id"], "policy_scope": list(POLICIES),
        "organization": {"scenario_id": base.scenario_id, "queue_name": base.organization.queue_name,
                         "juniors": 5, "seniors": 3, "availability": "24x7",
                         "investigations_per_alert": 1},
        "config": config,
        "capacity": {"reference_shared_lp_max_arrivals_per_h": base_capacity,
                     "normalization_formula": config["hlsb_pressure_normalization"]["formula"],
                     "hysteresis_window_low_high_unchanged": [base.hlsb.window_h, base.hlsb.low, base.hlsb.high],
                     "old_capacity_per_h": config["hlsb_pressure_normalization"]["source_capacity_per_h"],
                     "corrected_capacity_per_h": base_capacity,
                     "derived_trigger_rates_per_h": {
                         "enter_P1_at_or_above": base_capacity * base.hlsb.high,
                         "return_D1_at_or_below": base_capacity * base.hlsb.low}},
        "method": {"paired_unit": "seed within the same classifier × prevalence × demand-profile condition",
                   "seeds": config["seed_replicates"],
                   "episodes": len(episodes), "conditions": len(matrix),
                   "policies_per_condition_seed": 3,
                   "statistics": "paired mean differences with sample SD and two-sided t 95% CI (df=4); exploratory, no multiplicity correction",
                   "primary_metric": config["primary_metric"],
                   "same_trace_validation": all(x["same_trace"] for x in pair_checks),
                   "backend_equivalence_smoke": backend_smoke},
        "reproducibility": {"python": platform.python_version(),
                            "runner_sha256": sha256(Path(__file__).read_bytes()).hexdigest(),
                            "config_sha256": sha256(Path(config_path).read_bytes()).hexdigest(),
                            "shared_config_sha256": sha256(base.config_path.read_bytes()).hexdigest(),
                            "source_scenario_config_sha256": sha256(
                                (base.config_path.parent / "SOC_NEW_MODEL_CONOPS_REFERENCE_SOCTRA_SEVERITY_V1.json").read_bytes()).hexdigest()},
        "paired_trace_checks": pair_checks,
        "condition_summaries": summaries,
        "episodes": episodes,
        "validation_all_pass": all(all(x["validation"].values()) for x in episodes),
    }
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(result, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
                           encoding="utf-8")
    return result


if __name__ == "__main__":
    report = run()
    print(json.dumps({"output": str(OUTPUT_PATH), "conditions": report["method"]["conditions"],
                      "episodes": report["method"]["episodes"],
                      "validation_all_pass": report["validation_all_pass"],
                      "capacity": report["capacity"]}, indent=2))
