"""The build report (docs/data.md#検証): gauge and electrification coverage, near misses, network
changes against the previous build, and expected connectivity."""

import math
from collections import defaultdict
from dataclasses import dataclass
from itertools import pairwise
from typing import Any

from .expected import CheckResult, KnownBreak
from .geo import point_line_distance_m
from .graph import NON_STEEL, SHORT_GAUGE_NETWORK_KM, SNAP_M, BuildResult
from .model import (
    FLAG_FREIGHT_ONLY,
    FLAG_ISOLATED,
    FLAG_LINEAR_MOTOR,
    FLAG_SIDING,
    GAUGE_UNKNOWN,
    KINDS,
    NO_NAME,
)
from .rules import Rules, compute_networks

LIST_LIMIT = 200
TOP_NETWORKS = 30  # networks listed in the report, longest first
SMALL_NETWORK_M = 1000.0  # networks shorter than this are listed one by one
SMALL_NETWORK_WAYS = 8  # ways listed per small network
NETWORK_NAMES = 8  # names listed per network, by their length in it
INDUSTRIAL = (
    FLAG_SIDING | FLAG_FREIGHT_ONLY
)  # freight-only sidings, including usage=industrial (tags.flags_from_tags)
NETWORKS_VERSION = 1
# A rail end this close to track of another network is listed for review (network_gaps).
GAP_M = 50.0
_GAP_CELL_DEG = 0.001  # about 110 m north-south; the cell size only affects speed
UNNAMED = "(unnamed)"


@dataclass(frozen=True)
class DiffLimits:
    max_change: float = 0.10  # relative change of one network's length
    min_km: float = 20.0  # networks shorter than this in both builds are ignored
    # A fragment shorter than this that appears or goes away next to a long network is
    # ignored (see diff_networks). Owner decision of 2026-12-09 18:28 UTC.
    min_part_km: float = 1.0


def network_snapshot(build: BuildResult, build_id: str) -> dict[str, Any]:
    """The networks under the default rules with the OSM way IDs in each, written to
    build/railnet/networks.json so that the next build can compare against it."""
    graph = build.graph
    result = compute_networks(graph, Rules())
    ways: dict[int, set[int]] = defaultdict(set)
    for segment in build.segments:
        for net in result.networks_of(segment.block):
            ways[net].add(segment.way)
    return {
        "version": NETWORKS_VERSION,
        "build_id": build_id,
        "rules": "default",
        "networks": [
            {
                "name": None if n.name == NO_NAME else graph.names[n.name],
                "km": round(n.length / 1000, 3),
                "ways": sorted(ways[n.id]),
            }
            for n in result.networks
        ],
    }


def _best_matches(
    overlap: dict[tuple[int, int], int],
    side: int,
    sizes: tuple[list[int], list[int]],
    other_km: list[float],
) -> dict[int, int]:
    """For each network on one side, the most similar network on the other side: the
    highest share of ways in common (shared ways over the union of both networks' ways), then the
    most shared ways, the longer, and the lower index.

    The share keeps a small fragment that shares one way with a long network (a way
    can be in several networks when parts of it are in different blocks) matched to
    its own copy in the other build rather than to the long network."""
    best: dict[int, tuple[float, int, float, int]] = {}
    for pair, count in overlap.items():
        mine, theirs = pair[side], pair[1 - side]
        share = count / (sizes[side][mine] + sizes[1 - side][theirs] - count)
        candidate = (share, count, other_km[theirs], -theirs)
        if mine not in best or candidate > best[mine]:
            best[mine] = candidate
    return {mine: -value[3] for mine, value in best.items()}


def diff_networks(
    previous: dict[str, Any],
    current: dict[str, Any],
    limits: DiffLimits,
    accepted: bool = False,
) -> dict[str, Any]:
    """Compare two network snapshots, matching networks by the OSM ways they share.

    Each network is paired with the most similar network of the other build (see
    `_best_matches`); a network without any shared way is paired with nothing (0 km). A
    pair fails when the longer side has at least `min_km` and the length changes by
    more than `max_change`. A split or a merge therefore fails through the smaller
    part, whose best match is the whole network on the other side.

    A pair is ignored when its shorter side is under `min_part_km` and the longer side
    is paired with another network of its own: a fragment that appears or goes away
    next to a long network that is still there (a way can be in several networks
    when parts of it are in different blocks). A long network that shrinks to, or
    leaves only, a fragment still fails, as does a fragment that grows. With
    `accepted`, the changes are reported but never fail the build.
    """
    before, after = previous["networks"], current["networks"]
    before_km = [n["km"] for n in before]
    after_km = [n["km"] for n in after]
    after_of_way: dict[int, list[int]] = defaultdict(list)
    for j, network in enumerate(after):
        for way in network["ways"]:
            after_of_way[way].append(j)
    overlap: dict[tuple[int, int], int] = defaultdict(int)
    for i, network in enumerate(before):
        for way in network["ways"]:
            for j in after_of_way.get(way, ()):
                overlap[(i, j)] += 1
    sizes = ([len(n["ways"]) for n in before], [len(n["ways"]) for n in after])
    forward = _best_matches(overlap, 0, sizes, after_km)
    backward = _best_matches(overlap, 1, sizes, before_km)
    pairs = {(i, forward.get(i)) for i in range(len(before))} | {
        (backward.get(j), j) for j in range(len(after))
    }
    changes = []
    for i, j in sorted(
        pairs,
        key=lambda p: (-1 if p[0] is None else p[0], -1 if p[1] is None else p[1]),
    ):
        old = before_km[i] if i is not None else 0.0
        new = after_km[j] if j is not None else 0.0
        largest = max(old, new)
        relative = abs(new - old) / largest if largest else 0.0
        fragment = (
            i is not None
            and j is not None
            and min(old, new) < limits.min_part_km
            and (forward.get(i) != j if old > new else backward.get(j) != i)
        )
        if fragment:
            continue
        too_big = largest >= limits.min_km and relative > limits.max_change
        if too_big or abs(new - old) >= 1.0:
            changes.append(
                {
                    "previous": None if i is None else before[i]["name"],
                    "current": None if j is None else after[j]["name"],
                    "previous_km": round(old, 3),
                    "current_km": round(new, 3),
                    "shared_ways": overlap.get((i, j), 0)
                    if i is not None and j is not None
                    else 0,
                    "fail": too_big,
                }
            )
    changes.sort(key=lambda c: -abs(c["current_km"] - c["previous_km"]))
    return {
        "previous_build_id": previous.get("build_id"),
        "limits": {
            "max_change": limits.max_change,
            "min_km": limits.min_km,
            "min_part_km": limits.min_part_km,
        },
        "accepted": accepted,
        "changes": changes,
        "failed": any(c["fail"] for c in changes),
    }


def gauge_break_report(build: BuildResult, known: list[KnownBreak]) -> dict[str, Any]:
    """Every gauge break (a join between tracks with no common gauge, or an end of a
    short network of one gauge), with the entry of data/expected/*.yaml that confirms
    it; an unconfirmed break and an entry that matches no break fail the build
    (docs/data.md#軌間の切れ目)."""
    by_node = {node: k for k in known for node in k.nodes}
    found = {b.node for b in build.gauge_breaks}
    items = []
    for b in build.gauge_breaks:
        entry = by_node.get(b.node)
        item: dict[str, Any] = {
            "node": b.node,
            "lon": round(b.point[0], 6),
            "lat": round(b.point[1], 6),
            "ways": [{"way": way, "gauges": list(gauges)} for way, gauges in b.ways],
            "status": ("unverified" if entry.unverified else "known")
            if entry
            else "unchecked",
        }
        if b.short_networks:
            item["short_networks"] = [
                {"gauge": gauge, "km": km} for gauge, km in b.short_networks
            ]
        if entry:
            item["name"] = entry.name
            item["source"] = entry.source
        items.append(item)
    stale = [
        {"node": node, "name": k.name}
        for k in known
        for node in k.nodes
        if node not in found
    ]
    unchecked = sum(1 for item in items if item["status"] == "unchecked")
    return {
        "count": len(items),
        "unchecked": unchecked,
        "unverified": sum(1 for item in items if item["status"] == "unverified"),
        "items": items,
        "stale": stale,
        "failed": bool(unchecked or stale),
    }


def _keys_meet(a: str, b: str) -> bool:
    """Two gauge keys could carry the same cars: they are the same, or one is unknown and the
    other is steel rail."""
    if a == b:
        return True
    return (a == GAUGE_UNKNOWN and b not in NON_STEEL) or (
        b == GAUGE_UNKNOWN and a not in NON_STEEL
    )


def network_gaps(build: BuildResult) -> list[dict[str, Any]]:
    """Rail ends within GAP_M of track in another network, under the default rules with
    isolated track enabled (Rules(includeIsolated=True)), and only through gauge keys that
    can meet. One entry per pair of networks, the closest. Each is either a join that OSM
    misses or a real separation, which someone has to check against a track diagram."""
    graph = build.graph
    result = compute_networks(graph, Rules(includeIsolated=True))
    # Per enabled block: its (gauge key, network) pairs.
    keyed = [
        [(graph.gauges[bit], net) for bit, net in pairs] for pairs in result.by_gauge
    ]
    degree: dict[int, int] = defaultdict(int)
    for segment in build.segments:
        degree[segment.start] += 1
        degree[segment.end] += 1

    def cell(point: tuple[float, float]) -> tuple[int, int]:
        return (
            math.floor(point[0] / _GAP_CELL_DEG),
            math.floor(point[1] / _GAP_CELL_DEG),
        )

    def enabled(segment: Any) -> bool:
        return segment.block >= 0 and bool(keyed[segment.block])

    ends: list[
        tuple[int, int, tuple[float, float]]
    ] = []  # (node, segment index, point)
    cells: dict[tuple[int, int], list[int]] = defaultdict(list)
    for index, segment in enumerate(build.segments):
        if not enabled(segment):
            continue
        for node, point in (
            (segment.start, segment.coords[0]),
            (segment.end, segment.coords[-1]),
        ):
            if (
                degree[node] == 1
            ):  # shared by no other segment of the build, suspended ones included
                cells[cell(point)].append(len(ends))
                ends.append((node, index, point))
    margin_lat = GAP_M / 111_000
    margin_lon = margin_lat * 2  # generous at Japan's latitudes
    found: dict[
        tuple[int, int], tuple[float, int, int, int]
    ] = {}  # (end's net, other net) -> closest
    for other, segment in enumerate(build.segments):
        if not enabled(segment):
            continue
        for a, b in pairwise(segment.coords):
            x0, y0 = cell((min(a[0], b[0]) - margin_lon, min(a[1], b[1]) - margin_lat))
            x1, y1 = cell((max(a[0], b[0]) + margin_lon, max(a[1], b[1]) + margin_lat))
            for x in range(x0, x1 + 1):
                for y in range(y0, y1 + 1):
                    for end in cells.get((x, y), ()):
                        node, index, point = ends[end]
                        block = build.segments[index].block
                        if block == segment.block:
                            continue
                        # Pairs are counted per gauge key: two dual-gauge blocks may share
                        # their 1435 mm network and still have separate 1067 mm ones.
                        keys = [
                            (mine, theirs)
                            for key, mine in keyed[block]
                            for other_key, theirs in keyed[segment.block]
                            if mine != theirs and _keys_meet(key, other_key)
                        ]
                        if not keys:
                            continue
                        distance = point_line_distance_m(point, [a, b])
                        if distance > GAP_M:
                            continue
                        for key in keys:
                            current = found.get(key)
                            if current is None or (distance, node) < current[:2]:
                                found[key] = (distance, node, index, other)
    # A pair seen from both sides is kept once, from the side with the closer end.
    pairs: dict[frozenset[int], tuple[int, int]] = {}
    for key, value in found.items():
        both = frozenset(key)
        if both not in pairs or value[:2] < found[pairs[both]][:2]:
            pairs[both] = key

    def describe(net: int) -> dict[str, Any]:
        network = result.networks[net]
        return {
            "name": None if network.name == NO_NAME else graph.names[network.name],
            "km": round(network.length / 1000, 3),
            "isolated": all(
                graph.block_flags[b] & FLAG_ISOLATED for b in network.blocks
            ),
        }

    items = []
    for mine_net, other_net in pairs.values():
        distance, node, index, other = found[(mine_net, other_net)]
        mine, theirs = build.segments[index], build.segments[other]
        point = mine.coords[0] if mine.start == node else mine.coords[-1]
        items.append(
            {
                "node": node,
                "way": mine.way,
                "other_way": theirs.way,
                "distance_m": round(distance, 2),
                "lon": round(point[0], 6),
                "lat": round(point[1], 6),
                "network": describe(mine_net),
                "other_network": describe(other_net),
            }
        )
    return sorted(items, key=lambda i: (i["distance_m"], i["node"], i["other_way"]))


def _gap_section(build: BuildResult) -> dict[str, Any]:
    # Every item is listed, unlike the other lists: each one is to be checked by hand.
    items = network_gaps(build)
    return {"max_m": GAP_M, "count": len(items), "items": items}


def build_report(
    build: BuildResult,
    build_id: str,
    checks: list[CheckResult],
    diff: dict[str, Any] | None,
    known_breaks: list[KnownBreak] | None = None,
) -> dict[str, Any]:
    graph = build.graph
    breaks = gauge_break_report(build, known_breaks or [])
    by_kind: dict[str, dict[str, float]] = {
        kind: {"active": 0.0, "suspended": 0.0} for kind in KINDS
    }
    gauge_length: dict[str, float] = defaultdict(float)
    unknown: dict[int, float] = defaultdict(float)
    power_length: dict[str, float] = defaultdict(float)
    power_unknown: dict[int, float] = defaultdict(float)
    power_km: dict[str, float] = defaultdict(float)
    linear_km: dict[str | None, float] = defaultdict(float)
    for segment in build.segments:
        km = segment.length / 1000
        power_length[segment.power_source] += km
        if segment.power_source == "unknown":
            power_unknown[segment.way] += km
        for key in segment.attrs.powers:
            power_km[key] += km / len(segment.attrs.powers)
        if segment.attrs.flags & FLAG_LINEAR_MOTOR:
            linear_km[segment.name] += km
        status = "suspended" if segment.attrs.status else "active"
        by_kind[segment.attrs.kind][status] += segment.length / 1000
        gauge_length[segment.gauge_source] += segment.length / 1000
        if segment.gauge_source == "unknown":
            unknown[segment.way] += segment.length / 1000
    result = compute_networks(graph, Rules())
    networks = result.networks
    top = sorted(networks, key=lambda n: -n.length)[:TOP_NETWORKS]
    wanted = {n.id for n in top}
    net_gauges: dict[int, set[str]] = defaultdict(set)
    net_names: dict[int, dict[str, float]] = defaultdict(lambda: defaultdict(float))
    industrial_km: dict[str | None, float] = defaultdict(float)
    industrial_nets: dict[str | None, set[int]] = defaultdict(set)
    for segment in build.segments:
        if segment.block < 0:
            continue
        nets = {net for _, net in result.by_gauge[segment.block]}
        if segment.attrs.flags & INDUSTRIAL == INDUSTRIAL:
            industrial_km[segment.name] += segment.length / 1000
            industrial_nets[segment.name] |= nets
        for bit, net in result.by_gauge[segment.block]:
            if net in wanted:
                net_gauges[net].add(graph.gauges[bit])
                if segment.name:
                    net_names[net][segment.name] += segment.length / 1000
    small = {n.id: n for n in networks if n.length < SMALL_NETWORK_M}
    small_ways: dict[int, dict[int, float]] = defaultdict(lambda: defaultdict(float))
    small_point: dict[int, tuple[float, float]] = {}
    small_sources: dict[int, set[str]] = defaultdict(set)
    small_gauges: dict[int, set[str]] = defaultdict(set)
    for segment in build.segments:
        if segment.block < 0:
            continue
        for bit, net in result.by_gauge[segment.block]:
            if net in small:
                small_ways[net][segment.way] += segment.length
                small_point.setdefault(net, segment.coords[0])
                small_sources[net].add(segment.gauge_source)
                small_gauges[net].add(graph.gauges[bit])
    failed_checks = [r for r in checks if r.status == "fail"]
    diff_failed = bool(diff and diff["failed"] and not diff["accepted"])
    return {
        "build_id": build_id,
        "osm_timestamp": build.osm_timestamp,
        "counts": {
            "segments": len(build.segments),
            "blocks": graph.nblocks,
            "links": len(graph.links),
            "gauges": graph.gauges,
            "powers": graph.powers,
            "names": len(graph.names),
            "missing_node_locations": build.missing_locations,
        },
        "length_km_by_kind": {
            k: {s: round(v, 3) for s, v in d.items()}
            for k, d in by_kind.items()
            if any(d.values())
        },
        "gauge": {
            "length_km_by_source": {
                k: round(v, 3) for k, v in sorted(gauge_length.items())
            },
            "without_gauge_tag_km": round(
                gauge_length["inferred"] + gauge_length["unknown"], 3
            ),
            "unknown_ways": [
                {"way": way, "km": round(km, 3)}
                for way, km in sorted(unknown.items(), key=lambda i: -i[1])
            ][:LIST_LIMIT],
            # Raw `gauge` values that could not be read, and gauge keys beyond the 32
            # that fit the bitmask; both are mapped to "unknown".
            "odd_values": [
                {
                    "way": o.way,
                    "value": o.value,
                    "reason": o.reason,
                    "km": round(o.km, 3),
                }
                for o in build.odd_gauges[:LIST_LIMIT]
            ],
            "odd_values_count": len(build.odd_gauges),
        },
        "electrification": {
            "length_km_by_source": {
                k: round(v, 3) for k, v in sorted(power_length.items())
            },
            "length_km_by_key": {k: round(power_km[k], 3) for k in graph.powers},
            "unknown_ways": [
                {"way": way, "km": round(km, 3)}
                for way, km in sorted(power_unknown.items(), key=lambda i: -i[1])
            ][:LIST_LIMIT],
            # Electrification tags that could not be read, and keys beyond the 32 that
            # fit the bitmask; the first are inferred, the second become "unknown".
            "odd_values": [
                {
                    "way": o.way,
                    "value": o.value,
                    "reason": o.reason,
                    "km": round(o.km, 3),
                }
                for o in build.odd_powers[:LIST_LIMIT]
            ],
            "odd_values_count": len(build.odd_powers),
            "linear_motor_km_by_name": {
                (name or UNNAMED): round(km, 3)
                for name, km in sorted(linear_km.items(), key=lambda i: -i[1])
            },
        },
        "near_misses": {
            "count": len(build.near_misses),
            "items": [
                {
                    "node": m.node,
                    "way": m.way,
                    "other_way": m.other_way,
                    "distance_m": round(m.distance, 2),
                }
                for m in build.near_misses[:LIST_LIMIT]
            ],
        },
        "network_gaps": _gap_section(build),
        "auto_joins": {
            "turntable": sum(1 for j in build.auto_joins if j.reason == "turntable"),
            "near": sum(1 for j in build.auto_joins if j.reason == "near"),
            "items": [
                {
                    "node": j.node,
                    "way": j.way,
                    "other_way": j.other_way,
                    "distance_m": round(j.distance, 2),
                    "reason": j.reason,
                }
                for j in build.auto_joins[:LIST_LIMIT]
            ],
        },
        "isolated": {
            "count": len(build.isolated),
            "km": round(sum(p.km for p in build.isolated), 3),
            "items": [
                {
                    "name": p.name,
                    "km": round(p.km, 3),
                    "way": p.way,
                    "lon": round(p.point[0], 5),
                    "lat": round(p.point[1], 5),
                }
                for p in build.isolated[:LIST_LIMIT]
            ],
        },
        "abolished": {
            "count": len(build.abolished),
            "km": round(sum(line.km for line in build.abolished), 3),
            "items": [
                {
                    "name": line.name,
                    "end_date": line.end_date,
                    "km": round(line.km, 3),
                    "ways": line.ways,
                    "way": line.way,
                    "lon": round(line.point[0], 5),
                    "lat": round(line.point[1], 5),
                }
                for line in build.abolished[:LIST_LIMIT]
            ],
        },
        "untagged_shared_nodes": {
            "count": len(build.untagged_shared_nodes),
            "items": build.untagged_shared_nodes[:LIST_LIMIT],
        },
        "grade_separated_nodes": {
            "count": len(build.grade_separated_nodes),
            "items": build.grade_separated_nodes[:LIST_LIMIT],
        },
        "unpaired_crossing_ends": {
            "count": len(build.unpaired_crossing_ends),
            "items": [
                {"node": n, "way": w}
                for n, w in build.unpaired_crossing_ends[:LIST_LIMIT]
            ],
        },
        "override_problems": build.override_problems,
        "freight_sidings": {
            "unnamed_km": round(industrial_km.pop(None, 0.0), 3),
            "named_count": len(industrial_km),
            "items": [
                {
                    "name": name,
                    "km": round(km, 3),
                    "networks": [
                        {
                            "name": None
                            if networks[net].name == NO_NAME
                            else graph.names[networks[net].name],
                            "km": round(networks[net].length / 1000, 3),
                        }
                        for net in sorted(
                            industrial_nets[name], key=lambda n: -networks[n].length
                        )
                    ],
                }
                for name, km in sorted(industrial_km.items(), key=lambda i: -i[1])[
                    :LIST_LIMIT
                ]
            ],
        },
        "networks_default_rules": {
            "count": len(networks),
            "largest": [
                {
                    "name": None if n.name == NO_NAME else graph.names[n.name],
                    "km": round(n.length / 1000, 3),
                    "blocks": len(n.blocks),
                    "gauges": sorted(net_gauges[n.id]),
                    "main_names": [
                        name
                        for name, _ in sorted(
                            net_names[n.id].items(), key=lambda i: -i[1]
                        )[:NETWORK_NAMES]
                    ],
                }
                for n in top
            ],
        },
        "small_networks": {
            "under_km": SMALL_NETWORK_M / 1000,
            "count": len(small),
            "items": [
                {
                    "name": None if n.name == NO_NAME else graph.names[n.name],
                    "km": round(n.length / 1000, 3),
                    "gauges": sorted(small_gauges[n.id]),
                    "gauge_sources": sorted(small_sources[n.id]),
                    "kinds": sorted(
                        {graph.kinds[graph.block_kind[b]] for b in n.blocks}
                    ),
                    "flags": sorted({graph.block_flags[b] for b in n.blocks}),
                    "ways": [
                        w
                        for w, _ in sorted(
                            small_ways[n.id].items(), key=lambda i: -i[1]
                        )
                    ][:SMALL_NETWORK_WAYS],
                    "lon": round(small_point.get(n.id, (0.0, 0.0))[0], 5),
                    "lat": round(small_point.get(n.id, (0.0, 0.0))[1], 5),
                }
                for n in sorted(small.values(), key=lambda n: -n.length)[:LIST_LIMIT]
            ],
        },
        "previous": diff,
        "gauge_breaks": breaks,
        "expected": [
            {
                "name": r.check.name,
                "kind": r.check.kind,
                "status": r.status,
                "detail": r.detail,
                **({"note": r.check.note} if r.check.note else {}),
            }
            for r in checks
        ],
        "ok": not failed_checks
        and not diff_failed
        and not build.override_problems
        and not breaks["failed"],
    }


def _osm(kind: str, ident: int) -> str:
    return f"[{kind} {ident}](https://www.openstreetmap.org/{kind}/{ident})"


def _cell(text: object) -> str:
    return str(text).replace("|", "\\|")


def _network(name: str | None) -> str:
    return name or UNNAMED


def report_markdown(report: dict[str, Any]) -> str:
    lines = [
        f"# Data build report `{report['build_id']}`",
        "",
        f"- OSM timestamp: {report['osm_timestamp']}",
        f"- Result: {'pass' if report['ok'] else 'FAIL'}",
        (
            f"- Segments {report['counts']['segments']}, blocks {report['counts']['blocks']}, "
            f"links {report['counts']['links']}, gauges {', '.join(report['counts']['gauges'])}"
        ),
        "",
        "## Overrides that match nothing or change nothing",
        "",
    ]
    problems = report["override_problems"]
    lines += [f"- FAIL {_cell(p)}" for p in problems] if problems else ["None."]
    lines += [
        "",
        "## Expected connectivity",
        "",
        "| Status | Check | Detail |",
        "| --- | --- | --- |",
    ]
    for item in report["expected"]:
        lines.append(
            f"| {item['status']} | {_cell(item['name'])} | {_cell(item['detail'])} |"
        )
    breaks = report["gauge_breaks"]
    lines += [
        "",
        "## Gauge breaks: joins with no common gauge and ends of short networks",
        "",
        (
            f"Count: {breaks['count']}, unchecked: {breaks['unchecked']}, unverified: {breaks['unverified']}. Joins"
            " where two ways share no gauge, and the ends of networks of one gauge shorter than"
            f" {SHORT_GAUGE_NETWORK_KM:g} km where track of another gauge goes on (marked with the network). A join"
            " is checked when an entry under `gauge_breaks` in data/expected/*.yaml cites a source that confirms it"
            " (`unverified` when no source settles it); an unchecked join fails the build until an override fixes"
            " it or such an entry is added."
        ),
        "",
    ]
    for b in breaks["items"]:
        ways = ", ".join(
            f"{_osm('way', w['way'])} ({';'.join(w['gauges'])})" for w in b["ways"]
        )
        label = (
            f"{b['status']}: {_cell(b['name'])}"
            if b["status"] != "unchecked"
            else "FAIL unchecked"
        )
        short = "".join(
            f"end of a {n['km']} km network of {n['gauge']}; "
            for n in b.get("short_networks", [])
        )
        lines.append(
            f"- {label}: {_osm('node', b['node'])} at {b['lat']}, {b['lon']}; {short}{ways}"
        )
    lines += [
        f"- FAIL entry matches no join: node {s['node']} ({_cell(s['name'])})"
        for s in breaks["stale"]
    ]
    gauge = report["gauge"]
    lines += [
        "",
        "## Gauge",
        "",
        (
            f"Track without a `gauge` tag: {gauge['without_gauge_tag_km']} km "
            f"(inferred {gauge['length_km_by_source'].get('inferred', 0)} km, "
            f"unknown {gauge['length_km_by_source'].get('unknown', 0)} km)."
        ),
        "",
    ]
    lines += [
        f"- {_osm('way', w['way'])}: {w['km']} km unknown"
        for w in gauge["unknown_ways"][:50]
    ]
    lines += ["", f"Gauge values mapped to `unknown`: {gauge['odd_values_count']}", ""]
    lines += [
        f"- {_osm('way', o['way'])}: `{_cell(o['value'])}` ({o['reason']}, {o['km']} km)"
        for o in gauge["odd_values"][:50]
    ]
    power = report["electrification"]
    lines += [
        "",
        "## Electrification",
        "",
        (
            f"From tags {power['length_km_by_source'].get('tag', 0)} km, "
            f"inferred {power['length_km_by_source'].get('inferred', 0)} km, "
            f"unknown {power['length_km_by_source'].get('unknown', 0)} km."
        ),
        "",
    ]
    lines += [f"- `{key}`: {km} km" for key, km in power["length_km_by_key"].items()]
    lines += ["", "Ways with unknown electrification, longest first:", ""]
    lines += [
        f"- {_osm('way', w['way'])}: {w['km']} km unknown"
        for w in power["unknown_ways"][:50]
    ]
    lines += [
        "",
        f"Electrification tags that could not be read: {power['odd_values_count']}",
        "",
    ]
    lines += [
        f"- {_osm('way', o['way'])}: `{_cell(o['value'])}` ({o['reason']}, {o['km']} km)"
        for o in power["odd_values"][:50]
    ]
    lines += ["", "Linear-motor track by name:", ""]
    lines += [
        f"- {_cell(name)}: {km} km"
        for name, km in power["linear_motor_km_by_name"].items()
    ] or ["None."]
    near = report["near_misses"]
    lines += [
        "",
        "## Rail ends within 5 m of another track that they do not join",
        "",
        f"Count: {near['count']}",
        "",
    ]
    lines += [
        f"- {_osm('node', m['node'])} ({_osm('way', m['way'])}) is {m['distance_m']} m from {_osm('way', m['other_way'])}"
        for m in near["items"][:50]
    ]
    gaps = report["network_gaps"]
    lines += [
        "",
        f"## Rail ends within {gaps['max_m']:g} m of another network",
        "",
        (
            "Under the default rules with isolated track counted as networks of its own, and only where the two"
            " gauges can meet (the same gauge key, or unknown against steel rail). One per pair of networks, the"
            " closest, so one gap can give several items (dual-gauge or unknown track). Each is a join that OSM misses"
            " or a real separation: check it against a track diagram, then add a force_join to data/overrides.yaml"
            " or a `different` check to data/expected/ (a `different` check does not remove the item)."
        ),
        "",
        f"Count: {gaps['count']} (all listed)",
        "",
    ]
    lines += [
        f"- {g['distance_m']} m: {_osm('node', g['node'])} ({_osm('way', g['way'])}) of "
        f"{_network(g['network']['name'])} ({g['network']['km']} km{', isolated' if g['network']['isolated'] else ''})"
        f" to {_osm('way', g['other_way'])} of {_network(g['other_network']['name'])} ({g['other_network']['km']} km"
        f"{', isolated' if g['other_network']['isolated'] else ''}) at {g['lat']}, {g['lon']}"
        for g in gaps["items"]
    ]
    joins = report["auto_joins"]
    lines += ["", "## Way ends joined automatically", ""]
    lines += [
        f"On a turntable or traverser: {joins['turntable']}; within {SNAP_M:g} m of other track: {joins['near']}",
        "",
    ]
    lines += [
        f"- {_osm('node', j['node'])} ({_osm('way', j['way'])}) to {_osm('way', j['other_way'])}: "
        f"{j['reason']}, {j['distance_m']} m"
        for j in joins["items"][:50]
    ]
    isolated = report["isolated"]
    lines += ["", "## Isolated track (hidden by default)", ""]
    lines += [f"Pieces: {isolated['count']}, {isolated['km']} km in all", ""]
    lines += [
        f"- {_network(p['name'])}: {p['km']} km, longest way {_osm('way', p['way'])} at {p['lat']}, {p['lon']}"
        for p in isolated["items"][:50]
    ]
    abolished = report["abolished"]
    lines += ["", "## Abolished track left out (disused with `end_date`)", ""]
    lines += [f"Lines: {abolished['count']}, {abolished['km']} km in all", ""]
    lines += [
        f"- {_network(a['name'])}, end_date {a['end_date']}: {a['km']} km in {a['ways']} ways, longest "
        f"{_osm('way', a['way'])} at {a['lat']}, {a['lon']}"
        for a in abolished["items"][:100]
    ]
    shared = report["untagged_shared_nodes"]
    lines += [
        "",
        "## Shared nodes where two ways pass through without `railway=railway_crossing`",
        "",
    ]
    lines += [f"Count: {shared['count']}", ""]
    lines += [f"- {_osm('node', n)}" for n in shared["items"][:50]]
    levels = report["grade_separated_nodes"]
    lines += [
        "",
        "## Shared nodes where ways on different levels pass through, treated as crossings",
        "",
        f"Count: {levels['count']}",
        "",
    ]
    lines += [f"- {_osm('node', n)}" for n in levels["items"][:50]]
    unpaired = report["unpaired_crossing_ends"]
    lines += [
        "",
        "## Ways ending at a diamond crossing without a straight continuation",
        "",
    ]
    lines += [f"Count: {unpaired['count']}", ""]
    lines += [
        f"- {_osm('way', u['way'])} at {_osm('node', u['node'])}"
        for u in unpaired["items"][:50]
    ]
    lines += [
        "",
        "## Networks under the default rules",
        "",
        f"Count: {report['networks_default_rules']['count']}",
        "",
    ]
    lines += [
        f"- {_network(n['name'])}: {n['km']} km, gauge {', '.join(n['gauges']) or 'none'}; "
        f"longest names: {', '.join(n['main_names']) or 'none'}"
        for n in report["networks_default_rules"]["largest"]
    ]
    small = report["small_networks"]
    lines += [
        "",
        f"## Networks under {small['under_km']} km under the default rules",
        "",
    ]
    shown = (
        f" (the longest {len(small['items'])} listed)"
        if len(small["items"]) < small["count"]
        else ""
    )
    lines += [f"Count: {small['count']}{shown}", ""]
    lines += [
        f"- {_network(n['name'])}: {n['km']} km, gauge {', '.join(n['gauges'])} "
        f"({', '.join(n['gauge_sources'])}), kind {', '.join(n['kinds'])}, flags {', '.join(map(str, n['flags']))}, "
        f"at {n['lat']}, {n['lon']}; ways {', '.join(_osm('way', w) for w in n['ways'])}"
        for n in small["items"]
    ]
    previous = report["previous"]
    lines += ["", "## Change from the previous build", ""]
    if previous is None:
        lines.append("No baseline: no previous network snapshot was given.")
    else:
        lines.append(
            f"Compared with `{previous['previous_build_id']}`, networks matched by shared OSM ways. "
            f"Limit: {previous['limits']['max_change']:.0%} for networks of at least {previous['limits']['min_km']} km; "
            f"fragments under {previous['limits']['min_part_km']} km next to a long network that is still there are ignored."
        )
        if previous["accepted"]:
            lines.append(
                "The changes were accepted for this run (`accept_changes`), so they do not fail the build."
            )
        lines.append("")
        lines += [
            f"- {'FAIL ' if c['fail'] else ''}{_network(c['previous'])} {c['previous_km']} km -> "
            f"{_network(c['current'])} {c['current_km']} km ({c['shared_ways']} shared ways)"
            for c in previous["changes"]
        ]
    industrial = report["freight_sidings"]
    lines += [
        "",
        "## Freight-only sidings and industrial lines (専用線) and the networks they are in",
        "",
        (
            "Track that is both a siding and freight-only: `usage=industrial` (専用線), and"
            " `service=siding|yard|spur|crossover` that is freight-only and on no passenger route. Listed under the"
            " name shown on the map, which is the line's name when the track is in a line relation; the 50 longest names."
        ),
        "",
        f"Named: {industrial['named_count']}; unnamed: {industrial['unnamed_km']} km",
        "",
    ]
    lines += [
        f"- {_cell(i['name'])}: {i['km']} km, in "
        + (
            ", ".join(f"{_network(n['name'])} ({n['km']} km)" for n in i["networks"])
            or "no network (all of it is disabled under the default rules, e.g. suspended)"
        )
        for i in industrial["items"][:50]
    ]
    return "\n".join(lines) + "\n"
