"""Group nodes that link to each other a lot (Louvain with networkx, label propagation without)."""

from __future__ import annotations

import random
from collections import Counter


class CommunityDetector:
    """CommunityDetector().detect(ids, adjacency) -> {id: cluster number}; cluster 0 is the biggest."""

    def __init__(self, seed: int = 7, rounds: int = 30) -> None:
        self.seed = seed
        self.rounds = rounds

    @property
    def rounds(self) -> int:
        """Most passes label propagation makes before it stops."""
        return self._rounds

    @rounds.setter
    def rounds(self, value: int) -> None:
        if value < 1:
            raise ValueError("rounds must be at least 1")
        self._rounds = value

    def detect(self, ids: list[str], adjacency: dict[str, set[str]]) -> dict[str, int]:
        try:
            return self._louvain(ids, adjacency)
        except ImportError:
            return self._label_propagation(ids, adjacency)

    def _louvain(self, ids: list[str], adjacency: dict[str, set[str]]) -> dict[str, int]:
        import networkx as nx

        keep = set(ids)
        g = nx.Graph()
        g.add_nodes_from(ids)
        g.add_edges_from((a, b) for a in ids for b in adjacency[a] if b in keep and a < b)
        parts = sorted(nx.community.louvain_communities(g, seed=self.seed), key=lambda p: (-len(p), min(p)))
        return {node: i for i, part in enumerate(parts) for node in part}

    def _label_propagation(self, ids: list[str], adjacency: dict[str, set[str]]) -> dict[str, int]:
        keep = set(ids)
        label = {node: i for i, node in enumerate(ids)}
        order = list(ids)
        rnd = random.Random(self.seed)
        for _ in range(self.rounds):
            rnd.shuffle(order)
            changed = False
            for node in order:
                counts = Counter(label[m] for m in adjacency[node] if m in keep)
                if not counts:
                    continue
                best = max(counts.values())
                choice = min(lab for lab, c in counts.items() if c == best)
                if choice != label[node]:
                    label[node], changed = choice, True
            if not changed:
                break
        sizes = Counter(label.values())
        rank = {lab: i for i, (lab, _) in enumerate(sorted(sizes.items(), key=lambda kv: (-kv[1], kv[0])))}
        return {node: rank[lab] for node, lab in label.items()}
