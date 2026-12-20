"""Joins, crossings, force_split, near misses and gauges on small hand-written OSM files."""

import pytest
from conftest import block_of_way, build_osm, rail

from railnet_pipeline.graph import NEAR_MISS_M
from railnet_pipeline.model import (
    FLAG_FREIGHT_ONLY,
    FLAG_LINEAR_MOTOR,
    MAX_GAUGES,
    MAX_POWERS,
)

LAT = 40.0
C = 100  # the node where the lines meet or cross
CROSSING = {"railway": "railway_crossing"}


def linked(build, a: int, b: int) -> bool:
    return (
        tuple(sorted((block_of_way(build, a), block_of_way(build, b))))
        in build.graph.links
    )


def cross_nodes(center_tags: dict[str, str] | None = None) -> dict:
    """A cross: node C at the centre, 1 (west), 2 (east), 3 (south), 4 (north)."""
    return {
        C: (140.0, LAT, center_tags or {}),
        1: (139.99, LAT),
        2: (140.01, LAT),
        3: (140.0, LAT - 0.01),
        4: (140.0, LAT + 0.01),
    }


def test_shared_end_joins(tmp_path):
    build = build_osm(
        tmp_path / "a.osm.pbf",
        cross_nodes(),
        {11: ([1, C], rail()), 12: ([C, 2], rail())},
    )
    assert block_of_way(build, 11) == block_of_way(build, 12)


def test_force_split_cuts_an_end_to_end_join(tmp_path):
    split = [{"node": C, "force_split": True, "source": "https://example.com/x"}]
    build = build_osm(
        tmp_path / "a.osm.pbf",
        cross_nodes(),
        {11: ([1, C], rail()), 12: ([C, 2], rail())},
        split,
    )
    assert block_of_way(build, 11) != block_of_way(build, 12)
    assert build.graph.links == []
    assert build.override_problems == []


def test_force_split_keeps_a_through_way_unless_listed(tmp_path):
    ways = {11: ([1, C, 2], rail()), 12: ([3, C], rail())}
    split = {"node": C, "force_split": True, "source": "https://example.com/x"}
    kept = build_osm(tmp_path / "a.osm.pbf", cross_nodes(), ways, [split])
    assert len({s.block for s in kept.segments if s.way == 11}) == 1
    assert block_of_way(kept, 12) != block_of_way(kept, 11)
    assert kept.graph.links == []
    cut = build_osm(
        tmp_path / "b.osm.pbf", cross_nodes(), ways, [{**split, "split_ways": [11]}]
    )
    assert len({s.block for s in cut.segments if s.way == 11}) == 2
    assert cut.graph.links == []
    assert cut.override_problems == []


def test_force_split_can_cut_a_way_that_no_other_way_reaches(tmp_path):
    split = [
        {
            "node": C,
            "force_split": True,
            "split_ways": [11],
            "source": "https://example.com/x",
        }
    ]
    build = build_osm(
        tmp_path / "a.osm.pbf", cross_nodes(), {11: ([1, C, 2], rail())}, split
    )
    assert len({s.block for s in build.segments if s.way == 11}) == 2


def test_force_split_at_a_crossing_does_not_pair_straight_arms(tmp_path):
    split = [{"node": C, "force_split": True, "source": "https://example.com/x"}]
    ways = {11: ([1, C], rail()), 12: ([C, 2], rail())}
    crossing = build_osm(tmp_path / "a.osm.pbf", cross_nodes(CROSSING), ways)
    assert block_of_way(crossing, 11) == block_of_way(crossing, 12)
    both = build_osm(tmp_path / "b.osm.pbf", cross_nodes(CROSSING), ways, split)
    assert block_of_way(both, 11) != block_of_way(both, 12)


def test_two_through_ways_at_a_crossing(tmp_path):
    ways = {11: ([1, C, 2], rail()), 12: ([3, C, 4], rail())}
    build = build_osm(tmp_path / "a.osm.pbf", cross_nodes(CROSSING), ways)
    assert block_of_way(build, 11) != block_of_way(build, 12)
    assert build.graph.links == []
    assert build.unpaired_crossing_ends == []
    assert build.untagged_shared_nodes == []


def test_crossing_with_both_lines_split(tmp_path):
    ways = {
        11: ([1, C], rail()),
        12: ([C, 2], rail()),
        13: ([3, C], rail()),
        14: ([C, 4], rail()),
    }
    build = build_osm(tmp_path / "a.osm.pbf", cross_nodes(CROSSING), ways)
    assert block_of_way(build, 11) == block_of_way(build, 12)
    assert block_of_way(build, 13) == block_of_way(build, 14)
    assert block_of_way(build, 11) != block_of_way(build, 13)
    assert build.graph.links == []
    assert build.unpaired_crossing_ends == []


def test_crossing_bearing_is_measured_along_the_arm(tmp_path):
    """The last edge before the crossing bends by about 50 degrees, but 15 m along the
    arm the line runs straight on."""
    nodes = cross_nodes(CROSSING) | {5: (139.99998, LAT + 0.00002)}
    ways = {
        11: ([1, 5, C], rail()),
        12: ([C, 2], rail()),
        13: ([3, C, 4], {"railway": "tram", "gauge": "1067"}),
    }
    build = build_osm(tmp_path / "a.osm.pbf", nodes, ways)
    assert block_of_way(build, 11) == block_of_way(build, 12)
    assert block_of_way(build, 13) != block_of_way(build, 11)


def test_unpaired_crossing_end_is_reported(tmp_path):
    ways = {11: ([1, C], rail()), 13: ([3, C, 4], rail())}
    build = build_osm(tmp_path / "a.osm.pbf", cross_nodes(CROSSING), ways)
    assert build.unpaired_crossing_ends == [(C, 11)]
    assert build.graph.links == []


def test_closed_way(tmp_path):
    nodes = {
        1: (140.0, LAT),
        2: (140.01, LAT),
        3: (140.01, LAT + 0.01),
        4: (140.02, LAT),
    }
    loop = build_osm(tmp_path / "a.osm.pbf", nodes, {11: ([1, 2, 3, 1], rail())})
    assert (
        len(loop.segments) == 1 and loop.graph.nblocks == 1 and loop.graph.links == []
    )
    assert loop.near_misses == []
    branched = build_osm(
        tmp_path / "b.osm.pbf",
        nodes,
        {11: ([1, 2, 3, 1], rail()), 12: ([2, 4], rail(service="siding"))},
    )
    assert len({s.block for s in branched.segments if s.way == 11}) == 1
    assert linked(branched, 11, 12)


def test_near_miss_measures_distance_to_edges(tmp_path):
    """Way 12 ends about 2 m north of the middle of an edge of way 11, far from its nodes."""
    nodes = {
        1: (139.99, LAT),
        2: (140.01, LAT),
        3: (140.0, LAT + 0.01),
        4: (140.0, LAT + 0.00002),
    }
    build = build_osm(
        tmp_path / "a.osm.pbf", nodes, {11: ([1, 2], rail()), 12: ([3, 4], rail())}
    )
    assert [(m.node, m.way, m.other_way) for m in build.near_misses] == [(4, 12, 11)]
    assert build.near_misses[0].distance == pytest.approx(2.22, abs=0.05)
    assert build.near_misses[0].distance <= NEAR_MISS_M


def test_near_miss_skips_ways_that_already_join(tmp_path):
    """A 3 m stub from way 11 ends near way 11 itself: it is connected, not a near miss."""
    nodes = {
        1: (139.99, LAT),
        2: (140.0, LAT),
        3: (140.01, LAT),
        4: (140.0, LAT + 0.00003),
    }
    build = build_osm(
        tmp_path / "a.osm.pbf", nodes, {11: ([1, 2, 3], rail()), 12: ([2, 4], rail())}
    )
    assert build.near_misses == []


def test_gauge_is_not_inferred_from_rubber_tyred_or_monorail_track(tmp_path):
    nodes = {1: (140.0, LAT), 2: (140.01, LAT), 3: (140.02, LAT), 4: (140.03, LAT)}
    ways = {
        11: ([1, 2], {"railway": "subway", "rubber_tyres": "yes"}),
        12: ([2, 3], {"railway": "subway"}),
        13: ([3, 4], {"railway": "monorail"}),
    }
    build = build_osm(tmp_path / "a.osm.pbf", nodes, ways)
    assert build.graph.gauge_keys(block_of_way(build, 12)) == ["unknown"]
    steel = build_osm(
        tmp_path / "b.osm.pbf", nodes, {**ways, 14: ([4, 1], rail("1435"))}
    )
    assert steel.graph.gauge_keys(block_of_way(steel, 12)) == ["unknown"]
    assert [s.gauge_source for s in steel.segments if s.way == 12] == ["unknown"]


def test_gauge_is_inferred_through_a_run_of_untagged_rail(tmp_path):
    nodes = {1: (140.0, LAT), 2: (140.01, LAT), 3: (140.02, LAT), 4: (140.03, LAT)}
    ways = {
        11: ([1, 2], rail("1372")),
        12: ([2, 3], rail(None)),
        13: ([3, 4], rail(None)),
    }
    build = build_osm(tmp_path / "a.osm.pbf", nodes, ways)
    assert build.graph.gauge_keys(block_of_way(build, 13)) == ["1372"]


def test_more_gauge_keys_than_the_bitmask_holds(tmp_path):
    nodes, ways = {}, {}
    for i in range(40):
        nodes[2 * i + 1] = (140.0, LAT + i * 0.001)
        nodes[2 * i + 2] = (140.01 + (0.001 if i < 5 else 0), LAT + i * 0.001)
        ways[1000 + i] = ([2 * i + 1, 2 * i + 2], rail(str(600 + i)))
    ways[2000] = ([1, 3], {"railway": "monorail"})
    build = build_osm(tmp_path / "a.osm.pbf", nodes, ways)
    assert len(build.graph.gauges) == MAX_GAUGES
    assert build.graph.gauges[-2:] == ["monorail", "unknown"]
    folded = [o for o in build.odd_gauges if o.reason == "folded"]
    # 40 numeric keys, 30 bits for them: the ten rarest by length are folded.
    assert len(folded) == 10
    assert {o.value for o in folded} == {str(600 + i) for i in range(30, 40)}
    assert build.graph.gauge_keys(block_of_way(build, 1039)) == ["unknown"]


def test_more_power_keys_than_the_bitmask_holds(tmp_path):
    nodes, ways = {}, {}
    for i in range(40):
        nodes[2 * i + 1] = (140.0, LAT + i * 0.001)
        nodes[2 * i + 2] = (140.01 + i * 0.0001, LAT + i * 0.001)
        ways[1000 + i] = (
            [2 * i + 1, 2 * i + 2],
            rail(electrified="contact_line", voltage=str(100 + 10 * i)),
        )
    nodes[100], nodes[101] = (141.0, LAT), (141.01, LAT)
    ways[2000] = ([100, 101], rail(electrified="no"))
    build = build_osm(tmp_path / "a.osm.pbf", nodes, ways)
    assert len(build.graph.powers) == MAX_POWERS
    assert build.graph.powers[-2:] == ["none", "unknown"]
    folded = [o for o in build.odd_powers if o.reason == "folded"]
    # 40 systems and "none", 30 bits for the systems: the ten shortest are folded.
    assert {o.value for o in folded} == {
        f"dc:{100 + 10 * i}:contact_line" for i in range(10)
    }
    assert build.graph.power_keys(block_of_way(build, 1000)) == ["unknown"]
    assert build.graph.power_keys(block_of_way(build, 1039)) == ["dc:490:contact_line"]


def test_linear_motor_overrides(tmp_path):
    nodes = {i: (140.0 + i * 0.01, LAT) for i in range(1, 6)}
    named = rail("1435", name="リニア線")
    ways = {
        11: ([1, 2], named),
        12: ([2, 3], named),
        13: ([3, 4], rail("1435")),
        14: ([4, 5], rail("1435")),
    }
    source = "https://example.com/x"
    entries = [{"name": "リニア線", "linear_motor": True, "source": source}]
    # A way that has the name but is not part of the line can be cleared.
    build = build_osm(
        tmp_path / "a.osm.pbf",
        nodes,
        ways,
        [*entries, {"way": 12, "linear_motor": False, "source": source}],
    )
    flags = build.graph.block_flags
    assert flags[block_of_way(build, 11)] & FLAG_LINEAR_MOTOR
    assert not flags[block_of_way(build, 12)] & FLAG_LINEAR_MOTOR
    assert build.override_problems == []
    # Setting what the name entry already gives changes nothing; a way in no passenger
    # route (inferred) can be set either way.
    build = build_osm(
        tmp_path / "b.osm.pbf",
        nodes,
        ways,
        [
            *entries,
            {"way": 11, "linear_motor": True, "source": source},
            {"way": 14, "linear_motor": True, "source": source},
        ],
    )
    assert build.override_problems == [
        "way 11: linear_motor is already true without the override"
    ]
    assert build.graph.block_flags[block_of_way(build, 14)] & FLAG_LINEAR_MOTOR


def test_freight_only_override(tmp_path):
    nodes = {1: (140.0, LAT), 2: (140.01, LAT), 3: (140.02, LAT)}
    ways = {11: ([1, 2], rail(usage="main")), 12: ([2, 3], rail(usage="freight"))}
    overrides = [
        {"way": 11, "freight_only": True, "source": "https://example.com/x"},
        {"way": 12, "freight_only": False, "source": "https://example.com/y"},
    ]
    build = build_osm(tmp_path / "a.osm.pbf", nodes, ways, overrides)
    assert build.graph.block_flags[block_of_way(build, 11)] == FLAG_FREIGHT_ONLY
    assert build.graph.block_flags[block_of_way(build, 12)] == 0
    assert build.override_problems == []


def test_unused_overrides_are_reported(tmp_path):
    nodes = cross_nodes() | {5: (140.05, LAT)}
    ways = {
        11: ([1, C, 2], rail(usage="freight")),
        12: ([3, C], rail()),
        13: ([4, 5], {"railway": "abandoned"}),
    }
    source = "https://example.com/x"
    overrides = [
        {"way": 99, "gauge": "1067", "source": source},
        {"way": 13, "gauge": "1067", "source": source},
        {"way": 12, "gauge": "1067", "source": source},
        {"way": 12, "status": "active", "source": source},
        {"way": 11, "freight_only": True, "source": source},
        {"nodes": [1, 98], "force_join": True, "source": source},
        {"node": 97, "force_split": True, "source": source},
        {"node": 5, "force_split": True, "source": source},
        {"node": C, "force_split": True, "split_ways": [12], "source": source},
    ]
    build = build_osm(tmp_path / "a.osm.pbf", nodes, ways, overrides)
    assert build.override_problems == [
        "way 99: not in the extract",
        "way 11: freight_only is already true without the override",
        "way 12: status already active in OSM",
        "way 12: gauge already 1067 in OSM",
        "way 13: not included track; an override adds it only with `status`",
        "force_join 1 98: nodes [98] are not on included track",
        "force_split 5: not on included track",
        "force_split 97: not on included track",
        f"force_split {C}: way 12 in split_ways does not pass through the node",
    ]


def test_label_override_names_unnamed_track(tmp_path):
    source = "https://www.openstreetmap.org/way/64591805"
    nodes = {1: (140.0, 40.0), 2: (140.001, 40.0), 3: (140.1, 40.0), 4: (140.101, 40.0)}
    ways = {11: ([1, 2], rail(usage="industrial")), 12: ([3, 4], rail(name="臨港線"))}
    build = build_osm(
        tmp_path / "a.osm.pbf",
        nodes,
        ways,
        [
            {"way": 11, "label": "製鉄所構内線", "source": source},
            {"way": 12, "label": "別名", "source": source},
        ],
    )
    assert build.graph.name_of(block_of_way(build, 11)) == "製鉄所構内線"
    # A way that has a name keeps it, and the label is a problem in the report.
    assert build.graph.name_of(block_of_way(build, 12)) == "臨港線"
    assert build.override_problems == [
        "way 12: label is set but the way already has a name"
    ]


def test_label_on_a_way_named_by_a_route_relation_is_a_problem(tmp_path):
    source = "https://www.openstreetmap.org/way/64591805"
    nodes = {1: (140.0, 40.0), 2: (140.001, 40.0)}
    relations = {
        9: ([("w", 11, "")], {"type": "route", "route": "railway", "name": "A線"})
    }
    build = build_osm(
        tmp_path / "a.osm.pbf",
        nodes,
        {11: ([1, 2], rail())},
        [{"way": 11, "label": "構内線", "source": source}],
        relations=relations,
    )
    assert build.graph.name_of(block_of_way(build, 11)) == "A線"
    assert build.override_problems == [
        "way 11: label is set but a route=railway relation names the way"
    ]


def test_label_beats_a_service_relation_name(tmp_path):
    source = "https://www.openstreetmap.org/way/64591805"
    nodes = {1: (140.0, 40.0), 2: (140.001, 40.0)}
    relations = {
        9: (
            [("w", 11, "")],
            {"type": "route", "route": "train", "name": "A線 (甲 => 乙)"},
        )
    }
    build = build_osm(
        tmp_path / "a.osm.pbf",
        nodes,
        {11: ([1, 2], rail())},
        [{"way": 11, "label": "A線", "source": source}],
        relations=relations,
    )
    assert build.graph.name_of(block_of_way(build, 11)) == "A線"
    assert {s.name for s in build.segments} == {"A線"}
    assert build.override_problems == []


def test_names_prefer_route_master_and_way_name_over_service_relations(tmp_path):
    # West to east, 11 to 13 form one block: 11 (10 km) is only in two directional
    # service relations grouped by a route_master; 12 (1 km) has its own name and is in
    # the same relations; 13 (0.1 km) is a named siding in no relation. 14, a block of
    # its own by its gauge, is in a directional route=railway relation grouped by a
    # route_master.
    nodes = {
        1: (140.0, 40.0),
        2: (140.117, 40.0),
        3: (140.129, 40.0),
        4: (140.13, 40.0),
        5: (140.2, 40.0),
    }
    ways = {
        11: ([1, 2], rail()),
        12: ([2, 3], rail(name="甲本線")),
        13: ([3, 4], rail(name="構内線")),
        14: ([4, 5], rail(gauge="1435")),
    }
    relations = {
        21: (
            [("w", 11, ""), ("w", 12, "")],
            {"type": "route", "route": "train", "name": "甲線（上り）"},
        ),
        22: (
            [("w", 11, ""), ("w", 12, "")],
            {"type": "route", "route": "train", "name": "甲線（下り）"},
        ),
        23: (
            [("w", 14, "")],
            {"type": "route", "route": "railway", "name": "乙線（上り）"},
        ),
        31: (
            [("r", 21, ""), ("r", 22, "")],
            {"type": "route_master", "route_master": "train", "name": "甲線"},
        ),
        32: (
            [("r", 23, "")],
            {"type": "route_master", "route_master": "railway", "name": "乙線"},
        ),
        # A route_master of another mode is not read.
        33: (
            [("r", 21, "")],
            {"type": "route_master", "route_master": "bus", "name": "甲バス"},
        ),
    }
    build = build_osm(tmp_path / "a.osm.pbf", nodes, ways, relations=relations)
    by_way = {s.way: s for s in build.segments}
    assert by_way[11].name == "甲線"  # route_master name, not 甲線（上り）
    assert by_way[12].name == "甲本線"  # the way's own name beats the service relations
    assert by_way[13].name == "構内線"
    assert by_way[14].name == "乙線"  # route_master of a route=railway relation
    # The expected checks still see the relation names themselves.
    assert by_way[11].names == {"甲線（上り）", "甲線（下り）"}
    assert by_way[12].names == {"甲線（上り）", "甲線（下り）", "甲本線"}
    # Each segment names itself first, so the ways named by their own `name` (1.1 km)
    # do not name the block over the 10 km named by its relations.
    block = block_of_way(build, 11)
    assert block_of_way(build, 13) == block
    assert build.graph.name_of(block) == "甲線"
