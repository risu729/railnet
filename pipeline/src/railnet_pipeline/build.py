"""Run a build: extract, graph, published graph files, segment GeoJSON and report."""

import hashlib
import json
import os
from collections import defaultdict
from collections.abc import Callable, Iterable, Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .expected import ExpectedError, evaluate, load_expected
from .extract import extract
from .graph import BuildResult, Segment, build_graph
from .graphbin import encode_graph, graph_meta, meta_bytes
from .model import KINDS
from .overrides import load_overrides
from .report import (
    DiffLimits,
    build_report,
    diff_networks,
    network_snapshot,
    report_markdown,
)

SEGMENTS_FILE = "segments.geojsonseq"
BOUNDARIES_FILE = "boundaries.geojsonseq"
BUILD_FILE = "build.json"
REPORT_JSON = "report.json"
REPORT_MD = "report.md"
NETWORKS_FILE = "networks.json"


@dataclass
class BuildPaths:
    dist: Path
    work: Path

    def graph_dir(self, build_id: str) -> Path:
        return self.dist / "graph" / build_id


def _merge_lines(parts: list[Segment]) -> list[list[tuple[float, float]]]:
    """Join segments end to end where exactly two of them meet, like a line merge."""
    at: dict[int, list[tuple[int, int]]] = defaultdict(list)
    for index, part in enumerate(parts):
        at[part.start].append((index, 0))
        at[part.end].append((index, 1))
    used: set[int] = set()

    def walk(index: int, from_end: int) -> list[tuple[float, float]]:
        coords = list(
            parts[index].coords if from_end == 0 else reversed(parts[index].coords)
        )
        used.add(index)
        node = parts[index].end if from_end == 0 else parts[index].start
        while len(at[node]) == 2:
            following = [(i, e) for i, e in at[node] if i not in used]
            if not following:
                break
            index, end = following[0]
            used.add(index)
            step = parts[index].coords if end == 0 else parts[index].coords[::-1]
            coords.extend(step[1:])
            node = parts[index].end if end == 0 else parts[index].start
        return coords

    lines = []
    for index, part in enumerate(parts):
        if index in used:
            continue
        if len(at[part.start]) != 2:
            lines.append(walk(index, 0))
        elif len(at[part.end]) != 2:
            lines.append(walk(index, 1))
    # What is left forms rings in which every node joins exactly two segments.
    lines += [walk(index, 0) for index in range(len(parts)) if index not in used]
    return lines


def segment_features(build: BuildResult) -> Iterator[dict[str, Any]]:
    """GeoJSON features for tippecanoe: one per block, way name and train protection,
    with the segments merged into as few lines as possible. `block` is the promoteId."""
    groups: dict[tuple[int, str | None, tuple[str, ...]], list[Segment]] = defaultdict(
        list
    )
    for segment in build.segments:
        groups[(segment.block, segment.name, segment.protection)].append(segment)
    graph = build.graph
    for (block, name, protection), parts in sorted(
        groups.items(), key=lambda item: (item[0][0], item[0][1] or "", item[0][2])
    ):
        attrs = parts[0].attrs
        properties: dict[str, Any] = {
            "block": block,
            "kind": attrs.kind,
            "status": attrs.status,
            "flags": attrs.flags,
            "multi_gauge": 1 if graph.block_gauges[block].bit_count() > 1 else 0,
        }
        if name is not None:
            properties["name"] = name
        if protection:
            properties["protection"] = ";".join(protection)
        lines = [
            [[round(lon, 7), round(lat, 7)] for lon, lat in line]
            for line in _merge_lines(parts)
        ]
        geometry = (
            {"type": "LineString", "coordinates": lines[0]}
            if len(lines) == 1
            else {"type": "MultiLineString", "coordinates": lines}
        )
        yield {"type": "Feature", "geometry": geometry, "properties": properties}


def boundary_features(build: BuildResult) -> Iterator[dict[str, Any]]:
    """Point features for tippecanoe's boundary layer: one per link and joint where the
    linked blocks differ in gauge, electrification or drive. `link` is the promoteId."""
    for boundary in build.boundaries:
        yield {
            "type": "Feature",
            "geometry": {
                "type": "Point",
                "coordinates": [round(boundary.lon, 7), round(boundary.lat, 7)],
            },
            "properties": {"link": boundary.link},
        }


def write_features(
    features: Iterable[dict[str, Any]], path: Path, update: Callable[[bytes], None]
) -> None:
    """Write an RFC 8142 GeoJSON text sequence and pass its bytes to `update`."""
    with path.open("wb") as stream:
        for feature in features:
            record = (
                b"\x1e"
                + json.dumps(
                    feature, ensure_ascii=False, separators=(",", ":")
                ).encode()
                + b"\n"
            )
            update(record)
            stream.write(record)


def make_build_id(osm_timestamp: str, digest: str) -> str:
    stamp = osm_timestamp.replace("-", "").replace(":", "")
    return f"{stamp}-{digest[:8]}"


def write_outputs(build: BuildResult, paths: BuildPaths) -> str:
    """Write graph.meta.json, graph.bin and the segment GeoJSON; return the build ID.

    The build ID is the OSM timestamp plus a short hash of everything published, so
    a rebuild of the same input and code gives the same ID.
    """
    paths.work.mkdir(parents=True, exist_ok=True)
    graph_bytes = encode_graph(build.graph)
    digest = hashlib.sha256(graph_bytes)
    digest.update(meta_bytes(graph_meta(build.graph, "", build.osm_timestamp)))
    written = {
        SEGMENTS_FILE: segment_features(build),
        BOUNDARIES_FILE: boundary_features(build),
    }
    for name, features in written.items():
        write_features(features, paths.work / (name + ".partial"), digest.update)
    build_id = make_build_id(build.osm_timestamp, digest.hexdigest())
    for name in written:
        os.replace(paths.work / (name + ".partial"), paths.work / name)
    graph_dir = paths.graph_dir(build_id)
    graph_dir.mkdir(parents=True, exist_ok=True)
    (graph_dir / "graph.bin").write_bytes(graph_bytes)
    (graph_dir / "graph.meta.json").write_bytes(
        meta_bytes(graph_meta(build.graph, build_id, build.osm_timestamp))
    )
    return build_id


def run_build(
    source: Path,
    paths: BuildPaths,
    overrides_path: Path | None = None,
    expected_paths: list[Path] | None = None,
    previous: Path | None = None,
    limits: DiffLimits | None = None,
    accept_changes: bool = False,
) -> dict[str, Any]:
    """Build, validate and write the report.

    `previous` is the networks.json of an earlier build; the per-network change
    against it fails the build unless `accept_changes` is set.
    """
    overrides = load_overrides(overrides_path)
    expected = [load_expected(p) for p in expected_paths or []]
    known = [entry for file in expected for entry in file.gauge_breaks]
    listed = [node for k in known for node in k.nodes]
    repeated = sorted({node for node in listed if listed.count(node) > 1})
    if repeated:
        raise ExpectedError(f"gauge_breaks list these nodes more than once: {repeated}")
    paths.work.mkdir(parents=True, exist_ok=True)
    raw = extract(source, set(overrides.ways), workdir=paths.work)
    build = build_graph(raw, overrides)
    build_id = write_outputs(build, paths)
    checks = [result for file in expected for result in evaluate(build, file)]
    snapshot = network_snapshot(build, build_id)
    diff = None
    if previous is not None:
        baseline = json.loads(previous.read_text(encoding="utf-8"))
        diff = diff_networks(
            baseline, snapshot, limits or DiffLimits(), accepted=accept_changes
        )
    report = build_report(build, build_id, checks, diff, known)
    (paths.work / NETWORKS_FILE).write_text(
        json.dumps(snapshot, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    (paths.work / REPORT_JSON).write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    (paths.work / REPORT_MD).write_text(report_markdown(report), encoding="utf-8")
    (paths.work / BUILD_FILE).write_text(
        json.dumps(
            {
                "build_id": build_id,
                "osm_timestamp": build.osm_timestamp,
                "ok": report["ok"],
                "kinds": list(KINDS),
            },
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    return report
