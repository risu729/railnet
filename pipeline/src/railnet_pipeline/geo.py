"""Small geometry helpers on WGS 84 coordinates."""

import math
from collections.abc import Sequence
from itertools import pairwise

EARTH_RADIUS_M = 6_371_008.8


def distance_m(a: tuple[float, float], b: tuple[float, float]) -> float:
    """Great-circle distance in metres between two (lon, lat) points."""
    lon1, lat1 = map(math.radians, a)
    lon2, lat2 = map(math.radians, b)
    h = (
        math.sin((lat2 - lat1) / 2) ** 2
        + math.cos(lat1) * math.cos(lat2) * math.sin((lon2 - lon1) / 2) ** 2
    )
    return 2 * EARTH_RADIUS_M * math.asin(min(1.0, math.sqrt(h)))


def line_length_m(coords: list[tuple[float, float]]) -> float:
    return sum(distance_m(coords[i], coords[i + 1]) for i in range(len(coords) - 1))


def bearing(a: tuple[float, float], b: tuple[float, float]) -> float:
    """Initial bearing in degrees from a to b."""
    lon1, lat1 = map(math.radians, a)
    lon2, lat2 = map(math.radians, b)
    y = math.sin(lon2 - lon1) * math.cos(lat2)
    x = math.cos(lat1) * math.sin(lat2) - math.sin(lat1) * math.cos(lat2) * math.cos(
        lon2 - lon1
    )
    return math.degrees(math.atan2(y, x)) % 360


def angle_between(a: float, b: float) -> float:
    """Smallest angle in degrees between two bearings."""
    diff = abs(a - b) % 360
    return min(diff, 360 - diff)


def point_line_distance_m(
    point: tuple[float, float], coords: list[tuple[float, float]]
) -> float:
    """Approximate distance in metres from a point to a polyline (local projection)."""
    lon0, lat0 = point
    scale_x = math.cos(math.radians(lat0)) * math.pi / 180 * EARTH_RADIUS_M
    scale_y = math.pi / 180 * EARTH_RADIUS_M
    pts = [((lon - lon0) * scale_x, (lat - lat0) * scale_y) for lon, lat in coords]
    best = math.inf
    for (x1, y1), (x2, y2) in pairwise(pts):
        dx, dy = x2 - x1, y2 - y1
        length2 = dx * dx + dy * dy
        t = 0.0 if length2 == 0 else max(0.0, min(1.0, -(x1 * dx + y1 * dy) / length2))
        best = min(best, math.hypot(x1 + t * dx, y1 + t * dy))
    return best


def closest_on_segment(
    point: tuple[float, float], a: tuple[float, float], b: tuple[float, float]
) -> tuple[float, float, tuple[float, float]]:
    """Distance in metres from a point to the segment a-b (local projection), the
    position t in [0, 1] of the closest point along a-b, and that point."""
    lon0, lat0 = point
    scale_x = math.cos(math.radians(lat0)) * math.pi / 180 * EARTH_RADIUS_M
    scale_y = math.pi / 180 * EARTH_RADIUS_M
    x1, y1 = (a[0] - lon0) * scale_x, (a[1] - lat0) * scale_y
    x2, y2 = (b[0] - lon0) * scale_x, (b[1] - lat0) * scale_y
    dx, dy = x2 - x1, y2 - y1
    length2 = dx * dx + dy * dy
    t = 0.0 if length2 == 0 else max(0.0, min(1.0, -(x1 * dx + y1 * dy) / length2))
    closest = (a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t)
    return math.hypot(x1 + t * dx, y1 + t * dy), t, closest


def point_in_ring(
    point: tuple[float, float], ring: Sequence[tuple[float, float]]
) -> bool:
    """Even-odd test of a (lon, lat) point against a closed ring."""
    x, y = point
    inside = False
    for (x1, y1), (x2, y2) in pairwise(ring):
        if (y1 > y) != (y2 > y) and x < x1 + (y - y1) * (x2 - x1) / (y2 - y1):
            inside = not inside
    return inside


def polygon_centroid(
    outers: Sequence[Sequence[tuple[float, float]]],
    inners: Sequence[Sequence[tuple[float, float]]] = (),
) -> tuple[float, float] | None:
    """Area centroid (lon, lat) of closed rings, holes subtracted; the mean vertex of the
    outer rings when they enclose no area. None without vertices.

    Computed in degrees: a centroid is preserved by the affine scaling of a local
    projection, and station areas are small enough for the plane to be exact enough.
    """

    def moments(ring: Sequence[tuple[float, float]]) -> tuple[float, float, float]:
        area = cx = cy = 0.0
        lon0, lat0 = ring[0]
        for (x1, y1), (x2, y2) in pairwise(ring):
            x1, y1, x2, y2 = x1 - lon0, y1 - lat0, x2 - lon0, y2 - lat0
            cross = x1 * y2 - x2 * y1
            area += cross
            cx += (x1 + x2) * cross
            cy += (y1 + y2) * cross
        # Unsigned: the orientation of an OSM ring is arbitrary.
        sign = 1.0 if area >= 0 else -1.0
        area = abs(area) / 2
        if area == 0:
            return 0.0, 0.0, 0.0
        return area, lon0 + sign * cx / (6 * area), lat0 + sign * cy / (6 * area)

    total = sx = sy = 0.0
    for rings, weight in ((outers, 1.0), (inners, -1.0)):
        for ring in rings:
            if len(ring) < 3:
                continue
            area, x, y = moments(ring)
            total += weight * area
            sx += weight * area * x
            sy += weight * area * y
    if total > 0:
        return sx / total, sy / total
    vertices = [point for ring in outers for point in ring]
    if not vertices:
        return None
    return sum(p[0] for p in vertices) / len(vertices), sum(
        p[1] for p in vertices
    ) / len(vertices)


class UnionFind:
    def __init__(self, size: int = 0) -> None:
        self.parent = list(range(size))

    def add(self) -> int:
        self.parent.append(len(self.parent))
        return len(self.parent) - 1

    def find(self, item: int) -> int:
        parent = self.parent
        root = item
        while parent[root] != root:
            root = parent[root]
        while parent[item] != root:
            parent[item], item = root, parent[item]
        return root

    def union(self, a: int, b: int) -> None:
        ra, rb = self.find(a), self.find(b)
        if ra != rb:
            if ra < rb:
                self.parent[rb] = ra
            else:
                self.parent[ra] = rb
