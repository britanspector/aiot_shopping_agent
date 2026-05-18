from __future__ import annotations

from collections import deque
from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple

from database import PRODUCTS


@dataclass(frozen=True)
class ZoneNode:
    zone: str
    x: int
    y: int


# Simple 2D grid-like layout (A–E). Keep it tiny and explainable for demo.
#
#   y=1:   D -- E
#          |
#   y=0: A -- B -- C
#
ZONES: Dict[str, ZoneNode] = {
    "A": ZoneNode(zone="A", x=0, y=0),
    "B": ZoneNode(zone="B", x=1, y=0),
    "C": ZoneNode(zone="C", x=2, y=0),
    "D": ZoneNode(zone="D", x=1, y=1),
    "E": ZoneNode(zone="E", x=2, y=1),
}


ADJ: Dict[str, List[str]] = {
    "A": ["B"],
    "B": ["A", "C", "D"],
    "C": ["B", "E"],
    "D": ["B", "E"],
    "E": ["C", "D"],
}


def item_to_zone(item_name: str) -> Optional[str]:
    key = (item_name or "").strip().lower()
    prod = PRODUCTS.get(key)
    if not prod:
        return None
    return prod.zone


def shortest_path(from_zone: str, to_zone: str) -> dict:
    f = (from_zone or "").strip().upper()
    t = (to_zone or "").strip().upper()
    if f not in ZONES:
        return {"error": f"Unknown from_zone '{from_zone}'. Use A-E."}
    if t not in ZONES:
        return {"error": f"Unknown to_zone '{to_zone}'. Use A-E."}
    if f == t:
        return {"from_zone": f, "to_zone": t, "path": [f], "distance": 0}

    q = deque([f])
    prev: Dict[str, Optional[str]] = {f: None}

    while q:
        cur = q.popleft()
        for nxt in ADJ.get(cur, []):
            if nxt in prev:
                continue
            prev[nxt] = cur
            if nxt == t:
                q.clear()
                break
            q.append(nxt)

    if t not in prev:
        return {"error": f"No route found from {f} to {t}."}

    # reconstruct
    path: List[str] = []
    node: Optional[str] = t
    while node is not None:
        path.append(node)
        node = prev.get(node)
    path.reverse()
    return {"from_zone": f, "to_zone": t, "path": path, "distance": len(path) - 1}


def store_map() -> dict:
    return {
        "zones": {z: {"x": n.x, "y": n.y} for z, n in ZONES.items()},
        "adjacency": ADJ,
    }

