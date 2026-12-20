import json
import struct

import pytest
from conftest import EXPECTED_GRAPH

from railnet_pipeline.graphbin import (
    decode_graph,
    encode_graph,
    graph_meta,
    read_graph_dir,
)
from railnet_pipeline.model import Graph


def test_round_trip(mini):
    meta = graph_meta(mini.graph, "test", mini.osm_timestamp)
    data = encode_graph(mini.graph)
    graph = decode_graph(meta, data)
    original = mini.graph
    assert (
        graph.gauges == original.gauges
        and graph.kinds == original.kinds
        and graph.names == original.names
    )
    assert graph.block_gauges == original.block_gauges
    assert graph.block_name == original.block_name
    assert graph.block_kind == original.block_kind
    assert graph.block_status == original.block_status
    assert graph.block_flags == original.block_flags
    assert graph.powers == original.powers and graph.block_power == original.block_power
    assert graph.links == original.links
    assert graph.block_length == pytest.approx(original.block_length, rel=1e-6)
    assert graph.block_bbox == original.block_bbox


def test_layout(mini):
    data = encode_graph(mini.graph)
    n, m = mini.graph.nblocks, len(mini.graph.links)
    assert data[:4] == b"SNRG"
    assert struct.unpack_from("<III", data, 4) == (3, n, m)
    padding = -3 * n % 4
    assert len(data) == 16 + 32 * n + 3 * n + padding + 8 * m
    assert (16 + 35 * n + padding) % 4 == 0
    links_at = 16 + 35 * n + padding
    assert struct.unpack_from("<II", data, links_at) == mini.graph.links[0]
    assert struct.unpack_from("<I", data, 16)[0] == mini.graph.block_gauges[0]
    assert struct.unpack_from("<I", data, 16 + 4 * n)[0] == mini.graph.block_power[0]
    assert struct.unpack_from("<4f", data, 16 + 16 * n) == mini.graph.block_bbox[0]


def test_bbox_covers_the_block(mini):
    for block, (west, south, east, north) in enumerate(mini.graph.block_bbox):
        points = [p for s in mini.segments if s.block == block for p in s.coords]
        assert points
        assert west <= east and south <= north
        assert min(lon for lon, _ in points) == pytest.approx(west, abs=1e-5)
        assert max(lat for _, lat in points) == pytest.approx(north, abs=1e-5)


@pytest.mark.parametrize("nblocks", [0, 1, 2, 3, 4, 5])
def test_padding(nblocks):
    graph = Graph(gauges=["1067"], powers=["none"], kinds=["rail"], names=[])
    for _ in range(nblocks):
        graph.block_gauges.append(1)
        graph.block_power.append(1)
        graph.block_name.append(0xFFFFFFFF)
        graph.block_length.append(1.5)
        graph.block_bbox.append((139.5, 35.5, 139.75, 35.75))
        graph.block_kind.append(0)
        graph.block_status.append(1)
        graph.block_flags.append(7)
    graph.links = [(0, nblocks - 1)] if nblocks > 1 else []
    meta = graph_meta(graph, "x", "2026-01-01T00:00:00Z")
    decoded = decode_graph(meta, encode_graph(graph))
    assert decoded.block_flags == graph.block_flags and decoded.links == graph.links


def test_rejects_bad_input(mini):
    meta = graph_meta(mini.graph, "test", mini.osm_timestamp)
    data = encode_graph(mini.graph)
    with pytest.raises(ValueError):
        decode_graph(meta, b"XXXX" + data[4:])
    with pytest.raises(ValueError):
        decode_graph(meta, data[:-1])
    with pytest.raises(ValueError):
        decode_graph({**meta, "nblocks": meta["nblocks"] + 1}, data)


def test_committed_fixture_graph_is_current(mini, tmp_path):
    """tests/fixtures/expected-graph is what the web app's reader is checked against.

    Regenerate it with `mise run //pipeline:fixture` when the pipeline changes.
    """
    from railnet_pipeline.build import BuildPaths, write_outputs

    build_id = write_outputs(mini, BuildPaths(tmp_path / "dist", tmp_path / "work"))
    produced = tmp_path / "dist" / "graph" / build_id
    for name in ("graph.meta.json", "graph.bin"):
        assert (produced / name).read_bytes() == (EXPECTED_GRAPH / name).read_bytes(), (
            name
        )
    meta, graph = read_graph_dir(EXPECTED_GRAPH)
    assert meta["build_id"] == build_id
    assert (
        json.loads((EXPECTED_GRAPH / "graph.meta.json").read_text(encoding="utf-8"))[
            "nblocks"
        ]
        == graph.nblocks
    )
