"""The synthetic fixture tests/fixtures/mini.osm against docs/connectivity.md."""

import pytest
from conftest import block_of_way

from railnet_pipeline.model import FLAG_FREIGHT_ONLY, FLAG_SIDING, FLAG_TOW_ONLY, STATUS_SUSPENDED
from railnet_pipeline.rules import Rules, compute_networks

SEIKAN_WAYS = (101, 120, 102, 110, 103, 130)


def linked(build, a: int, b: int) -> bool:
    return tuple(sorted((a, b))) in build.graph.links


def seikan_networks(build, rules: Rules) -> set[int]:
    result = compute_networks(build.graph, rules)
    return {net for way in SEIKAN_WAYS for net in result.networks_of(block_of_way(build, way))}


@pytest.mark.parametrize(
    ("rules", "count"),
    [
        (Rules(), 2),
        (Rules(includeFreight=False), 3),
        (Rules(gaugeMode="dual"), 1),
        (Rules(gaugeMode="any"), 1),
    ],
)
def test_seikan(mini, rules, count):
    assert len(seikan_networks(mini, rules)) == count


def test_seikan_blocks(mini):
    graph = mini.graph
    dual = block_of_way(mini, 110)
    assert graph.gauge_keys(dual) == ["1067", "1435"]
    freight = block_of_way(mini, 120)
    assert graph.block_flags[freight] == FLAG_FREIGHT_ONLY
    # The dual-gauge block is in two networks per gauge: primary 1067, secondary 1435.
    result = compute_networks(graph, Rules())
    assert result.primary[dual] == result.primary[block_of_way(mini, 101)]
    assert result.secondary[dual] == result.primary[block_of_way(mini, 102)]
    assert result.primary[block_of_way(mini, 102)] == result.primary[block_of_way(mini, 103)]
    # Without freight, Hokkaido's conventional line still reaches the tunnel's 1067 side.
    no_freight = compute_networks(graph, Rules(includeFreight=False))
    assert no_freight.primary[dual] == no_freight.primary[block_of_way(mini, 130)]
    assert no_freight.primary[freight] == -1


def test_diamond_crossing_does_not_connect(mini):
    rail = block_of_way(mini, 301)
    assert block_of_way(mini, 302) == rail  # the rail line continues straight through
    tram = block_of_way(mini, 303)
    assert not linked(mini, rail, tram)
    result = compute_networks(mini.graph, Rules(gaugeMode="any"))
    assert result.primary[rail] != result.primary[tram]


def test_siding_connection(mini):
    main = block_of_way(mini, 130)
    siding, spur = block_of_way(mini, 140), block_of_way(mini, 141)
    assert mini.graph.block_flags[siding] == FLAG_SIDING
    assert mini.graph.block_flags[spur] == FLAG_SIDING
    assert linked(mini, main, siding) and linked(mini, main, spur)
    harbour = block_of_way(mini, 142)
    assert compute_networks(mini.graph).primary[harbour] == compute_networks(mini.graph).primary[main]
    without = compute_networks(mini.graph, Rules(includeSidings=False))
    assert without.primary[harbour] != without.primary[main]
    assert without.primary[siding] == -1


def test_suspended_section(mini):
    suspended = block_of_way(mini, 150)
    assert mini.graph.block_status[suspended] == STATUS_SUSPENDED
    main, tip = block_of_way(mini, 132), block_of_way(mini, 151)
    default = compute_networks(mini.graph)
    assert default.primary[suspended] == -1
    assert default.primary[tip] != default.primary[main]
    included = compute_networks(mini.graph, Rules(includeSuspended=True))
    assert included.primary[tip] == included.primary[main]


def test_status_override(mini):
    overridden = block_of_way(mini, 152)
    assert mini.graph.block_status[overridden] == STATUS_SUSPENDED
    assert overridden != block_of_way(mini, 150)  # same attributes, but not connected


def test_tram(mini):
    tram = block_of_way(mini, 303)
    assert mini.graph.kinds[mini.graph.block_kind[tram]] == "tram"
    assert compute_networks(mini.graph).primary[tram] >= 0
    assert compute_networks(mini.graph, Rules(includeTram=False)).primary[tram] == -1


def test_pseudo_gauges(mini):
    assert mini.graph.gauge_keys(block_of_way(mini, 401)) == ["monorail"]
    assert mini.graph.gauge_keys(block_of_way(mini, 402)) == ["agt"]
    assert mini.graph.gauge_keys(block_of_way(mini, 403)) == ["unknown"]
    assert mini.graph.gauges == ["1067", "1435", "monorail", "agt", "unknown"]


def test_gauge_inferred_from_neighbours(mini):
    inferred = [s for s in mini.segments if s.way == 131]
    assert [s.gauge_source for s in inferred] == ["inferred"]
    assert inferred[0].attrs.gauges == {"1067"}
    assert block_of_way(mini, 131) == block_of_way(mini, 130) == block_of_way(mini, 132)
    unknown = [s for s in mini.segments if s.way == 403]
    assert [s.gauge_source for s in unknown] == ["unknown"]


def test_force_join(mini):
    assert block_of_way(mini, 601) == block_of_way(mini, 602)


def test_tow_only(mini):
    connector = block_of_way(mini, 502)
    assert mini.graph.block_flags[connector] == FLAG_TOW_ONLY
    left, right = block_of_way(mini, 501), block_of_way(mini, 503)
    assert compute_networks(mini.graph).primary[left] == compute_networks(mini.graph).primary[right]
    without = compute_networks(mini.graph, Rules(includeTowOnly=False))
    assert without.primary[left] != without.primary[right]


def test_near_miss_reported(mini):
    # 62 and 63 are joined by the override; 66 and 67 are not.
    assert [({m.way, m.other_way}, m.node) for m in mini.near_misses] in ([({603, 604}, 66)], [({603, 604}, 67)])
    assert mini.near_misses[0].distance == pytest.approx(2.53, abs=0.05)


def test_excluded_ways(mini):
    ways = {s.way for s in mini.segments}
    assert not ways & {701, 702, 703}


def test_block_names(mini):
    graph = mini.graph
    assert graph.name_of(block_of_way(mini, 110)) == "海峡線"  # line relation beats service
    assert graph.name_of(block_of_way(mini, 102)) == "北海道新幹線"
    assert graph.name_of(block_of_way(mini, 130)) == "函館本線"
    assert graph.name_of(block_of_way(mini, 140)) is None
    assert graph.name_of(block_of_way(mini, 142)) == "臨港線"  # way name


def test_blocks_are_maximal_and_links_distinct(mini):
    graph = mini.graph
    assert all(a < b for a, b in graph.links)
    assert len(set(graph.links)) == len(graph.links)
    for a, b in graph.links:
        same = (
            graph.block_gauges[a] == graph.block_gauges[b]
            and graph.block_kind[a] == graph.block_kind[b]
            and graph.block_status[a] == graph.block_status[b]
            and graph.block_flags[a] == graph.block_flags[b]
        )
        assert not same, f"linked blocks {a} and {b} have one attribute tuple"
