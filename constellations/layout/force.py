"""Place nodes on a plane: a force layout for linked nodes, a spiral for the rest."""

from __future__ import annotations

import math
import random
from typing import NamedTuple


class Point(NamedTuple):
    x: float
    y: float


class ForceLayout:
    """Fruchterman-Reingold with gravity. Uses numpy when installed, plain Python otherwise.

    Nodes without links are not simulated: they go in a tidy spiral around the
    linked clusters, so a folder of mostly unlinked notes does not crowd them out.
    """

    def __init__(self, spacing: float = 64.0, ring_spacing: float = 26.0, seed: int = 7) -> None:
        self.spacing = spacing
        self.ring_spacing = ring_spacing
        self.seed = seed

    @property
    def spacing(self) -> float:
        """Pixels between linked nodes."""
        return self._spacing

    @spacing.setter
    def spacing(self, value: float) -> None:
        if value <= 0:
            raise ValueError("spacing must be positive")
        self._spacing = float(value)

    @property
    def ring_spacing(self) -> float:
        """Pixels between unlinked nodes in the outer spiral."""
        return self._ring_spacing

    @ring_spacing.setter
    def ring_spacing(self, value: float) -> None:
        if value <= 0:
            raise ValueError("ring_spacing must be positive")
        self._ring_spacing = float(value)

    def run(self, count: int, pairs: list[tuple[int, int]]) -> list[Point]:
        """Positions in pixels for nodes 0..count-1, with the top-left node at (0, 0)."""
        if count == 0:
            return []
        linked = sorted({a for a, _ in pairs} | {b for _, b in pairs})
        local = {node: i for i, node in enumerate(linked)}
        pos = [Point(0.0, 0.0)] * count
        cx = cy = radius = 0.0
        if linked:
            unit, k = self._simulate(len(linked), [(local[a], local[b]) for a, b in pairs])
            scale = self.spacing / k
            for node, p in zip(linked, unit, strict=True):
                pos[node] = Point(p.x * scale, p.y * scale)
            cx = sum(pos[n].x for n in linked) / len(linked)
            cy = sum(pos[n].y for n in linked) / len(linked)
            radius = max(math.hypot(pos[n].x - cx, pos[n].y - cy) for n in linked) + self.spacing

        area = self.ring_spacing**2 / math.pi  # Fermat spiral: equal area per point
        golden = math.pi * (3 - math.sqrt(5))
        for j, node in enumerate(i for i in range(count) if i not in local):
            r = math.sqrt(radius**2 + j * area) if radius else math.sqrt((j + 0.5) * area)
            pos[node] = Point(cx + r * math.cos(j * golden), cy + r * math.sin(j * golden))

        minx, miny = min(p.x for p in pos), min(p.y for p in pos)
        return [Point(p.x - minx, p.y - miny) for p in pos]

    def extend(self, previous: dict[int, Point], count: int, pairs: list[tuple[int, int]]) -> list[Point]:
        """Keep the nodes that were already placed where they were and add the new ones.

        A new node goes next to the nodes it links to; one with no placed neighbour goes on
        the outer ring. Used by `watch`, so a rebuild never makes the picture jump.
        """
        if not previous:
            return self.run(count, pairs)
        neighbours: dict[int, list[int]] = {i: [] for i in range(count)}
        for a, b in pairs:
            neighbours[a].append(b)
            neighbours[b].append(a)
        placed = dict(previous)
        cx = sum(p.x for p in placed.values()) / len(placed)
        cy = sum(p.y for p in placed.values()) / len(placed)
        radius = max(math.hypot(p.x - cx, p.y - cy) for p in placed.values()) + self.ring_spacing
        golden = math.pi * (3 - math.sqrt(5))
        rnd = random.Random(self.seed + count)
        ring = 0
        for _ in range(2):  # a second pass places new nodes whose only neighbours were new themselves
            for node in range(count):
                if node in placed:
                    continue
                near = [placed[n] for n in neighbours[node] if n in placed]
                if near:
                    angle = rnd.random() * 2 * math.pi
                    placed[node] = Point(
                        sum(p.x for p in near) / len(near) + math.cos(angle) * self.spacing,
                        sum(p.y for p in near) / len(near) + math.sin(angle) * self.spacing,
                    )
        for node in range(count):
            if node not in placed:
                placed[node] = Point(cx + radius * math.cos(ring * golden), cy + radius * math.sin(ring * golden))
                ring += 1
        return [placed[i] for i in range(count)]

    # ---------------------------------------------------------------- simulation

    def _simulate(self, n: int, pairs: list[tuple[int, int]]) -> tuple[list[Point], float]:
        """Positions in a unit square and the ideal edge length k."""
        k = 1.0 / math.sqrt(n)
        if n == 1:
            return [Point(0.0, 0.0)], k
        rnd = random.Random(self.seed)
        start = [Point(rnd.random() - 0.5, rnd.random() - 0.5) for _ in range(n)]
        iterations = 400 if n < 200 else 250 if n < 800 else 160
        try:
            import numpy  # noqa: F401
        except ImportError:
            return self._simulate_python(start, pairs, k, iterations), k
        return self._simulate_numpy(start, pairs, k, iterations), k

    @staticmethod
    def _temperature(it: int, iterations: int) -> float:
        return 0.08 * (1 - (it + 1) / iterations) + 0.002

    def _simulate_numpy(
        self, start: list[Point], pairs: list[tuple[int, int]], k: float, iterations: int, gravity: float = 1.2
    ) -> list[Point]:
        import numpy as np

        n = len(start)
        x = np.array([p.x for p in start])
        y = np.array([p.y for p in start])
        s = np.array([a for a, _ in pairs], dtype=np.int64)
        t = np.array([b for _, b in pairs], dtype=np.int64)
        temp = 0.08
        for it in range(iterations):
            dx = x[:, None] - x[None, :]
            dy = y[:, None] - y[None, :]
            f = dx * dx + dy * dy
            np.maximum(f, 1e-6, out=f)
            np.fill_diagonal(f, np.inf)
            np.divide(k * k, f, out=f)  # repulsion k²/d, applied along (dx, dy)/d
            px, py = (dx * f).sum(1), (dy * f).sum(1)
            if len(pairs):
                ex, ey = x[s] - x[t], y[s] - y[t]
                pull = np.sqrt(ex * ex + ey * ey) / k  # attraction d²/k
                px += np.bincount(t, ex * pull, n) - np.bincount(s, ex * pull, n)
                py += np.bincount(t, ey * pull, n) - np.bincount(s, ey * pull, n)
            px -= (x - x.mean()) * gravity
            py -= (y - y.mean()) * gravity
            length = np.sqrt(np.maximum(px * px + py * py, 1e-12))
            step = np.minimum(length, temp) / length
            x += px * step
            y += py * step
            temp = self._temperature(it, iterations)
        return [Point(a, b) for a, b in zip(x.tolist(), y.tolist(), strict=True)]

    def _simulate_python(
        self, start: list[Point], pairs: list[tuple[int, int]], k: float, iterations: int, gravity: float = 1.2
    ) -> list[Point]:
        n = len(start)
        pos = [list(p) for p in start]
        temp = 0.08
        for it in range(iterations):
            disp = [[0.0, 0.0] for _ in range(n)]
            for i in range(n):
                xi, yi = pos[i]
                for j in range(i + 1, n):
                    dx, dy = xi - pos[j][0], yi - pos[j][1]
                    f = k * k / max(dx * dx + dy * dy, 1e-6)
                    disp[i][0] += dx * f
                    disp[i][1] += dy * f
                    disp[j][0] -= dx * f
                    disp[j][1] -= dy * f
            for a, b in pairs:
                dx, dy = pos[a][0] - pos[b][0], pos[a][1] - pos[b][1]
                f = math.hypot(dx, dy) / k
                disp[a][0] -= dx * f
                disp[a][1] -= dy * f
                disp[b][0] += dx * f
                disp[b][1] += dy * f
            cx = sum(p[0] for p in pos) / n
            cy = sum(p[1] for p in pos) / n
            for i in range(n):
                disp[i][0] -= (pos[i][0] - cx) * gravity
                disp[i][1] -= (pos[i][1] - cy) * gravity
                length = math.hypot(*disp[i]) or 1e-9
                step = min(length, temp) / length
                pos[i][0] += disp[i][0] * step
                pos[i][1] += disp[i][1] * step
            temp = self._temperature(it, iterations)
        return [Point(x, y) for x, y in pos]
