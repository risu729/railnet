"""Isolated track: pieces that reach no route relation and no working usage."""

import pytest
from conftest import block_of_way, build_osm, rail

from railnet_pipeline.model import FLAG_ISOLATED
from railnet_pipeline.report import build_report, report_markdown
from railnet_pipeline.rules import Rules, compute_networks

LAT = 40.0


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


def test_report_lists_isolated_pieces(tmp_path):
    report = build_report(_pieces(tmp_path, usage="main"), "b", [], None)
    assert report["isolated"]["count"] == 1
    assert report["isolated"]["items"][0]["name"] == "展示線"
    assert "## Isolated track (hidden by default)" in report_markdown(report)
