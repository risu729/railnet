"""Shared nodes where ways on different levels pass through are crossings
(docs/connectivity.md#セグメント)."""

import pytest
from conftest import block_of_way, build_osm, rail

LAT = 40.0
NODES = {
    1: (140.0, LAT),
    2: (140.001, LAT),
    3: (140.002, LAT),
    4: (140.001, LAT - 0.001),
    5: (140.001, LAT + 0.001),
}


def _cross(tmp_path, upper: dict[str, str], lower: dict[str, str] | None = None):
    """Way 1 passes west to east through node 2, way 2 south to north."""
    ways = {1: ([1, 2, 3], rail(**(lower or {}))), 2: ([4, 2, 5], rail(**upper))}
    return build_osm(tmp_path / "a.osm.pbf", NODES, ways)


def _joined(build) -> bool:
    a, b = block_of_way(build, 1), block_of_way(build, 2)
    return a == b or (min(a, b), max(a, b)) in build.graph.links


@pytest.mark.parametrize(
    ("upper", "lower"),
    [
        ({"bridge": "yes", "layer": "1"}, None),
        ({"tunnel": "yes", "layer": "-1"}, None),
        ({"bridge": "yes", "layer": "1"}, {"tunnel": "yes", "layer": "-1"}),
    ],
)
def test_ways_on_different_levels_that_pass_through_do_not_join(tmp_path, upper, lower):
    build = _cross(tmp_path, upper, lower)
    assert not _joined(build)
    assert build.grade_separated_nodes == [2]
    assert build.untagged_shared_nodes == []
    # Each way stays one continuous block.
    assert len({s.block for s in build.segments if s.way == 1}) == 1


def test_ways_on_one_level_that_pass_through_still_join(tmp_path):
    build = _cross(tmp_path, {"bridge": "yes"})
    assert _joined(build)
    assert build.grade_separated_nodes == []
    assert build.untagged_shared_nodes == [2]


@pytest.mark.parametrize(
    ("upper", "lower"),
    [
        ({"tunnel": "yes", "layer": "-2"}, {"tunnel": "yes", "layer": "-4"}),
        ({"bridge": "yes", "layer": "2"}, {"bridge": "yes", "layer": "1"}),
        ({"layer": "1"}, {"layer": "-1"}),
    ],
)
def test_ways_that_differ_only_in_layer_still_join(tmp_path, upper, lower):
    """Both in tunnels, both on bridges, or neither: at subway junctions the `layer` tags
    of the tracks often differ although they join."""
    build = _cross(tmp_path, upper, lower)
    assert _joined(build)
    assert build.grade_separated_nodes == []


def test_a_line_that_continues_off_a_bridge_still_joins(tmp_path):
    """Way 1 ends on a bridge at node 2 and way 2 goes on at ground level."""
    ways = {1: ([1, 2], rail(bridge="yes", layer="1")), 2: ([2, 3], rail())}
    build = build_osm(tmp_path / "a.osm.pbf", NODES, ways)
    assert _joined(build)
    assert build.grade_separated_nodes == []


def test_a_way_that_ends_where_a_way_on_another_level_passes_through_still_joins(
    tmp_path,
):
    """Way 2 passes node 2 on a bridge, where ways 1 and 3 end at ground level: a switch
    whose ways were tagged with different levels, as often at the ends of subway
    sidings, so it stays a join."""
    ways = {
        1: ([1, 2], rail()),
        3: ([2, 3], rail()),
        2: ([4, 2, 5], rail(bridge="yes", layer="1")),
    }
    build = build_osm(tmp_path / "a.osm.pbf", NODES, ways)
    assert build.grade_separated_nodes == []
    assert _joined(build)


def test_a_force_split_where_ways_on_different_levels_pass_through_is_reported(
    tmp_path,
):
    ways = {1: ([1, 2, 3], rail()), 2: ([4, 2, 5], rail(bridge="yes", layer="1"))}
    overrides = [
        {"node": 2, "force_split": True, "source": "https://example.com/diagram"}
    ]
    build = build_osm(tmp_path / "a.osm.pbf", NODES, ways, overrides=overrides)
    assert build.override_problems == [
        "force_split 2: every way passes through and they are on different levels, so the node is already a crossing"
    ]
    assert not _joined(build)


def test_a_force_split_on_one_level_is_not_reported(tmp_path):
    ways = {1: ([1, 2, 3], rail()), 2: ([4, 2, 5], rail())}
    overrides = [
        {"node": 2, "force_split": True, "source": "https://example.com/diagram"}
    ]
    assert (
        build_osm(
            tmp_path / "a.osm.pbf", NODES, ways, overrides=overrides
        ).override_problems
        == []
    )


def test_a_way_that_ends_where_ways_on_other_levels_cross_still_joins(tmp_path):
    """Ways 1 and 2 cross at node 2 on different levels, and way 3 ends there at ground
    level: a switch on way 1 under the viaduct, so the node stays a join."""
    nodes = {**NODES, 6: (140.002, LAT - 0.0003)}
    ways = {
        1: ([1, 2, 3], rail()),
        2: ([4, 2, 5], rail(bridge="viaduct", layer="1")),
        3: ([2, 6], rail(service="siding")),
    }
    build = build_osm(tmp_path / "a.osm.pbf", nodes, ways)
    assert build.grade_separated_nodes == []
    assert block_of_way(build, 3) == block_of_way(build, 1) or _linked(build, 1, 3)


def test_no_automatic_join_next_to_a_grade_separated_node(tmp_path):
    """A dangling end 1.1 m from way 1 and about 4 m from node 2, where way 2 passes
    over way 1, is not snapped, as next to a crossing."""
    nodes = {**NODES, 6: (140.00104, LAT + 0.00001), 7: (140.0011, LAT + 0.001)}
    ways = {
        1: ([1, 2, 3], rail()),
        2: ([4, 2, 5], rail(bridge="yes", layer="1")),
        3: ([6, 7], rail()),
    }
    build = build_osm(tmp_path / "a.osm.pbf", nodes, ways)
    assert build.grade_separated_nodes == [2]
    assert build.auto_joins == []
    ways[2] = ([4, 2, 5], rail())
    assert [
        join.way for join in build_osm(tmp_path / "b.osm.pbf", nodes, ways).auto_joins
    ] == [3]


@pytest.mark.parametrize(
    ("upper", "lower"),
    [
        ({"tunnel": "building_passage", "layer": "-1"}, None),
        ({"bridge": "yes", "layer": "+1"}, {"layer": "1"}),
    ],
)
def test_ground_level_tunnels_and_equal_layers_are_one_level(tmp_path, upper, lower):
    build = _cross(tmp_path, upper, lower)
    assert build.grade_separated_nodes == []


def _linked(build, a: int, b: int) -> bool:
    x, y = block_of_way(build, a), block_of_way(build, b)
    return (min(x, y), max(x, y)) in build.graph.links
