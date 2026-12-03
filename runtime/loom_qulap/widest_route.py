"""Dated single-chain capacity and independent threshold verification."""
from datetime import date

from .model import ModelError


def _day(value):
    if not isinstance(value, str):
        raise ModelError("expected an ISO calendar date (YYYY-MM-DD)")
    try:
        parsed = date.fromisoformat(value)
    except ValueError as exc:
        raise ModelError("invalid ISO calendar date") from exc
    if parsed.isoformat() != value:
        raise ModelError("expected an ISO calendar date (YYYY-MM-DD)")
    return value


def _node(value):
    if not isinstance(value, str) or not value.strip():
        raise ModelError("node identifiers must be nonempty strings")
    return value


def _events(edges, source, target, as_of):
    _node(source)
    _node(target)
    if source == target:
        raise ModelError("supply distinct source and target nodes")
    if as_of is not None:
        _day(as_of)
    if not isinstance(edges, list):
        raise ModelError("edges must be a list")
    events = []
    for index, edge in enumerate(edges):
        if not isinstance(edge, dict):
            raise ModelError("each edge must be a map")
        day = _day(edge.get("date"))
        start, end = _node(edge.get("from")), _node(edge.get("to"))
        capacity = edge.get("cents")
        if type(capacity) is not int or capacity < 0:
            raise ModelError("edge capacities must be nonnegative integer cents")
        if as_of is None or day <= as_of:
            events.append((day, index, start, end, capacity))
    return sorted(events)


def widest_route(edges, source, target, as_of=None):
    """One optimum witness. Each parent is the prefix that existed at that hop."""
    events = _events(edges, source, target, as_of)
    best, tip, parent = {}, {}, {}
    for _, index, start, end, capacity in events:
        if end == source:
            continue
        candidate = capacity if start == source else min(best.get(start, 0), capacity)
        if candidate > best.get(end, 0):
            parent[index] = tip.get(start)
            tip[end] = index
            best[end] = candidate
    route = []
    index = tip.get(target)
    while index is not None:
        route.append(index)
        index = parent[index]
    return {"source": source, "target": target, "as_of": as_of,
            "reachable": bool(route), "bottleneck_cents": best.get(target, 0),
            "edge_indices": route[::-1], "proof_effect": "NONE"}


def verify_route(edges, source, target, result, as_of=None):
    """Replay the submitted hops, then test reachability strictly above the claim."""
    events = _events(edges, source, target, as_of)
    if not isinstance(result, dict):
        raise ModelError("result must be a route map")
    amount, path = result.get("bottleneck_cents"), result.get("edge_indices")
    if (type(amount) is not int or amount < 0 or not isinstance(path, list)
            or any(type(index) is not int for index in path)
            or result.get("reachable") is not bool(amount)
            or bool(path) != bool(amount) or result.get("source") != source
            or result.get("target") != target or "as_of" not in result
            or result["as_of"] != as_of or result.get("proof_effect") != "NONE"):
        raise ModelError("invalid route claim or mismatched query")
    reachable_above = {source}
    node, step, minimum = source, 0, None
    for _, index, start, end, capacity in events:
        if start in reachable_above and capacity > amount:
            reachable_above.add(end)
        if step < len(path) and index == path[step]:
            if start != node:
                raise ModelError("route contains disconnected hops")
            node = end
            minimum = capacity if minimum is None else min(minimum, capacity)
            step += 1
    if step != len(path) or (path and (node != target or minimum != amount)):
        raise ModelError("route does not witness the claimed capacity in chronological order")
    if target in reachable_above:
        raise ModelError("a route exceeds the claimed capacity")
    return {"verified": True, "bottleneck_cents": amount, "proof_effect": "NONE"}
