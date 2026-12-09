"""Run a build: extract, graph, published graph files, segment GeoJSON and report."""

import hashlib
import json
import os
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .expected import evaluate, load_expected
from .extract import extract
from .graph import BuildResult, build_graph
from .graphbin import encode_graph, graph_meta, meta_bytes, read_graph_dir
from .model import KINDS
from .overrides import load_overrides
from .report import DiffLimits, build_report, diff_networks, report_markdown

SEGMENTS_FILE = "segments.geojsonseq"
BUILD_FILE = "build.json"
REPORT_JSON = "report.json"
REPORT_MD = "report.md"


@dataclass
class BuildPaths:
    dist: Path
    work: Path

    def graph_dir(self, build_id: str) -> Path:
        return self.dist / "graph" / build_id


def segment_features(build: BuildResult) -> Iterator[dict[str, Any]]:
    """GeoJSON features for tippecanoe: one per segment, `block` is the promoteId."""
    for segment in build.segments:
        properties: dict[str, Any] = {
            "block": segment.block,
            "kind": segment.attrs.kind,
            "status": segment.attrs.status,
            "flags": segment.attrs.flags,
        }
        if segment.name is not None:
            properties["name"] = segment.name
        yield {
            "type": "Feature",
            "geometry": {
                "type": "LineString",
                "coordinates": [[round(lon, 7), round(lat, 7)] for lon, lat in segment.coords],
            },
            "properties": properties,
        }


def write_segments(build: BuildResult, path: Path, update: Callable[[bytes], None]) -> None:
    """Write an RFC 8142 GeoJSON text sequence and pass its bytes to `update`."""
    with path.open("wb") as stream:
        for feature in segment_features(build):
            record = b"\x1e" + json.dumps(feature, ensure_ascii=False, separators=(",", ":")).encode() + b"\n"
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
    partial = paths.work / (SEGMENTS_FILE + ".partial")
    write_segments(build, partial, digest.update)
    build_id = make_build_id(build.osm_timestamp, digest.hexdigest())
    os.replace(partial, paths.work / SEGMENTS_FILE)
    graph_dir = paths.graph_dir(build_id)
    graph_dir.mkdir(parents=True, exist_ok=True)
    (graph_dir / "graph.bin").write_bytes(graph_bytes)
    (graph_dir / "graph.meta.json").write_bytes(meta_bytes(graph_meta(build.graph, build_id, build.osm_timestamp)))
    return build_id


def run_build(
    source: Path,
    paths: BuildPaths,
    overrides_path: Path | None = None,
    expected_paths: list[Path] | None = None,
    previous: Path | None = None,
    limits: DiffLimits | None = None,
) -> dict[str, Any]:
    overrides = load_overrides(overrides_path)
    expected = [load_expected(p) for p in expected_paths or []]
    paths.work.mkdir(parents=True, exist_ok=True)
    raw = extract(source, set(overrides.ways), workdir=paths.work)
    build = build_graph(raw, overrides)
    build_id = write_outputs(build, paths)
    checks = [result for file in expected for result in evaluate(build, file)]
    diff = None
    if previous is not None:
        _, previous_graph = read_graph_dir(previous)
        diff = diff_networks(previous_graph, build.graph, limits or DiffLimits())
    report = build_report(build, build_id, checks, diff)
    (paths.work / REPORT_JSON).write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (paths.work / REPORT_MD).write_text(report_markdown(report), encoding="utf-8")
    (paths.work / BUILD_FILE).write_text(
        json.dumps(
            {"build_id": build_id, "osm_timestamp": build.osm_timestamp, "ok": report["ok"], "kinds": list(KINDS)},
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    return report
