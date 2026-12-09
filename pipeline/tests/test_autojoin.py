"""Automatic joins (turntables, dangling ends close to other track) and isolated track."""

import pytest
from conftest import block_of_way, build_osm, rail

from railnet_pipeline.graph import SNAP_M
from railnet_pipeline.model import FLAG_ISOLATED
from railnet_pipeline.report import build_report, report_markdown
from railnet_pipeline.rules import Rules, compute_networks

LAT = 40.0
# Way 11 runs east-west; way 12 comes from the north and stops short of its middle.
MAIN = {1: (139.99, LAT), 2: (140.01, LAT), 3: (140.0, LAT + 0.01)}


def linked(build, a: int, b: int) -> bool:
    """The two ways are in one block, or in blocks that meet."""
    pair = tuple(sorted((block_of_way(build, a), block_of_way(build, b))))
    return pair[0] == pair[1] or pair in build.graph.links


def stub(gap_deg: float) -> dict:
    return {**MAIN, 4: (140.0, LAT + gap_deg)}


def test_a_dangling_end_close_to_an_edge_joins_it(tmp_path):
    """About 1.7 m short of the middle of way 11, away from its nodes: a node is added there."""
    build = build_osm(tmp_path / "a.osm.pbf", stub(0.000015), {11: ([1, 2], rail()), 12: ([3, 4], rail())})
    assert linked(build, 11, 12)
    assert [(j.node, j.way, j.other_way, j.reason) for j in build.auto_joins] == [(4, 12, 11, "near")]
    assert build.auto_joins[0].distance == pytest.approx(1.67, abs=0.05)
    assert build.near_misses == []
    # Way 11 is cut at the new node, and keeps its length.
    assert sorted(round(s.length) for s in build.segments if s.way == 11) == [852, 852]


def test_a_dangling_end_close_to_a_node_joins_that_node(tmp_path):
    nodes = {**stub(0.000015), 5: (140.0, LAT)}
    build = build_osm(tmp_path / "a.osm.pbf", nodes, {11: ([1, 5, 2], rail()), 12: ([3, 4], rail())})
    assert linked(build, 11, 12)
    # Joined at node 5 (named 4 after the join): no node is added to way 11.
    assert all(node > 0 for s in build.segments for node in (s.start, s.end))
    assert len([s for s in build.segments if s.way == 11]) == 2


@pytest.mark.parametrize(
    ("gap", "tags11", "tags12"),
    [
        (0.00002, {}, {}),  # 2.2 m: too far
        (0.000015, {"layer": "1", "bridge": "yes"}, {}),  # a bridge over the end
        (0.000015, {"tunnel": "yes", "layer": "-1"}, {}),
        (0.000015, {"gauge": "1435"}, {}),  # tagged gauges that do not fit
    ],
)
def test_ends_that_do_not_join(tmp_path, gap, tags11, tags12):
    ways = {11: ([1, 2], {**rail(), **tags11}), 12: ([3, 4], {**rail(), **tags12})}
    build = build_osm(tmp_path / "a.osm.pbf", stub(gap), ways)
    assert not linked(build, 11, 12)
    assert build.auto_joins == []
    assert [(m.way, m.other_way) for m in build.near_misses] == [(12, 11)]


def test_snap_distance_is_below_parallel_track_spacing():
    assert SNAP_M < 3.0


def test_turntable_joins_the_tracks_that_end_on_it(tmp_path):
    """Three roundhouse tracks end on the rim of a turntable (about 20 m across); a fourth
    ends 10 m away."""
    centre = (140.0, LAT)
    r = 0.0001  # about 11 m north-south, 8.5 m east-west
    nodes = {
        1: (centre[0] - r, centre[1]),
        2: (centre[0], centre[1] + r),
        3: (centre[0] + r, centre[1]),
        4: (centre[0], centre[1] - r),
        11: (centre[0] - 0.001, centre[1]),
        12: (centre[0] - r * 0.95, centre[1]),
        21: (centre[0], centre[1] + 0.001),
        22: (centre[0], centre[1] + r),
        31: (centre[0] + 0.001, centre[1]),
        32: (centre[0] + r * 1.02, centre[1]),
        41: (centre[0], centre[1] - 0.001),
        42: (centre[0], centre[1] - r - 0.0001),
    }
    ways = {
        5: ([1, 2, 3, 4, 1], {"railway": "turntable"}),
        101: ([11, 12], rail()),
        102: ([21, 22], rail()),
        103: ([31, 32], rail()),
        104: ([41, 42], rail()),
    }
    build = build_osm(tmp_path / "a.osm.pbf", nodes, ways)
    assert linked(build, 101, 102) and linked(build, 101, 103) and linked(build, 102, 103)
    assert not any(linked(build, w, 104) for w in (101, 102, 103))
    assert {(j.way, j.reason) for j in build.auto_joins} == {(102, "turntable"), (103, "turntable")}


def _pieces(tmp_path, relations=None, **extra_tags):
    """Way 11 alone (a display track), and ways 21 and 22 joined at node 4."""
    nodes = {1: (140.0, LAT), 2: (140.001, LAT), 3: (140.1, LAT), 4: (140.101, LAT), 5: (140.102, LAT)}
    ways = {
        11: ([1, 2], rail(usage="", name="展示線")),
        21: ([3, 4], rail(usage="", service="yard")),
        22: ([4, 5], rail(**extra_tags)),
    }
    return build_osm(tmp_path / "a.osm.pbf", nodes, ways, relations=relations)


def flagged(build, way: int) -> bool:
    return bool(build.graph.block_flags[block_of_way(build, way)] & FLAG_ISOLATED)


@pytest.mark.parametrize("usage", ["main", "branch", "industrial", "freight", "military"])
def test_track_reached_by_a_working_usage_is_not_isolated(tmp_path, usage):
    build = _pieces(tmp_path, usage=usage)
    assert flagged(build, 11)
    assert not flagged(build, 21) and not flagged(build, 22)
    assert [(p.name, p.way) for p in build.isolated] == [("展示線", 11)]
    assert build.isolated[0].km == pytest.approx(0.085, abs=0.001)


def test_track_in_a_route_relation_is_not_isolated(tmp_path):
    relations = {9: ([("w", 22, "")], {"type": "route", "route": "train", "name": "観光列車"})}
    build = _pieces(tmp_path, relations=relations, usage="")
    assert flagged(build, 11) and not flagged(build, 21)


def test_track_without_routes_or_usage_is_isolated_and_hidden_by_default(tmp_path):
    build = _pieces(tmp_path, usage="tourism")
    assert flagged(build, 11) and flagged(build, 21) and flagged(build, 22)
    hidden = compute_networks(build.graph)
    assert all(hidden.primary[block_of_way(build, w)] == -1 for w in (11, 21, 22))
    shown = compute_networks(build.graph, Rules(includeIsolated=True))
    assert len(shown.networks) == 2


def test_report_lists_automatic_joins_and_isolated_pieces(tmp_path):
    build = build_osm(
        tmp_path / "a.osm.pbf", stub(0.000015), {11: ([1, 2], rail(usage="")), 12: ([3, 4], rail(usage=""))}
    )
    report = build_report(build, "b", [], None)
    assert report["auto_joins"]["near"] == 1 and report["auto_joins"]["turntable"] == 0
    assert report["isolated"]["count"] == 1 and report["isolated"]["items"][0]["way"] in (11, 12)
    text = report_markdown(report)
    assert "## Way ends joined automatically" in text and "## Isolated track (hidden by default)" in text
