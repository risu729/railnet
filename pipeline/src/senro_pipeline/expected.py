"""Check expected connectivity (data/expected/*.yaml) against a build (docs/data.md#validation).

A file has an optional default `bbox` ([min lon, min lat, max lon, max lat]) and
`station_radius_m`, and a list of `checks`. Each check has a `name`, exactly one of
`same`, `different` or `absent` (a list of references), and optionally `rules` (the
viewer rules, default rules otherwise), `unverified: true` (reported, never fails),
`note` and `source`.

A reference is a line name (a string, or `{line: ...}` with a name or a list of
alternative names) or a station (`{station: ...}`, optionally restricted to tracks of
`line`). Either may carry `gauge` (only that gauge's network in `per` mode) and `bbox`.

- `same`: one network contains every reference.
- `different`: no two references share a network.
- `absent`: no reference reaches an enabled block.
"""

import re
import unicodedata
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

from .geo import point_line_distance_m
from .graph import BuildResult
from .rules import Result, Rules, compute_networks

KINDS_OF_CHECK = ("same", "different", "absent")
_OPERATOR_PREFIX = re.compile(r"^JR(北海道|東日本|東海|西日本|四国|九州|貨物)?")
_SUFFIX = re.compile(r"\([^)]*\)$")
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

    def label(self) -> str:
        parts = []
        if self.station:
            parts.append(f"station {self.station}")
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


@dataclass
class ExpectedFile:
    path: str
    checks: list[Check] = field(default_factory=list)
    radius_m: float = DEFAULT_RADIUS_M


def _bbox(value: Any, where: str) -> tuple[float, float, float, float] | None:
    if value is None:
        return None
    if not (isinstance(value, list) and len(value) == 4 and all(isinstance(v, int | float) for v in value)):
        raise ExpectedError(f"{where}: bbox is [min lon, min lat, max lon, max lat]")
    return (float(value[0]), float(value[1]), float(value[2]), float(value[3]))


def _ref(value: Any, default_bbox: tuple | None, where: str) -> Ref:
    if isinstance(value, str):
        value = {"line": value}
    if not isinstance(value, dict) or not ({"line", "station"} & set(value)):
        raise ExpectedError(f"{where}: a reference is a line name or a mapping with line or station")
    unknown = set(value) - {"line", "station", "gauge", "bbox"}
    if unknown:
        raise ExpectedError(f"{where}: unknown keys {sorted(unknown)}")
    line = value.get("line", ())
    line = (line,) if isinstance(line, str) else tuple(line)
    gauge = value.get("gauge")
    return Ref(
        line=line,
        station=value.get("station"),
        gauge=None if gauge is None else str(gauge),
        bbox=_bbox(value.get("bbox"), where) or default_bbox,
    )


def parse_expected(data: Any, origin: str) -> ExpectedFile:
    if not isinstance(data, dict) or not isinstance(data.get("checks"), list):
        raise ExpectedError(f"{origin}: expected a mapping with a `checks` list")
    unknown = set(data) - {"bbox", "station_radius_m", "checks"}
    if unknown:
        raise ExpectedError(f"{origin}: unknown keys {sorted(unknown)}")
    default_bbox = _bbox(data.get("bbox"), origin)
    result = ExpectedFile(origin, radius_m=float(data.get("station_radius_m", DEFAULT_RADIUS_M)))
    for index, entry in enumerate(data["checks"]):
        where = f"{origin} checks[{index}]"
        if not isinstance(entry, dict) or not isinstance(entry.get("name"), str):
            raise ExpectedError(f"{where}: each check needs a name")
        unknown = set(entry) - {"name", "rules", "unverified", "note", "source", *KINDS_OF_CHECK}
        if unknown:
            raise ExpectedError(f"{where}: unknown keys {sorted(unknown)}")
        kinds = [k for k in KINDS_OF_CHECK if k in entry]
        if len(kinds) != 1 or not isinstance(entry[kinds[0]], list) or not entry[kinds[0]]:
            raise ExpectedError(f"{where}: needs one non-empty list of same, different or absent")
        refs = [_ref(r, default_bbox, f"{where} {kinds[0]}[{i}]") for i, r in enumerate(entry[kinds[0]])]
        if kinds[0] != "absent" and len(refs) < 2:
            raise ExpectedError(f"{where}: {kinds[0]} needs at least two references")
        try:
            rules = Rules.from_mapping(entry.get("rules"))
        except (TypeError, ValueError) as error:
            raise ExpectedError(f"{where}: {error}") from error
        result.checks.append(
            Check(
                name=entry["name"],
                kind=kinds[0],
                refs=refs,
                rules=rules,
                unverified=bool(entry.get("unverified", False)),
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
    return any(bbox[0] <= lon <= bbox[2] and bbox[1] <= lat <= bbox[3] for lon, lat in coords)


class Resolver:
    """Find the blocks a reference points at in a build."""

    def __init__(self, build: BuildResult, radius_m: float) -> None:
        self.build = build
        self.radius_m = radius_m
        self.by_line: dict[str, list[int]] = defaultdict(list)
        for index, segment in enumerate(build.segments):
            for name in {normalize_line(n) for n in segment.names}:
                self.by_line[name].append(index)
        self.stations: dict[str, list[tuple[float, float]]] = defaultdict(list)
        for station in build.stations:
            self.stations[normalize_station(station.name)].append((station.lon, station.lat))
        self.boxes = [
            (
                min(lon for lon, _ in s.coords),
                min(lat for _, lat in s.coords),
                max(lon for lon, _ in s.coords),
                max(lat for _, lat in s.coords),
            )
            for s in build.segments
        ]

    def _line_segments(self, names: tuple[str, ...]) -> set[int]:
        return {s for name in names for s in self.by_line.get(normalize_line(name), ())}

    def segments(self, ref: Ref) -> set[int]:
        segments = self.build.segments
        if ref.station is None:
            return {s for s in self._line_segments(ref.line) if _inside(segments[s].coords, ref.bbox)}
        allowed = self._line_segments(ref.line) if ref.line else None
        margin_lat = self.radius_m / 111_000
        found: set[int] = set()
        for point in self.stations.get(normalize_station(ref.station), ()):
            if not _inside([point], ref.bbox):
                continue
            margin_lon = margin_lat * 2  # generous at Japan's latitudes
            for index, box in enumerate(self.boxes):
                if allowed is not None and index not in allowed:
                    continue
                if not (
                    box[0] - margin_lon <= point[0] <= box[2] + margin_lon
                    and box[1] - margin_lat <= point[1] <= box[3] + margin_lat
                ):
                    continue
                if point_line_distance_m(point, segments[index].coords) <= self.radius_m:
                    found.add(index)
        return found

    def blocks(self, ref: Ref) -> set[int]:
        return {self.build.segments[s].block for s in self.segments(ref)}


def _gauge_bits(build: BuildResult, ref: Ref) -> int | None:
    if ref.gauge is None:
        return None
    gauges = build.graph.gauges
    return 1 << gauges.index(ref.gauge) if ref.gauge in gauges else 0


def evaluate(build: BuildResult, expected: ExpectedFile) -> list[CheckResult]:
    resolver = Resolver(build, expected.radius_m)
    cache: dict[Rules, Result] = {}
    results: list[CheckResult] = []
    for check in expected.checks:
        if check.rules not in cache:
            cache[check.rules] = compute_networks(build.graph, check.rules)
        networks = cache[check.rules]
        found: list[set[int]] = []
        reached: list[set[int]] = []
        for ref in check.refs:
            blocks = resolver.blocks(ref)
            bits = _gauge_bits(build, ref)
            found.append(blocks)
            reached.append({net for b in blocks for net in networks.networks_of(b, bits)})
        missing = [ref.label() for ref, blocks in zip(check.refs, found, strict=True) if not blocks]
        disabled = [ref.label() for ref, nets in zip(check.refs, reached, strict=True) if not nets]
        if check.kind == "absent":
            present = [ref.label() for ref, nets in zip(check.refs, reached, strict=True) if nets]
            results.append(CheckResult(check, not present, f"present: {present}" if present else "absent"))
            continue
        if missing:
            results.append(CheckResult(check, False, f"not found in the build: {missing}"))
            continue
        if disabled:
            results.append(CheckResult(check, False, f"no enabled track under these rules: {disabled}"))
            continue
        if check.kind == "same":
            common = set.intersection(*reached)
            detail = (
                "one network"
                if common
                else "split across networks: "
                + "; ".join(f"{ref.label()} -> {sorted(nets)}" for ref, nets in zip(check.refs, reached, strict=True))
            )
            results.append(CheckResult(check, bool(common), detail))
        else:
            shared = [
                (check.refs[i].label(), check.refs[j].label())
                for i in range(len(reached))
                for j in range(i + 1, len(reached))
                if reached[i] & reached[j]
            ]
            results.append(CheckResult(check, not shared, f"connected: {shared}" if shared else "separate"))
    return results
