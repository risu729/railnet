"""Read railway data from an OSM file with pyosmium in two passes (ADR 0001).

Pass 1 streams the input once, keeps the railway ways, the route relations, the
`route_master` relations that group them, and the named objects that locate a station
(station nodes, and closed ways and multipolygon relations tagged as a station or
`landuse=railway`), and lets `BackReferenceWriter` add the objects they reference to a
small file. Pass 2 reads only that small file with a node-location cache, so the
pipeline never builds a location index for the whole of Japan; it joins the member
ways of the station multipolygons into rings itself, so it needs no area index either.
"""

import tempfile
from collections.abc import Collection
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path

import osmium
import osmium.filter

from .geo import polygon_centroid
from .model import ROUTE_TYPES
from .tags import (
    classify_way,
    is_abolished,
    is_anchor_area,
    is_crossing,
    is_station,
    is_turntable,
)

# `landuse` passes every landuse object of the input to Python, which drops all but the
# named `landuse=railway` areas; the subset stays small.
FILTER_KEYS = (
    "railway",
    "disused:railway",
    "route",
    "route_master",
    "public_transport",
    "landuse",
)


@dataclass
class RawWay:
    id: int
    nodes: list[int]
    coords: list[tuple[float, float]]
    tags: dict[str, str]


@dataclass
class Station:
    """A named point that locates a station for expected.py, and nothing else: it never
    becomes track or changes the graph.

    A node is its own point; an area (`osm_type` way or relation) is located at its
    centroid. `landuse` marks a `landuse=railway` area that is not tagged as a station.
    """

    id: int
    name: str
    lon: float
    lat: float
    osm_type: str = "node"
    landuse: bool = False


@dataclass
class RawData:
    ways: dict[int, RawWay] = field(default_factory=dict)
    crossings: set[int] = field(default_factory=set)
    stations: list[Station] = field(default_factory=list)
    # way ID -> [(route type, relation name, display name)]; the display name is the
    # name of the relation's `route_master` when it has a named one, which drops the
    # direction that route relations often carry ("JR米坂線（上り）" -> "JR米坂線").
    routes: dict[int, list[tuple[str, str, str]]] = field(default_factory=dict)
    # way ID -> IDs of the named route relations it is a member of
    route_relations: dict[int, set[int]] = field(default_factory=dict)
    # Outlines (or lines) of `railway=turntable|traverser` ways, as (lon, lat) points.
    turntables: list[list[tuple[float, float]]] = field(default_factory=list)
    osm_timestamp: str = ""
    missing_locations: int = 0


def _keep_way(
    tags: osmium.osm.TagList, way_id: int, extra_ways: Collection[int]
) -> bool:
    # Abolished track is kept only so that the build report can list it.
    plain = dict(tags)
    return (
        way_id in extra_ways or classify_way(plain) is not None or is_abolished(plain)
    )


def _keep_relation(tags: osmium.osm.TagList) -> bool:
    return tags.get("type") == "route" and tags.get("route") in ROUTE_TYPES


def _keep_route_master(tags: osmium.osm.TagList) -> bool:
    return (
        tags.get("type") == "route_master"
        and tags.get("route_master") in ROUTE_TYPES
        and bool(tags.get("name"))
    )


def _keep_area_relation(tags: osmium.osm.TagList) -> bool:
    return tags.get("type") == "multipolygon" and is_anchor_area(tags)


def _iso(value: datetime) -> str:
    return value.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def filter_railways(
    source: Path, target: Path, extra_ways: Collection[int] = ()
) -> str:
    """Pass 1: write the railway subset of `source` with its referenced nodes.

    Returns the replication timestamp from the file header, or "" when it has none.
    """
    processor = osmium.FileProcessor(str(source)).with_filter(
        osmium.filter.KeyFilter(*FILTER_KEYS)
    )
    timestamp = processor.header.get("osmosis_replication_timestamp", "")
    # remove_tags=False keeps the tags of referenced nodes: railway=railway_crossing
    # lives on nodes that are only referenced by the railway ways.
    writer = osmium.BackReferenceWriter(
        str(target), ref_src=str(source), overwrite=True, remove_tags=False
    )
    try:
        for obj in processor:
            if obj.is_node():
                keep = is_station(obj.tags)
            elif obj.is_way():
                keep = (
                    _keep_way(obj.tags, obj.id, extra_ways)
                    or (obj.is_closed() and is_anchor_area(obj.tags))
                    or is_turntable(obj.tags)
                )
            else:
                keep = (
                    _keep_relation(obj.tags)
                    or _keep_route_master(obj.tags)
                    or _keep_area_relation(obj.tags)
                )
            if keep:
                writer.add(obj)
    finally:
        writer.close()
    return timestamp


@dataclass
class _AreaRelation:
    """A multipolygon relation that names a station, with its member ways by role."""

    id: int
    tags: dict[str, str]
    members: list[tuple[int, str]]


def _read_relations(subset: Path) -> tuple[dict[int, _AreaRelation], dict[int, str]]:
    """Relations come after ways in a file, so pass 2 reads the subset's relations first:
    the station areas, to know which ways it must keep the geometry of, and the
    `route_master` name of each route relation (the first by name when several group it),
    since a route_master can come before or after its routes."""
    found: dict[int, _AreaRelation] = {}
    masters: dict[int, str] = {}
    for obj in osmium.FileProcessor(str(subset), osmium.osm.RELATION):
        if _keep_area_relation(obj.tags):
            members = [(m.ref, m.role) for m in obj.members if m.type == "w"]
            found[obj.id] = _AreaRelation(obj.id, dict(obj.tags), members)
        elif _keep_route_master(obj.tags):
            name = obj.tags["name"]
            for member in obj.members:
                if member.type == "r" and (
                    member.ref not in masters or name < masters[member.ref]
                ):
                    masters[member.ref] = name
    return found, masters


def _anchor(
    osm_id: int, osm_type: str, tags: dict[str, str], outers: list, inners: list
) -> Station | None:
    point = polygon_centroid(outers, inners)
    if point is None:
        return None
    # is_anchor_area holds, so a non-station is a named landuse=railway area.
    landuse = not is_station(tags)
    return Station(
        osm_id, tags["name"], point[0], point[1], osm_type=osm_type, landuse=landuse
    )


def _rings(
    parts: list[list[tuple[int, float, float]]],
) -> list[list[tuple[float, float]]]:
    """Join ways that share end nodes into closed rings; parts that close no ring are
    dropped."""
    pending = [part for part in parts if len(part) >= 2]
    rings: list[list[tuple[float, float]]] = []
    while pending:
        ring = list(pending.pop())
        while ring[0][0] != ring[-1][0]:
            for index, part in enumerate(pending):
                if part[-1][0] == ring[-1][0]:
                    part = part[::-1]
                if part[0][0] == ring[-1][0]:
                    ring.extend(part[1:])
                    del pending[index]
                    break
            else:
                break
        if ring[0][0] == ring[-1][0] and len(ring) >= 4:
            rings.append([(lon, lat) for _, lon, lat in ring])
    return rings


def read_railways(subset: Path, extra_ways: Collection[int] = ()) -> RawData:
    """Pass 2: build ways with coordinates, crossings, stations and route names."""
    data = RawData()
    newest: datetime | None = None
    area_relations, masters = _read_relations(subset)
    member_ways = {
        way for relation in area_relations.values() for way, _ in relation.members
    }
    member_geometry: dict[int, list[tuple[int, float, float]]] = {}
    for obj in osmium.FileProcessor(str(subset)).with_locations():
        stamp = obj.timestamp
        if (
            stamp is not None
            and stamp.timestamp() > 0
            and (newest is None or stamp > newest)
        ):
            newest = stamp
        if obj.is_node():
            if is_crossing(obj.tags):
                data.crossings.add(obj.id)
            if is_station(obj.tags) and obj.location.valid():
                data.stations.append(
                    Station(
                        obj.id, obj.tags["name"], obj.location.lon, obj.location.lat
                    )
                )
        elif obj.is_way():
            anchor_way = obj.is_closed() and is_anchor_area(obj.tags)
            if anchor_way or obj.id in member_ways:
                geometry = [
                    (n.ref, n.location.lon, n.location.lat)
                    for n in obj.nodes
                    if n.location.valid()
                ]
                if obj.id in member_ways:
                    member_geometry[obj.id] = geometry
                if anchor_way:
                    station = _anchor(
                        obj.id, "way", dict(obj.tags), _rings([geometry]), []
                    )
                    if station is not None:
                        data.stations.append(station)
            if is_turntable(obj.tags):
                outline = [
                    (n.location.lon, n.location.lat)
                    for n in obj.nodes
                    if n.location.valid()
                ]
                if len(outline) >= 2:
                    data.turntables.append(outline)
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
                    data.routes.setdefault(member.ref, []).append(
                        (obj.tags["route"], name, masters.get(obj.id, name))
                    )
                    data.route_relations.setdefault(member.ref, set()).add(obj.id)
    for relation in area_relations.values():
        outers = [
            member_geometry[w]
            for w, role in relation.members
            if w in member_geometry and role != "inner"
        ]
        inners = [
            member_geometry[w]
            for w, role in relation.members
            if w in member_geometry and role == "inner"
        ]
        station = _anchor(
            relation.id, "relation", relation.tags, _rings(outers), _rings(inners)
        )
        if station is not None:
            data.stations.append(station)
    data.osm_timestamp = _iso(newest) if newest else "1970-01-01T00:00:00Z"
    return data


def extract(
    source: Path, extra_ways: Collection[int] = (), workdir: Path | None = None
) -> RawData:
    """Run both passes; the replication timestamp wins over the newest object."""
    with tempfile.TemporaryDirectory(dir=workdir) as tmp:
        subset = Path(tmp) / "railways.osm.pbf"
        header_timestamp = filter_railways(source, subset, extra_ways)
        data = read_railways(subset, extra_ways)
    if header_timestamp:
        data.osm_timestamp = _iso(datetime.fromisoformat(header_timestamp))
    return data
