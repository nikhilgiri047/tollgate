"""Advanced tollgate analysis features."""

import re


def traffic_flow_analysis(logs, threshold_ms=200):
    """Analyze traffic flow patterns and identify bottlenecks."""
    requests = []
    for log in logs:
        match = re.search(r'(\d+\.\d+)\s*ms', log.get("duration", ""))
        if match:
            duration = float(match.group(1))
            requests.append({"duration_ms": duration, timestamp: log.get("timestamp")})
    if not requests:
        return {"requests": 0, "avg_latency_ms": 0, "bottlenecks": [], "flow_rate_rps": 0}
    durations = [r["duration_ms"] for r in requests]
    avg_latency = sum(durations) / len(durations)
    bottlenecks = [r for r in durations if r > threshold_ms]
    flow_rate = len(requests) / max(1, (requests[-1]["timestamp"] - requests[0]["timestamp"]) / 1000) if len(requests) > 1 else len(requests)
    return {
        "requests": len(requests),
        "avg_latency_ms": round(avg_latency, 2),
        "bottlenecks": len(bottlenecks),
        "flow_rate_rps": round(flow_rate, 2),
        "slow_request_ratio": round(len(bottlenecks) / len(durations) * 100),
    }


def toll_rate_optimization(logs, target_rate):
    """Optimize toll rates based on traffic patterns."""
    total_tolls = sum(1 for log in logs if log.get("toll_charged", False))
    revenue = total_tolls * target_rate
    if total_tolls == 0:
        return {"total_tolls": 0, "estimated_revenue": 0, "optimization": "no_data", "adjustment": 0}
    avg_toll_interval = len(logs) / max(1, (logs[-1].get("timestamp", 0) - logs[0].get("timestamp", 0)) / 1000)
    # Calculate optimal rate based on demand elasticity
    demand = len(logs)
    if demand > 1000:  # high demand
        optimal_rate = target_rate * 0.95  # slight discount
    elif demand > 100:  # medium demand
        optimal_rate = target_rate
    else:  # low demand
        optimal_rate = target_rate * 1.1  # incentive rate
    return {
        "total_tolls": total_tolls,
        "estimated_revenue": round(revenue, 2),
        "optimal_rate": round(optimal_rate, 4),
        "adjustment_percent": round((optimal_rate / target_rate - 1) * 100, 2),
    }


def queue_depth_analysis(logs, max_depth=100):
    """Analyze queue depths and identify overflow conditions."""
    queue_sizes = []
    current_queue = 0
    max_queue = 0
    overflow_events = 0
    for log in logs:
        action = log.get("action", "")
        if action == "request_arrive":
            current_queue += 1
            max_queue = max(max_queue, current_queue)
            if current_queue > max_depth:
                overflow_events += 1
                current_queue = max_depth  # cap
        elif action == "request_complete":
            current_queue = max(0, current_queue - 1)
        queue_sizes.append(current_queue)
    return {
        "max_queue_depth": max_queue,
        "avg_queue_depth": round(sum(queue_sizes) / len(queue_sizes), 2) if queue_sizes else 0,
        "overflow_events": overflow_events,
        "queue_utilization": round(max_queue / max_depth * 100),
    }