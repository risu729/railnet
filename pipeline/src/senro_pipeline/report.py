"""The build report (docs/data.md#validation): gauge coverage, near misses, network
changes against the previous build, and expected connectivity."""

from collections import defaultdict
from dataclasses import dataclass
from typing import Any

from .expected import CheckResult
from .graph import BuildResult
from .model import KINDS, Graph
from .rules import Rules, compute_networks

LIST_LIMIT = 200
UNNAMED = "(unnamed)"


@dataclass(frozen=True)
class DiffLimits:
    max_change: float = 0.10  # relative change of one network's length
    min_km: float = 20.0  # networks shorter than this in both builds are ignored


def network_lengths(graph: Graph) -> dict[str, float]:
    """Total length in km of the default-rule networks, keyed by representative name."""
    lengths: dict[str, float] = defaultdict(float)
    for network in compute_networks(graph, Rules()).networks:
        name = UNNAMED if network.name == 0xFFFFFFFF else graph.names[network.name]
        lengths[name] += network.length / 1000
    return dict(lengths)


def diff_networks(previous: Graph, current: Graph, limits: DiffLimits) -> dict[str, Any]:
    before, after = network_lengths(previous), network_lengths(current)
    changes = []
    for name in sorted(set(before) | set(after)):
        old, new = before.get(name, 0.0), after.get(name, 0.0)
        largest = max(old, new)
        relative = abs(new - old) / largest if largest else 0.0
        # Unnamed networks are summed into one entry, which is not a network: report it,
        # never fail on it.
        too_big = name != UNNAMED and largest >= limits.min_km and relative > limits.max_change
        if too_big or abs(new - old) >= 1.0:
            changes.append({"name": name, "previous_km": round(old, 3), "current_km": round(new, 3), "fail": too_big})
    return {
        "limits": {"max_change": limits.max_change, "min_km": limits.min_km},
        "changes": changes,
        "failed": any(c["fail"] for c in changes),
    }


def build_report(
    build: BuildResult,
    build_id: str,
    checks: list[CheckResult],
    diff: dict[str, Any] | None,
) -> dict[str, Any]:
    graph = build.graph
    by_kind: dict[str, dict[str, float]] = {kind: {"active": 0.0, "suspended": 0.0} for kind in KINDS}
    gauge_length: dict[str, float] = defaultdict(float)
    unknown: dict[int, float] = defaultdict(float)
    for segment in build.segments:
        status = "suspended" if segment.attrs.status else "active"
        by_kind[segment.attrs.kind][status] += segment.length / 1000
        gauge_length[segment.gauge_source] += segment.length / 1000
        if segment.gauge_source == "unknown":
            unknown[segment.way] += segment.length / 1000
    networks = compute_networks(graph, Rules()).networks
    top = sorted(networks, key=lambda n: -n.length)[:30]
    failed_checks = [r for r in checks if r.status == "fail"]
    return {
        "build_id": build_id,
        "osm_timestamp": build.osm_timestamp,
        "counts": {
            "segments": len(build.segments),
            "blocks": graph.nblocks,
            "links": len(graph.links),
            "gauges": graph.gauges,
            "names": len(graph.names),
            "missing_node_locations": build.missing_locations,
        },
        "length_km_by_kind": {k: {s: round(v, 3) for s, v in d.items()} for k, d in by_kind.items() if any(d.values())},
        "gauge": {
            "length_km_by_source": {k: round(v, 3) for k, v in sorted(gauge_length.items())},
            "without_gauge_tag_km": round(gauge_length["inferred"] + gauge_length["unknown"], 3),
            "unknown_ways": [
                {"way": way, "km": round(km, 3)} for way, km in sorted(unknown.items(), key=lambda i: -i[1])
            ][:LIST_LIMIT],
        },
        "near_misses": {
            "count": len(build.near_misses),
            "items": [
                {"node": m.node, "other": m.other, "distance_m": round(m.distance, 2), "ways": list(m.ways)}
                for m in build.near_misses[:LIST_LIMIT]
            ],
        },
        "untagged_shared_nodes": {
            "count": len(build.untagged_shared_nodes),
            "items": build.untagged_shared_nodes[:LIST_LIMIT],
        },
        "networks_default_rules": {
            "count": len(networks),
            "largest": [
                {
                    "name": None if n.name == 0xFFFFFFFF else graph.names[n.name],
                    "km": round(n.length / 1000, 3),
                    "blocks": len(n.blocks),
                }
                for n in top
            ],
        },
        "previous": diff,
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
        "ok": not failed_checks and not (diff and diff["failed"]),
    }


def _osm(kind: str, ident: int) -> str:
    return f"[{kind} {ident}](https://www.openstreetmap.org/{kind}/{ident})"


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
        "## Expected connectivity",
        "",
        "| Status | Check | Detail |",
        "| --- | --- | --- |",
    ]
    for item in report["expected"]:
        detail = str(item["detail"]).replace("|", "\\|")
        lines.append(f"| {item['status']} | {item['name']} | {detail} |")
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
    lines += [f"- {_osm('way', w['way'])}: {w['km']} km unknown" for w in gauge["unknown_ways"][:50]]
    near = report["near_misses"]
    lines += ["", "## Rail ends within 5 m that do not share a node", "", f"Count: {near['count']}", ""]
    lines += [
        f"- {_osm('node', m['node'])} and {_osm('node', m['other'])}: {m['distance_m']} m" for m in near["items"][:50]
    ]
    shared = report["untagged_shared_nodes"]
    lines += ["", "## Shared nodes where two ways pass through without `railway=railway_crossing`", ""]
    lines += [f"Count: {shared['count']}", ""]
    lines += [f"- {_osm('node', n)}" for n in shared["items"][:50]]
    lines += ["", "## Networks under the default rules", "", f"Count: {report['networks_default_rules']['count']}", ""]
    lines += [f"- {n['name'] or '(unnamed)'}: {n['km']} km" for n in report["networks_default_rules"]["largest"]]
    previous = report["previous"]
    lines += ["", "## Change from the previous build", ""]
    if previous is None:
        lines.append("No previous build was given.")
    else:
        lines.append(
            f"Limit: {previous['limits']['max_change']:.0%} for networks of at least {previous['limits']['min_km']} km."
        )
        lines.append("")
        lines += [
            f"- {'FAIL ' if c['fail'] else ''}{c['name']}: {c['previous_km']} km -> {c['current_km']} km"
            for c in previous["changes"]
        ]
    return "\n".join(lines) + "\n"
