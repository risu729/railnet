"""Read railway data from an OSM file with pyosmium in two passes (ADR 0001).

Pass 1 streams the input once, keeps the railway ways, the station nodes and the
route relations, and lets `BackReferenceWriter` add the nodes they reference to a
small file. Pass 2 reads only that small file with a node-location cache, so the
pipeline never builds a location index for the whole of Japan.
"""

import tempfile
from collections.abc import Collection
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path

import osmium
import osmium.filter

from .model import ROUTE_TYPES
from .tags import classify_way, is_crossing, is_station

FILTER_KEYS = ("railway", "disused:railway", "route", "public_transport")


@dataclass
class RawWay:
    id: int
    nodes: list[int]
    coords: list[tuple[float, float]]
    tags: dict[str, str]


@dataclass
class Station:
    id: int
    name: str
    lon: float
    lat: float


@dataclass
class RawData:
    ways: dict[int, RawWay] = field(default_factory=dict)
    crossings: set[int] = field(default_factory=set)
    stations: list[Station] = field(default_factory=list)
    # way ID -> [(route type, relation name)]
    routes: dict[int, list[tuple[str, str]]] = field(default_factory=dict)
    osm_timestamp: str = ""
    missing_locations: int = 0


def _keep_way(tags: osmium.osm.TagList, way_id: int, extra_ways: Collection[int]) -> bool:
    return way_id in extra_ways or classify_way(dict(tags)) is not None


def _keep_relation(tags: osmium.osm.TagList) -> bool:
    return tags.get("type") == "route" and tags.get("route") in ROUTE_TYPES


def _iso(value: datetime) -> str:
    return value.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def filter_railways(source: Path, target: Path, extra_ways: Collection[int] = ()) -> str:
    """Pass 1: write the railway subset of `source` with its referenced nodes.

    Returns the replication timestamp from the file header, or "" when it has none.
    """
    processor = osmium.FileProcessor(str(source)).with_filter(osmium.filter.KeyFilter(*FILTER_KEYS))
    timestamp = processor.header.get("osmosis_replication_timestamp", "")
    # remove_tags=False keeps the tags of referenced nodes: railway=railway_crossing
    # lives on nodes that are only referenced by the railway ways.
    writer = osmium.BackReferenceWriter(str(target), ref_src=str(source), overwrite=True, remove_tags=False)
    try:
        for obj in processor:
            if obj.is_node():
                keep = is_station(obj.tags)
            elif obj.is_way():
                keep = _keep_way(obj.tags, obj.id, extra_ways)
            else:
                keep = _keep_relation(obj.tags)
            if keep:
                writer.add(obj)
    finally:
        writer.close()
    return timestamp


def read_railways(subset: Path, extra_ways: Collection[int] = ()) -> RawData:
    """Pass 2: build ways with coordinates, crossings, stations and route names."""
    data = RawData()
    newest: datetime | None = None
    for obj in osmium.FileProcessor(str(subset)).with_locations():
        stamp = obj.timestamp
        if stamp is not None and stamp.timestamp() > 0 and (newest is None or stamp > newest):
            newest = stamp
        if obj.is_node():
            if is_crossing(obj.tags):
                data.crossings.add(obj.id)
            if is_station(obj.tags) and obj.location.valid():
                data.stations.append(Station(obj.id, obj.tags["name"], obj.location.lon, obj.location.lat))
        elif obj.is_way():
            if not _keep_way(obj.tags, obj.id, extra_ways):
                continue
            nodes: list[int] = []
            coords: list[tuple[float, float]] = []
            for node in obj.nodes:
                if not node.location.valid():
                    data.missing_locations += 1
                    continue
                if nodes and nodes[-1] == node.ref:
                    continue
                nodes.append(node.ref)
                coords.append((node.location.lon, node.location.lat))
            if len(nodes) >= 2:
                data.ways[obj.id] = RawWay(obj.id, nodes, coords, dict(obj.tags))
        elif obj.is_relation() and _keep_relation(obj.tags):
            name = obj.tags.get("name")
            if not name:
                continue
            for member in obj.members:
                if member.type == "w":
                    data.routes.setdefault(member.ref, []).append((obj.tags["route"], name))
    data.osm_timestamp = _iso(newest) if newest else "1970-01-01T00:00:00Z"
    return data


def extract(source: Path, extra_ways: Collection[int] = (), workdir: Path | None = None) -> RawData:
    """Run both passes; the replication timestamp wins over the newest object."""
    with tempfile.TemporaryDirectory(dir=workdir) as tmp:
        subset = Path(tmp) / "railways.osm.pbf"
        header_timestamp = filter_railways(source, subset, extra_ways)
        data = read_railways(subset, extra_ways)
    if header_timestamp:
        data.osm_timestamp = _iso(datetime.fromisoformat(header_timestamp))
    return data
