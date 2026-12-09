import osmium
from conftest import MINI, OVERRIDES

from railnet_pipeline.extract import extract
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
    assert {s.name for s in raw.stations} == {"青森", "新青森", "新函館北斗", "函館", "臨港", "先端"}
    assert raw.routes[110] == [("train", "北海道新幹線"), ("railway", "海峡線")]
    assert 701 not in raw.ways and 702 not in raw.ways and 703 not in raw.ways
