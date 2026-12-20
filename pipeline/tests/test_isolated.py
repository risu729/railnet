"""Isolated track: everything that is not part of a working line (docs/connectivity.md#孤立した線路)."""

import pytest
from conftest import block_of_way, build_osm, rail

from railnet_pipeline.model import FLAG_ISOLATED
from railnet_pipeline.report import build_report, report_markdown
from railnet_pipeline.rules import Rules, compute_networks

LAT = 40.0


def _pieces(tmp_path, relations=None, **extra_tags):
    """Way 11 alone (a display track), and ways 21 and 22 joined at node 4."""
    nodes = {
        1: (140.0, LAT),
        2: (140.001, LAT),
        3: (140.1, LAT),
        4: (140.101, LAT),
        5: (140.102, LAT),
    }
    ways = {
        11: ([1, 2], rail(usage="", name="展示線")),
        21: ([3, 4], rail(usage="", service="yard")),
        22: ([4, 5], rail(**extra_tags)),
    }
    return build_osm(tmp_path / "a.osm.pbf", nodes, ways, relations=relations)


def flagged(build, way: int) -> bool:
    return bool(build.graph.block_flags[block_of_way(build, way)] & FLAG_ISOLATED)


def route(relation: int, name: str, *ways: int) -> dict:
    return {
        relation: (
            [("w", w, "") for w in ways],
            {"type": "route", "route": "railway", "name": name},
        )
    }


@pytest.mark.parametrize("usage", ["main", "branch"])
def test_track_reached_by_a_main_usage_is_not_isolated(tmp_path, usage):
    build = _pieces(tmp_path, usage=usage)
    assert flagged(build, 11)
    assert not flagged(build, 21) and not flagged(build, 22)
    assert [(p.name, p.way) for p in build.isolated] == [("展示線", 11)]
    assert build.isolated[0].km == pytest.approx(0.085, abs=0.001)


def test_a_yard_with_a_main_usage_is_not_a_line_of_its_own(tmp_path):
    build = _pieces(tmp_path, usage="branch", service="yard")
    assert flagged(build, 21) and flagged(build, 22)


@pytest.mark.parametrize("usage", ["industrial", "freight", "military"])
def test_a_private_railway_that_joins_nothing_is_not_isolated(tmp_path, usage):
    build = _pieces(tmp_path, usage=usage)
    assert not flagged(build, 21) and not flagged(build, 22)


@pytest.mark.parametrize("service", ["yard", "spur", "siding"])
def test_private_service_track_alone_that_joins_nothing_is_isolated(tmp_path, service):
    # A depot whose tracks meet only at an unmapped traverser, tagged usage=industrial.
    build = _pieces(tmp_path, usage="industrial", service=service)
    assert flagged(build, 21) and flagged(build, 22)


def test_private_service_track_with_a_switch_is_not_isolated(tmp_path):
    # A works whose track OSM tags as sidings throughout: ways 21, 22 and 23 meet at node 4.
    nodes = {
        3: (140.1, LAT),
        4: (140.101, LAT),
        5: (140.102, LAT),
        6: (140.102, LAT + 0.001),
    }
    spur = {"usage": "industrial", "service": "spur"}
    ways = {
        21: ([3, 4], rail(**spur)),
        22: ([4, 5], rail(**spur)),
        23: ([4, 6], rail(**spur)),
    }
    build = build_osm(tmp_path / "a.osm.pbf", nodes, ways)
    assert not any(flagged(build, w) for w in (21, 22, 23))


def test_private_service_track_through_a_switch_is_not_isolated(tmp_path):
    # The usual OSM shape: way 21 runs through node 4, where way 22 leaves it.
    nodes = {
        3: (140.1, LAT),
        4: (140.101, LAT),
        5: (140.102, LAT),
        6: (140.102, LAT + 0.001),
    }
    spur = {"usage": "industrial", "service": "spur"}
    ways = {21: ([3, 4, 5], rail(**spur)), 22: ([4, 6], rail(**spur))}
    build = build_osm(tmp_path / "a.osm.pbf", nodes, ways)
    assert not flagged(build, 21) and not flagged(build, 22)


def test_named_private_service_track_that_joins_nothing_is_not_isolated(tmp_path):
    build = _pieces(
        tmp_path, usage="industrial", service="spur", name="アンテナ移動用線路"
    )
    assert not flagged(build, 21) and not flagged(build, 22)


def test_a_private_siding_of_another_gauge_on_a_line_is_isolated(tmp_path):
    build = _line(
        tmp_path,
        rail(gauge="1435", usage="industrial", service="spur"),
        relations=route(90, "A線", 1, 2, 4),
    )
    assert flagged(build, 3) and not flagged(build, 2)


def test_track_that_reaches_only_a_tourist_usage_is_isolated(tmp_path):
    build = _pieces(tmp_path, usage="tourism")
    assert flagged(build, 21) and flagged(build, 22)


def test_track_in_a_route_relation_is_not_isolated(tmp_path):
    relations = {
        9: ([("w", 22, "")], {"type": "route", "route": "train", "name": "観光列車"})
    }
    build = _pieces(tmp_path, relations=relations, usage="")
    assert flagged(build, 11) and not flagged(build, 21)


def test_track_without_routes_or_usage_is_isolated_and_hidden_by_default(tmp_path):
    build = _pieces(tmp_path, usage="tourism")
    assert flagged(build, 11) and flagged(build, 21) and flagged(build, 22)
    hidden = compute_networks(build.graph)
    assert all(hidden.primary[block_of_way(build, w)] == -1 for w in (11, 21, 22))
    shown = compute_networks(build.graph, Rules(includeIsolated=True))
    assert len(shown.networks) == 2


def _line(
    tmp_path, stub: dict[str, str], line: dict[str, str] | None = None, relations=None
):
    """The line A: ways 1 and 2 (1067 mm, 2 km), and way 3, a short stub joined at node 3."""
    nodes = {
        1: (140.0, LAT),
        2: (140.01, LAT),
        3: (140.02, LAT),
        4: (140.0201, LAT),
        9: (141.0, LAT),
        10: (141.0002, LAT),
    }
    ways = {
        1: ([1, 2], rail(**(line or {}))),
        2: ([2, 3], rail(**(line or {}))),
        3: ([3, 4], stub),
        # A rest of line A far away, cut off from the rest.
        4: ([9, 10], rail()),
    }
    relations = relations if relations is not None else route(90, "A線", 1, 2, 3, 4)
    return build_osm(tmp_path / "b.osm.pbf", nodes, ways, relations=relations)


def test_a_piece_of_a_line_left_elsewhere_is_isolated(tmp_path):
    build = _line(tmp_path, rail())
    assert not flagged(build, 1) and not flagged(build, 3)
    assert flagged(build, 4)


def test_a_stub_of_another_gauge_is_isolated(tmp_path):
    build = _line(tmp_path, rail(gauge="1435"))
    assert flagged(build, 3) and not flagged(build, 2)


def test_a_dual_gauge_part_of_the_line_is_not_isolated(tmp_path):
    build = _line(tmp_path, rail(gauge="1067;1435"))
    assert not flagged(build, 3)


def test_an_unnamed_dual_gauge_stub_is_isolated(tmp_path):
    build = _line(
        tmp_path,
        rail(gauge="1067;1435", usage="", service="siding"),
        relations=route(90, "A線", 1, 2, 4),
    )
    assert flagged(build, 3) and not flagged(build, 2)


def test_active_track_reached_only_through_a_suspended_section_is_isolated(tmp_path):
    suspended = {"railway": "disused", "gauge": "1067", "usage": "main"}
    nodes = {1: (139.9, LAT), 2: (140.01, LAT), 3: (140.02, LAT), 4: (140.0201, LAT)}
    ways = {
        1: ([1, 2], rail()),
        2: ([2, 3], suspended),
        3: ([3, 4], rail(service="siding")),
    }
    build = build_osm(
        tmp_path / "c.osm.pbf", nodes, ways, relations=route(90, "A線", 1, 2, 3)
    )
    assert not flagged(build, 1)
    # The suspended section is part of the line, so the 休止区間 switch shows it.
    assert not flagged(build, 2)
    assert flagged(build, 3)


def test_report_lists_isolated_pieces(tmp_path):
    report = build_report(_pieces(tmp_path, usage="main"), "b", [], None)
    assert report["isolated"]["count"] == 1
    assert report["isolated"]["items"][0]["name"] == "展示線"
    assert "## Isolated track (hidden by default)" in report_markdown(report)


def test_two_lines_whose_relations_share_a_name_are_both_working(tmp_path):
    nodes = {1: (140.0, LAT), 2: (140.05, LAT), 3: (141.0, LAT), 4: (141.01, LAT)}
    ways = {1: ([1, 2], rail()), 2: ([3, 4], rail())}
    relations = {**route(90, "本線", 1), **route(91, "本線", 2)}
    build = build_osm(tmp_path / "d.osm.pbf", nodes, ways, relations=relations)
    assert not flagged(build, 1) and not flagged(build, 2)


def test_suspended_track_joined_to_a_line_is_not_isolated(tmp_path):
    nodes = {1: (140.0, LAT), 2: (140.05, LAT), 3: (140.06, LAT)}
    ways = {
        1: ([1, 2], rail()),
        2: ([2, 3], {"railway": "disused", "gauge": "1067", "name": "休止線"}),
    }
    build = build_osm(
        tmp_path / "e.osm.pbf", nodes, ways, relations=route(90, "A線", 1)
    )
    assert not flagged(build, 2)


def test_a_mistagged_way_inside_a_line_hides_only_itself(tmp_path):
    nodes = {1: (140.0, LAT), 2: (140.05, LAT), 3: (140.051, LAT), 4: (140.07, LAT)}
    ways = {1: ([1, 2], rail()), 2: ([2, 3], rail(gauge="1435")), 3: ([3, 4], rail())}
    build = build_osm(
        tmp_path / "f.osm.pbf", nodes, ways, relations=route(90, "A線", 1, 2, 3)
    )
    assert not flagged(build, 1) and not flagged(build, 3)
    assert flagged(build, 2)


def test_private_service_track_that_meets_only_on_a_traverser_is_isolated(tmp_path):
    # Three depot tracks end on a mapped traverser: the join there is no switch.
    centre = (140.0, LAT)
    r = 0.0001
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
    }
    siding = {"usage": "industrial", "service": "siding"}
    ways = {
        5: ([1, 2, 3, 4, 1], {"railway": "traverser"}),
        101: ([11, 12], rail(**siding)),
        102: ([21, 22], rail(**siding)),
        103: ([31, 32], rail(**siding)),
    }
    build = build_osm(tmp_path / "a.osm.pbf", nodes, ways)
    assert {j.reason for j in build.auto_joins} == {"turntable"}
    assert all(flagged(build, w) for w in (101, 102, 103))


def _alone(tmp_path, **tags):
    """Way 11 alone, joining nothing, and a working line (way 21) elsewhere."""
    nodes = {1: (140.0, LAT), 2: (140.001, LAT), 3: (140.1, LAT), 4: (140.101, LAT)}
    ways = {11: ([1, 2], tags), 21: ([3, 4], rail())}
    return build_osm(tmp_path / "a.osm.pbf", nodes, ways)


@pytest.mark.parametrize(
    "tags",
    [
        {"railway": "rail", "usage": "tourism", "name": "SLスチーム号線路"},
        {"railway": "rail", "railway:preserved": "yes", "name": "三笠トロッコ鉄道"},
        {"railway": "preserved", "name": "保存鉄道"},
        {"railway": "funicular", "name": "高尾登山電鉄"},
        {"railway": "funicular"},
    ],
)
def test_a_named_heritage_line_or_a_funicular_is_a_line_of_its_own(tmp_path, tags):
    assert not flagged(_alone(tmp_path, **tags), 11)


@pytest.mark.parametrize(
    "tags",
    [
        # A museum's unnamed display track, and named heritage track or a funicular that is service track.
        {"railway": "rail", "railway:preserved": "yes"},
        {"railway": "rail", "usage": "tourism"},
        {"railway": "rail", "usage": "tourism", "name": "展示線", "service": "yard"},
        {"railway": "funicular", "service": "siding"},
    ],
)
def test_unnamed_or_service_heritage_track_stays_isolated(tmp_path, tags):
    assert flagged(_alone(tmp_path, **tags), 11)


def test_a_funicular_never_joins_the_rail_line_it_meets(tmp_path):
    # A valley station where OSM lets the funicular share a node with a 1067 mm terminus.
    nodes = {1: (140.0, LAT), 2: (140.001, LAT), 3: (140.002, LAT)}
    ways = {
        11: ([1, 2], rail()),
        12: ([2, 3], {"railway": "funicular", "gauge": "1067", "name": "ケーブル"}),
    }
    build = build_osm(tmp_path / "a.osm.pbf", nodes, ways)
    rail_block, cable = block_of_way(build, 11), block_of_way(build, 12)
    assert build.graph.gauge_keys(cable) == ["funicular"]
    networks = compute_networks(build.graph, Rules())
    assert networks.primary[rail_block] != networks.primary[cable]


def test_a_yard_of_one_gauge_off_a_dual_gauge_spur_of_the_line_is_not_isolated(
    tmp_path,
):
    """Line A has a three-rail spur (way 3) in its route relation; a 1435 mm yard (way 5) leaves
    the spur. The spur carries 1435 mm, so the yard is part of the line (and of the small
    1435 mm network of the spur: docs/connectivity.md, 分かっている限界)."""
    nodes = {
        1: (140.0, LAT),
        2: (140.01, LAT),
        3: (140.02, LAT),
        4: (140.0201, LAT),
        5: (140.0202, LAT),
    }
    ways = {
        1: ([1, 2], rail()),
        2: ([2, 3], rail()),
        3: ([3, 4], rail(gauge="1067;1435", usage="", service="spur")),
        5: ([4, 5], rail(gauge="1435", usage="", service="yard")),
    }
    build = build_osm(
        tmp_path / "d.osm.pbf", nodes, ways, relations=route(90, "A線", 1, 2, 3)
    )
    assert not flagged(build, 3) and not flagged(build, 5)


def test_dual_gauge_yard_between_lines_of_two_gauges_is_not_isolated(tmp_path):
    """A 1067 mm line A and a 1435 mm line B meet at a dual-gauge yard track (way 5, no route
    relation), and a 1435 mm siding (way 6) hangs off the yard. Each gauge of the yard is
    carried by a line it joins, so the yard and the siding are part of the lines."""
    nodes = {
        1: (140.0, LAT),
        2: (140.01, LAT),
        3: (140.0, LAT + 0.01),
        4: (140.01, LAT + 0.0001),
        5: (140.0101, LAT + 0.0002),
        7: (140.01, LAT + 0.00005),
    }
    ways = {
        1: ([1, 2], rail()),
        2: ([3, 4], rail(gauge="1435")),
        5: ([2, 7, 4], rail(gauge="1067;1435", usage="", service="yard")),
        6: ([7, 5], rail(gauge="1435", usage="", service="siding")),
    }
    relations = {**route(90, "A線", 1), **route(91, "B線", 2)}
    build = build_osm(tmp_path / "e.osm.pbf", nodes, ways, relations=relations)
    assert not any(flagged(build, w) for w in (1, 2, 5, 6))


def test_track_in_a_route_relation_is_not_made_part_of_a_line_through_another_gauge(
    tmp_path,
):
    """Way 5 (1435 mm) is in the route relation of the 1067 mm line A but shares no gauge with
    it; it leaves A's three-rail spur (way 3). Rule 4 is only for track without a route relation."""
    nodes = {
        1: (140.0, LAT),
        2: (140.01, LAT),
        3: (140.02, LAT),
        4: (140.0201, LAT),
        5: (140.0202, LAT),
    }
    ways = {
        1: ([1, 2], rail()),
        2: ([2, 3], rail()),
        3: ([3, 4], rail(gauge="1067;1435", usage="", service="spur")),
        5: ([4, 5], rail(gauge="1435", usage="", service="yard")),
    }
    build = build_osm(
        tmp_path / "f.osm.pbf", nodes, ways, relations=route(90, "A線", 1, 2, 3, 5)
    )
    assert not flagged(build, 3) and flagged(build, 5)
