"""Maximum combined flow on dated transfers, with primal and cut certificates."""
from collections import defaultdict, deque

from .model import ModelError
from .widest_route import _events


class _Network:
    def __init__(self):
        self.out = [[], []]  # 0 supplies units, 1 receives them.
        self.to = []
        self.remaining = []

    def node(self):
        self.out.append([])
        return len(self.out) - 1

    def arc(self, start, end, capacity):
        index = len(self.to)
        self.out[start].append(index)
        self.out[end].append(index + 1)
        self.to.extend((end, start))
        self.remaining.extend((capacity, 0))
        return index

    def solve(self):
        """Dinic blocking flows with iterative path traversal for long chains."""
        total = 0
        while True:
            level = [-1] * len(self.out)
            level[0] = 0
            queue = deque([0])
            while queue:
                node = queue.popleft()
                for arc in self.out[node]:
                    end = self.to[arc]
                    if self.remaining[arc] and level[end] < 0:
                        level[end] = level[node] + 1
                        queue.append(end)
            if level[1] < 0:
                return total, level
            cursor = [0] * len(self.out)
            path = []
            node = 0
            while True:
                if node == 1:
                    delta = min(self.remaining[arc] for arc in path)
                    for arc in path:
                        self.remaining[arc] -= delta
                        self.remaining[arc ^ 1] += delta
                    total += delta
                    path.clear()
                    node = 0
                    continue
                while cursor[node] < len(self.out[node]):
                    arc = self.out[node][cursor[node]]
                    if self.remaining[arc] and level[self.to[arc]] == level[node] + 1:
                        path.append(arc)
                        node = self.to[arc]
                        break
                    cursor[node] += 1
                else:
                    if not path:
                        break
                    node = self.to[path.pop() ^ 1]
                    cursor[node] += 1


def temporal_flow(edges, source, target, as_of=None):
    events = _events(edges, source, target, as_of)
    graph = _Network()
    latest = {source: 0, target: 1}
    # No minimum cut needs to cross storage: cutting every transfer costs less.
    storage = 1 + sum(cap for _, _, _, _, cap in events)
    transfers = {}
    for _, index, start, end, cap in events:
        if not cap or start == end or start == target or end == source or start not in latest:
            continue
        sender = latest[start]
        if end != target:
            receiver = graph.node()
            if end in latest:
                graph.arc(latest[end], receiver, storage)
            latest[end] = receiver
        transfers[index] = graph.arc(sender, latest[end], cap)
    total, level = graph.solve()
    usage = [0] * len(edges)
    cut = []
    for index, arc in transfers.items():
        usage[index] = graph.remaining[arc ^ 1]
        if level[graph.to[arc ^ 1]] >= 0 and level[graph.to[arc]] < 0:
            cut.append(index)
    return {"source": source, "target": target, "as_of": as_of,
            "total_cents": total, "edge_flow_cents": usage, "cut_edge_indices": sorted(cut),
            "proof_effect": "NONE"}


def verify_temporal_flow(edges, source, target, result, as_of=None):
    """Replay integer balances and remove the proposed cut, without solving a flow."""
    events = _events(edges, source, target, as_of)
    if not isinstance(result, dict) or any(key not in result or result[key] != value
            for key, value in (("source", source), ("target", target), ("as_of", as_of), ("proof_effect", "NONE"))):
        raise ModelError("flow certificate does not match this query")
    total = result.get("total_cents")
    usage = result.get("edge_flow_cents")
    indices = result.get("cut_edge_indices")
    if type(total) is not int or total < 0 or not isinstance(usage, list) or len(usage) != len(edges):
        raise ModelError("invalid total or edge-flow vector")
    if any(type(x) is not int or x < 0 for x in usage):
        raise ModelError("edge flows must be nonnegative integer cents")
    if not isinstance(indices, list) or any(type(i) is not int or not 0 <= i < len(edges) for i in indices):
        raise ModelError("invalid cut index")
    cut = set(indices)
    if len(cut) != len(indices):
        raise ModelError("duplicate cut index")
    balances = defaultdict(int, {source: total})
    reachable = {source}
    cut_cost = 0
    eligible = set()
    for _, i, start, end, capacity in events:
        eligible.add(i)
        amount = usage[i]
        if amount > capacity or amount > balances[start]:
            raise ModelError("flow exceeds capacity or spends unavailable units")
        balances[start] -= amount
        balances[end] += amount
        if i in cut:
            cut_cost += capacity
        elif capacity and start in reachable:
            reachable.add(end)
    if not cut <= eligible or any(amount and i not in eligible for i, amount in enumerate(usage)):
        raise ModelError("certificate uses an edge outside the cutoff")
    if balances[target] != total or any(v for k, v in balances.items() if k != target):
        raise ModelError("flow does not deliver the claimed total")
    if target in reachable or cut_cost != total:
        raise ModelError("cut does not establish the claimed upper bound")
    return {"verified": True, "total_cents": total, "proof_effect": "NONE"}
