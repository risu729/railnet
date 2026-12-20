import osmium
import pytest
from conftest import MINI, OVERRIDES, rail, write_osm

from railnet_pipeline.extract import Station, extract, filter_railways
from railnet_pipeline.geo import polygon_centroid
from railnet_pipeline.graph import build_graph
from railnet_pipeline.graphbin import encode_graph
from railnet_pipeline.overrides import load_overrides


def test_pbf_with_replication_header(mini, tmp_path):
    """A PBF input gives the same graph, and its replication timestamp wins."""
    header = osmium.io.Header()
    header.set("osmosis_replication_timestamp", "2026-12-09T01:02:03Z")
    pbf = tmp_path / "mini.osm.pbf"
    writer = osmium.SimpleWriter(str(pbf), header=header)
    try:
        for obj in osmium.FileProcessor(str(MINI)):
            writer.add(obj)
    finally:
        writer.close()
    overrides = load_overrides(OVERRIDES)
    build = build_graph(extract(pbf, set(overrides.ways)), overrides)
    assert build.osm_timestamp == "2026-12-09T01:02:03Z"
    assert encode_graph(build.graph) == encode_graph(mini.graph)


def test_stations_crossings_and_routes(mini):
    overrides = load_overrides(OVERRIDES)
    raw = extract(MINI, set(overrides.ways))
    assert raw.crossings == {32}
    assert {s.name for s in raw.stations} == {
        "青森",
        "新青森",
        "新函館北斗",
        "函館",
        "臨港",
        "先端",
    }
    assert raw.routes[110] == [
        ("train", "北海道新幹線", "北海道新幹線"),
        ("railway", "海峡線", "海峡線"),
    ]
    assert 701 not in raw.ways and 702 not in raw.ways and 703 not in raw.ways


def _square(lon: float, lat: float, first_id: int) -> dict:
    """Four nodes of a 0.01 degree square with its south-west corner at (lon, lat)."""
    corners = [
        (lon, lat),
        (lon + 0.01, lat),
        (lon + 0.01, lat + 0.01),
        (lon, lat + 0.01),
    ]
    return {first_id + i: corner for i, corner in enumerate(corners)}


def _anchor_areas(tmp_path):
    """A rail way, and areas that do or do not name a station."""
    nodes = {1: (140.0, 40.0), 2: (140.1, 40.0)}
    for first in (10, 20, 30, 40, 50, 60):
        nodes |= _square(140.0 + (first // 10) * 0.02, 40.0, first)
    ways = {
        1: ([1, 2], rail()),
        11: ([10, 11, 12, 13, 10], {"landuse": "railway", "name": "北港"}),
        21: ([20, 21, 22, 23, 20], {"railway": "station", "name": "埠頭"}),
        # The two halves of a multipolygon station, untagged themselves.
        31: ([30, 31, 32], {}),
        32: ([32, 33, 30], {}),
        41: ([40, 41, 42, 43, 40], {"landuse": "railway"}),  # no name
        51: ([50, 51, 52, 53, 50], {"landuse": "residential", "name": "住宅"}),
        61: (
            [60, 61, 62, 63],
            {"landuse": "railway", "name": "開いた線"},
        ),  # not closed
    }
    relations = {
        71: (
            [("w", 31, "outer"), ("w", 32, "outer")],
            {"type": "multipolygon", "railway": "halt", "name": "港"},
        )
    }
    return write_osm(tmp_path / "areas.osm.pbf", nodes, ways, relations)


def test_station_areas_become_anchors_only(tmp_path):
    """Named station and landuse=railway areas give a centroid in `stations`; they never
    become track, and other areas stay out of the pass 1 subset."""
    source = _anchor_areas(tmp_path)
    raw = extract(source)
    assert list(raw.ways) == [1]
    assert sorted(raw.stations, key=lambda s: s.id) == [
        Station(
            11,
            "北港",
            pytest.approx(140.025),
            pytest.approx(40.005),
            osm_type="way",
            landuse=True,
        ),
        Station(
            21, "埠頭", pytest.approx(140.045), pytest.approx(40.005), osm_type="way"
        ),
        Station(
            71, "港", pytest.approx(140.065), pytest.approx(40.005), osm_type="relation"
        ),
    ]
    subset = tmp_path / "subset.osm.pbf"
    filter_railways(source, subset)
    kept = {
        (o.type_str(), o.id)
        for o in osmium.FileProcessor(str(subset))
        if not o.is_node()
    }
    assert kept == {("w", 1), ("w", 11), ("w", 21), ("w", 31), ("w", 32), ("r", 71)}


def test_polygon_centroid():
    square = [(0.0, 0.0), (2.0, 0.0), (2.0, 2.0), (0.0, 2.0), (0.0, 0.0)]
    assert polygon_centroid([square]) == pytest.approx((1.0, 1.0))
    # Orientation does not matter, and a hole in the east half moves the centroid west.
    hole = [(1.5, 0.5), (1.5, 1.5), (1.9, 1.5), (1.9, 0.5), (1.5, 0.5)]
    lon, lat = polygon_centroid([square[::-1]], [hole])
    assert lon < 1.0 and lat == pytest.approx(1.0)
    # A ring without area falls back to the mean vertex.
    assert polygon_centroid([[(0.0, 0.0), (2.0, 0.0), (0.0, 0.0)]]) == pytest.approx(
        (2 / 3, 0.0)
    )
    assert polygon_centroid([]) is None
