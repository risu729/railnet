"""Check expected connectivity (data/expected/*.yaml) against a build (docs/data.md#検証).

A file has an optional default `bbox` ([min lon, min lat, max lon, max lat]) and
`station_radius_m`, and a list of `checks`. Each check has a `name`, exactly one of
`same`, `different` or `absent` (a list of references), and optionally `rules` (the
viewer rules, default rules otherwise), `unverified: true` (reported, never fails),
`allow_missing: true` (an `absent` check only: references that are not found pass),
`note` and `source`.

A file can also list, under `gauge_breaks`, the joins between tracks with no common
gauge that were checked against an outside source and found to be real
(docs/data.md#軌間の切れ目): each has a `node` (an OSM node ID, or a list of them), a
`name`, a `source` URL and optionally `unverified: true` (no source settles it) and a
`note`. A file needs `checks`, `gauge_breaks` or both.

A reference is a line name (a string, or `{line: ...}` with a name or a list of
alternative names) or a station (`{station: ...}`, optionally restricted to tracks of
`line`). Either may carry `gauge` (only that gauge's network in `per` mode) and `bbox`.

A station is located by name: at its OSM station nodes and the centroids of its station
areas (closed ways and multipolygons tagged `railway=station|halt` or
`public_transport=station`), or, when the bbox holds none of these, at the centroids of
named `landuse=railway` areas. A station that OSM does not name at all gives its point
instead: `at: [lon, lat]` with a `source:` URL for the coordinates; the name is then
only a label. Either way, the station's tracks are the tracks within
`station_radius_m` of its points.

- `same`: one network contains every reference (a single line reference is allowed:
  the line must lie in one network). A line reference must also lie in it
  with at least 95% of its enabled length; pieces of the line in another network that
  are shorter than 1 km in total per network are ignored, and the others are reported.
  A station reference needs only one of its tracks in the network.
- `different`: no two references share a network.
- `absent`: no reference reaches an enabled block. A reference that is not found at
  all (no such line, or no such station or its line) fails unless `allow_missing`.
"""

import math
import re
import unicodedata
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

from .geo import point_line_distance_m
from .graph import BuildResult
from .model import NO_NAME
from .rules import Result, Rules, compute_networks

KINDS_OF_CHECK = ("same", "different", "absent")
SAME_MIN_SHARE = 0.95
FRAGMENT_KM = 1.0
_STATION_CELL_DEG = 0.01
_OPERATOR_PREFIX = re.compile(r"^JR(北海道|東日本|東海|西日本|四国|九州|貨物)?")
_SUFFIX = re.compile(r"\([^)]*\)$")
_REF_KEYS = {"line", "station", "gauge", "bbox", "at", "source"}
DEFAULT_RADIUS_M = 300.0


class ExpectedError(ValueError):
    pass


def normalize_line(name: str) -> str:
    text = unicodedata.normalize("NFKC", name).replace(" ", "")
    text = _SUFFIX.sub("", text)
    return _OPERATOR_PREFIX.sub("", text)


def normalize_station(name: str) -> str:
    text = unicodedata.normalize("NFKC", name).replace(" ", "")
    return text.removesuffix("駅")


@dataclass(frozen=True)
class Ref:
    line: tuple[str, ...] = ()
    station: str | None = None
    gauge: str | None = None
    bbox: tuple[float, float, float, float] | None = None
    # A given (lon, lat) for a station that OSM does not name, and the evidence for it.
    at: tuple[float, float] | None = None
    source: str | None = None

    def label(self) -> str:
        parts = []
        if self.station:
            parts.append(f"station {self.station}")
        if self.at:
            parts.append(f"at {self.at[0]:g}, {self.at[1]:g}")
        if self.line:
            parts.append("line " + "/".join(self.line))
        if self.gauge:
            parts.append(f"gauge {self.gauge}")
        return ", ".join(parts)


@dataclass
class Check:
    name: str
    kind: str
    refs: list[Ref]
    rules: Rules
    unverified: bool = False
    allow_missing: bool = False
    note: str | None = None
    source: Any = None


@dataclass
class CheckResult:
    check: Check
    passed: bool
    detail: str

    @property
    def status(self) -> str:
        if self.passed:
            return "pass"
        return "unverified-fail" if self.check.unverified else "fail"


@dataclass(frozen=True)
class KnownBreak:
    """A join between tracks with no common gauge that an outside source confirms."""

    nodes: tuple[int, ...]
    name: str
    source: str
    unverified: bool = False
    note: str | None = None


@dataclass
class ExpectedFile:
    path: str
    checks: list[Check] = field(default_factory=list)
    radius_m: float = DEFAULT_RADIUS_M
    gauge_breaks: list[KnownBreak] = field(default_factory=list)


def _bbox(value: Any, where: str) -> tuple[float, float, float, float] | None:
    if value is None:
        return None
    if not (
        isinstance(value, list)
        and len(value) == 4
        and all(isinstance(v, int | float) for v in value)
    ):
        raise ExpectedError(f"{where}: bbox is [min lon, min lat, max lon, max lat]")
    return (float(value[0]), float(value[1]), float(value[2]), float(value[3]))


def _ref(value: Any, default_bbox: tuple | None, where: str) -> Ref:
    if isinstance(value, str):
        value = {"line": value}
    if not isinstance(value, dict) or not ({"line", "station"} & set(value)):
        raise ExpectedError(
            f"{where}: a reference is a line name or a mapping with line or station"
        )
    unknown = set(value) - _REF_KEYS
    if unknown:
        raise ExpectedError(f"{where}: unknown keys {sorted(unknown)}")
    line = value.get("line", ())
    line = (line,) if isinstance(line, str) else tuple(line)
    gauge = value.get("gauge")
    bbox = _bbox(value.get("bbox"), where) or default_bbox
    at = _at(value, bbox, where)
    return Ref(
        line=line,
        station=value.get("station"),
        gauge=None if gauge is None else str(gauge),
        bbox=bbox,
        at=at,
        source=value.get("source"),
    )


def _at(value: dict, bbox: tuple | None, where: str) -> tuple[float, float] | None:
    """The `at` point of a station reference, which needs a `source` URL and must lie in
    the reference's bbox (a swapped lon and lat would not)."""
    if "at" not in value:
        if "source" in value:
            raise ExpectedError(
                f"{where}: source documents an `at` point and needs one"
            )
        return None
    at = value["at"]
    if "station" not in value:
        raise ExpectedError(f"{where}: at locates a station and needs station")
    if not (
        isinstance(at, list)
        and len(at) == 2
        and all(isinstance(v, int | float) for v in at)
    ):
        raise ExpectedError(f"{where}: at is [lon, lat]")
    source = value.get("source")
    if not (isinstance(source, str) and source.startswith(("http://", "https://"))):
        raise ExpectedError(
            f"{where}: at needs a source: an http or https URL for the coordinates"
        )
    point = (float(at[0]), float(at[1]))
    if not _inside([point], bbox):
        raise ExpectedError(f"{where}: at {list(point)} lies outside the bbox")
    return point


def _known_breaks(data: Any, origin: str) -> list[KnownBreak]:
    if not isinstance(data, list):
        raise ExpectedError(f"{origin}: gauge_breaks is a list")
    result = []
    for index, entry in enumerate(data):
        where = f"{origin} gauge_breaks[{index}]"
        if not isinstance(entry, dict):
            raise ExpectedError(f"{where}: each entry is a mapping")
        unknown = set(entry) - {"node", "name", "source", "unverified", "note"}
        if unknown:
            raise ExpectedError(f"{where}: unknown keys {sorted(unknown)}")
        nodes = entry.get("node")
        nodes = nodes if isinstance(nodes, list) else [nodes]
        if not nodes or any(
            not isinstance(n, int) or isinstance(n, bool) or n <= 0 for n in nodes
        ):
            raise ExpectedError(f"{where}: node is an OSM node ID or a list of them")
        unverified = entry.get("unverified", False)
        if not isinstance(unverified, bool):
            raise ExpectedError(f"{where}: unverified is true or false")
        if not isinstance(entry.get("name"), str):
            raise ExpectedError(f"{where}: each entry needs a name")
        source = entry.get("source")
        if not (isinstance(source, str) and source.startswith(("http://", "https://"))):
            raise ExpectedError(f"{where}: source is an http or https URL")
        note = entry.get("note")
        if note is not None and not isinstance(note, str):
            raise ExpectedError(f"{where}: note is text")
        result.append(KnownBreak(tuple(nodes), entry["name"], source, unverified, note))
    return result


def parse_expected(data: Any, origin: str) -> ExpectedFile:
    if not isinstance(data, dict) or not ("checks" in data or "gauge_breaks" in data):
        raise ExpectedError(
            f"{origin}: expected a mapping with a `checks` or `gauge_breaks` list"
        )
    if not isinstance(data.get("checks", []), list):
        raise ExpectedError(f"{origin}: checks is a list")
    unknown = set(data) - {"bbox", "station_radius_m", "checks", "gauge_breaks"}
    if unknown:
        raise ExpectedError(f"{origin}: unknown keys {sorted(unknown)}")
    default_bbox = _bbox(data.get("bbox"), origin)
    result = ExpectedFile(
        origin, radius_m=float(data.get("station_radius_m", DEFAULT_RADIUS_M))
    )
    if "gauge_breaks" in data:
        result.gauge_breaks = _known_breaks(data["gauge_breaks"], origin)
    for index, entry in enumerate(data.get("checks", [])):
        where = f"{origin} checks[{index}]"
        if not isinstance(entry, dict) or not isinstance(entry.get("name"), str):
            raise ExpectedError(f"{where}: each check needs a name")
        unknown = set(entry) - {
            "name",
            "rules",
            "unverified",
            "allow_missing",
            "note",
            "source",
            *KINDS_OF_CHECK,
        }
        if unknown:
            raise ExpectedError(f"{where}: unknown keys {sorted(unknown)}")
        kinds = [k for k in KINDS_OF_CHECK if k in entry]
        if (
            len(kinds) != 1
            or not isinstance(entry[kinds[0]], list)
            or not entry[kinds[0]]
        ):
            raise ExpectedError(
                f"{where}: needs one non-empty list of same, different or absent"
            )
        refs = [
            _ref(r, default_bbox, f"{where} {kinds[0]}[{i}]")
            for i, r in enumerate(entry[kinds[0]])
        ]
        # One line reference is enough for `same`: the line must lie in one network.
        single_line = kinds[0] == "same" and len(refs) == 1 and refs[0].station is None
        if kinds[0] != "absent" and len(refs) < 2 and not single_line:
            raise ExpectedError(
                f"{where}: {kinds[0]} needs at least two references, or `same` one line"
            )
        try:
            rules = Rules.from_mapping(entry.get("rules"))
        except (TypeError, ValueError) as error:
            raise ExpectedError(f"{where}: {error}") from error
        for key in ("unverified", "allow_missing"):
            if not isinstance(entry.get(key, False), bool):
                raise ExpectedError(f"{where}: {key} must be true or false")
        if "allow_missing" in entry and kinds[0] != "absent":
            raise ExpectedError(f"{where}: allow_missing applies to absent checks only")
        result.checks.append(
            Check(
                name=entry["name"],
                kind=kinds[0],
                refs=refs,
                rules=rules,
                unverified=entry.get("unverified", False),
                allow_missing=entry.get("allow_missing", False),
                note=entry.get("note"),
                source=entry.get("source"),
            )
        )
    return result


def load_expected(path: Path) -> ExpectedFile:
    with path.open(encoding="utf-8") as stream:
        return parse_expected(yaml.safe_load(stream), str(path))


def _inside(coords: list[tuple[float, float]], bbox: tuple | None) -> bool:
    if bbox is None:
        return True
    return any(
        bbox[0] <= lon <= bbox[2] and bbox[1] <= lat <= bbox[3] for lon, lat in coords
    )


def _cells(box: tuple[float, float, float, float]) -> list[tuple[int, int]]:
    x0, y0 = (
        math.floor(box[0] / _STATION_CELL_DEG),
        math.floor(box[1] / _STATION_CELL_DEG),
    )
    x1, y1 = (
        math.floor(box[2] / _STATION_CELL_DEG),
        math.floor(box[3] / _STATION_CELL_DEG),
    )
    return [(x, y) for x in range(x0, x1 + 1) for y in range(y0, y1 + 1)]


class Resolver:
    """Find the blocks a reference points at in a build."""

    def __init__(self, build: BuildResult, radius_m: float) -> None:
        self.build = build
        self.radius_m = radius_m
        self.by_line: dict[str, list[int]] = defaultdict(list)
        for index, segment in enumerate(build.segments):
            for name in {normalize_line(n) for n in segment.names}:
                self.by_line[name].append(index)
        # Station nodes first; station areas only where no node of that name is in the
        # bbox, and landuse=railway areas only where neither is. An area's centroid can
        # sit near other lines than its node, so it never widens a node's reference.
        self.stations: dict[str, list[tuple[float, float]]] = defaultdict(list)
        self.areas: dict[str, list[tuple[float, float]]] = defaultdict(list)
        self.landuse: dict[str, list[tuple[float, float]]] = defaultdict(list)
        for station in build.stations:
            if station.landuse:
                table = self.landuse
            elif station.osm_type == "node":
                table = self.stations
            else:
                table = self.areas
            table[normalize_station(station.name)].append((station.lon, station.lat))
        self._grid: dict[tuple[int, int], list[int]] | None = None

    @property
    def grid(self) -> dict[tuple[int, int], list[int]]:
        """Segments by the grid cells their bounding boxes cover, built on first use."""
        if self._grid is None:
            self._grid = defaultdict(list)
            for index, segment in enumerate(self.build.segments):
                lons = [lon for lon, _ in segment.coords]
                lats = [lat for _, lat in segment.coords]
                for cell in _cells((min(lons), min(lats), max(lons), max(lats))):
                    self._grid[cell].append(index)
        return self._grid

    def _line_segments(self, names: tuple[str, ...]) -> set[int]:
        return {s for name in names for s in self.by_line.get(normalize_line(name), ())}

    def _station_points(self, ref: Ref) -> list[tuple[float, float]]:
        if ref.at is not None:
            return [ref.at]
        name = normalize_station(ref.station or "")
        for table in (self.stations, self.areas, self.landuse):
            points = [p for p in table.get(name, ()) if _inside([p], ref.bbox)]
            if points:
                return points
        return []

    def resolve(self, ref: Ref) -> tuple[set[int], bool]:
        """The segments of a reference, and whether its line or station exists at all."""
        segments = self.build.segments
        if ref.station is None:
            found = {
                s
                for s in self._line_segments(ref.line)
                if _inside(segments[s].coords, ref.bbox)
            }
            return found, bool(found)
        allowed = self._line_segments(ref.line) if ref.line else None
        points = self._station_points(ref)
        exists = bool(points) and allowed != set()
        margin_lat = self.radius_m / 111_000
        margin_lon = margin_lat * 2  # generous at Japan's latitudes
        found: set[int] = set()
        for point in points:
            box = (
                point[0] - margin_lon,
                point[1] - margin_lat,
                point[0] + margin_lon,
                point[1] + margin_lat,
            )
            candidates = {s for cell in _cells(box) for s in self.grid.get(cell, ())}
            for index in candidates:
                if allowed is not None and index not in allowed:
                    continue
                if (
                    point_line_distance_m(point, segments[index].coords)
                    <= self.radius_m
                ):
                    found.add(index)
        return found, exists


def _gauge_bits(build: BuildResult, ref: Ref) -> int | None:
    if ref.gauge is None:
        return None
    gauges = build.graph.gauges
    return 1 << gauges.index(ref.gauge) if ref.gauge in gauges else 0


def _network_name(build: BuildResult, networks: Result, net: int) -> str:
    name = networks.networks[net].name
    return f"#{net}" if name == NO_NAME else f"#{net} {build.graph.names[name]}"


def _line_lengths(
    build: BuildResult,
    networks: Result,
    segments: set[int],
    bits: int | None,
    common: int,
) -> tuple[float, dict[int, float]]:
    """Enabled length in km of a line reference inside network `common`, and outside it
    by network. A block in several networks counts as inside when one of them is
    `common`, else towards its lowest network."""
    inside = 0.0
    outside: dict[int, float] = defaultdict(float)
    for s in segments:
        segment = build.segments[s]
        nets = networks.networks_of(segment.block, bits)
        if not nets:
            continue
        if common in nets:
            inside += segment.length / 1000
        else:
            outside[min(nets)] += segment.length / 1000
    return inside, outside


def _check_same(
    build: BuildResult,
    networks: Result,
    check: Check,
    found: list[set[int]],
    reached: list[set[int]],
) -> CheckResult:
    candidates = set.intersection(*reached)
    if not candidates:
        detail = "split across networks: " + "; ".join(
            f"{ref.label()} -> {sorted(nets)}"
            for ref, nets in zip(check.refs, reached, strict=True)
        )
        return CheckResult(check, False, detail)
    lines = [
        (ref, segments, _gauge_bits(build, ref))
        for ref, segments in zip(check.refs, found, strict=True)
        if ref.station is None
    ]

    def covered(net: int) -> float:
        return sum(
            _line_lengths(build, networks, segs, bits, net)[0]
            for _, segs, bits in lines
        )

    common = min(candidates, key=lambda net: (-covered(net), net))
    problems: list[str] = []
    ignored = 0.0
    for ref, segments, bits in lines:
        inside, outside = _line_lengths(build, networks, segments, bits, common)
        strays = {net: km for net, km in outside.items() if km >= FRAGMENT_KM}
        ignored += sum(km for km in outside.values() if km < FRAGMENT_KM)
        total = inside + sum(strays.values())
        if total and inside / total < SAME_MIN_SHARE:
            pieces = ", ".join(
                f"{km:.1f} km in {_network_name(build, networks, net)}"
                for net, km in sorted(strays.items())
            )
            problems.append(
                f"{ref.label()}: {inside / total:.0%} of {total:.1f} km in the common network; {pieces}"
            )
    if problems:
        common_name = _network_name(build, networks, common)
        return CheckResult(
            check, False, f"lines broken outside {common_name}: " + "; ".join(problems)
        )
    detail = "one network"
    if ignored:
        detail += f" (ignored {ignored:.2f} km of fragments under {FRAGMENT_KM:g} km elsewhere)"
    return CheckResult(check, True, detail)


def evaluate(build: BuildResult, expected: ExpectedFile) -> list[CheckResult]:
    resolver = Resolver(build, expected.radius_m)
    cache: dict[Rules, Result] = {}
    results: list[CheckResult] = []
    for check in expected.checks:
        if check.rules not in cache:
            cache[check.rules] = compute_networks(build.graph, check.rules)
        networks = cache[check.rules]
        found: list[set[int]] = []
        exists: list[bool] = []
        reached: list[set[int]] = []
        for ref in check.refs:
            segments, present = resolver.resolve(ref)
            bits = _gauge_bits(build, ref)
            found.append(segments)
            exists.append(present)
            blocks = {build.segments[s].block for s in segments}
            reached.append(
                {net for b in blocks for net in networks.networks_of(b, bits)}
            )
        missing = [
            ref.label()
            for ref, present in zip(check.refs, exists, strict=True)
            if not present
        ]
        if check.kind == "absent":
            present = [
                ref.label()
                for ref, nets in zip(check.refs, reached, strict=True)
                if nets
            ]
            if present:
                results.append(CheckResult(check, False, f"present: {present}"))
            elif missing and not check.allow_missing:
                results.append(
                    CheckResult(check, False, f"not found in the build: {missing}")
                )
            else:
                detail = f"absent (not found: {missing})" if missing else "absent"
                results.append(CheckResult(check, True, detail))
            continue
        if any(not segments for segments in found):
            unresolved = [
                ref.label()
                for ref, segments in zip(check.refs, found, strict=True)
                if not segments
            ]
            results.append(
                CheckResult(check, False, f"not found in the build: {unresolved}")
            )
            continue
        disabled = [
            ref.label()
            for ref, nets in zip(check.refs, reached, strict=True)
            if not nets
        ]
        if disabled:
            results.append(
                CheckResult(
                    check, False, f"no enabled track under these rules: {disabled}"
                )
            )
            continue
        if check.kind == "same":
            results.append(_check_same(build, networks, check, found, reached))
        else:
            shared = [
                (check.refs[i].label(), check.refs[j].label())
                for i in range(len(reached))
                for j in range(i + 1, len(reached))
                if reached[i] & reached[j]
            ]
            results.append(
                CheckResult(
                    check, not shared, f"connected: {shared}" if shared else "separate"
                )
            )
    return results
