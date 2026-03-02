from datetime import datetime, timezone


_calls: list[dict] = []
MAX_CALLS = 100


def add_call(
    call_id: str,
    direction: str,
    from_number: str,
    to_number: str,
    status: str = "initiated",
    ultravox_latency_ms: float | None = None,
) -> dict:
    record = {
        "call_id": call_id,
        "direction": direction,
        "from": from_number,
        "to": to_number,
        "status": status,
        "ultravox_latency_ms": round(ultravox_latency_ms, 1) if ultravox_latency_ms else None,
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }
    _calls.insert(0, record)
    if len(_calls) > MAX_CALLS:
        _calls.pop()
    return record


def update_call_status(call_id: str, status: str):
    for call in _calls:
        if call["call_id"] == call_id:
            call["status"] = status
            return


def get_calls() -> list[dict]:
    return list(_calls)


def get_analytics() -> dict:
    total = len(_calls)
    inbound = sum(1 for c in _calls if c["direction"] == "inbound")
    outbound = total - inbound
    latencies = [c["ultravox_latency_ms"] for c in _calls if c["ultravox_latency_ms"]]
    statuses = {}
    for c in _calls:
        s = c["status"]
        statuses[s] = statuses.get(s, 0) + 1

    return {
        "total_calls": total,
        "inbound": inbound,
        "outbound": outbound,
        "avg_latency_ms": round(sum(latencies) / len(latencies), 1) if latencies else None,
        "min_latency_ms": round(min(latencies), 1) if latencies else None,
        "max_latency_ms": round(max(latencies), 1) if latencies else None,
        "p95_latency_ms": round(sorted(latencies)[int(len(latencies) * 0.95)] if latencies else 0, 1) if latencies else None,
        "status_breakdown": statuses,
        "latency_history": [
            {"timestamp": c["timestamp"], "latency": c["ultravox_latency_ms"], "direction": c["direction"]}
            for c in reversed(_calls) if c["ultravox_latency_ms"]
        ],
    }
