import pytest

from railnet_pipeline.model import FLAG_FREIGHT_ONLY, KINDS, NO_NAME, Graph
from railnet_pipeline.rules import Rules, compute_networks

RAIL = KINDS.index("rail")


def make_graph(blocks, links, names=("A", "B")):
    """blocks: (gauge mask, name index or None, length, flags)."""
    graph = Graph(gauges=["1067", "1435"], powers=["unknown"], kinds=list(KINDS), names=list(names))
    for mask, name, length, flags in blocks:
        graph.block_gauges.append(mask)
        graph.block_power.append(1)
        graph.block_name.append(NO_NAME if name is None else name)
        graph.block_length.append(length)
        graph.block_kind.append(RAIL)
        graph.block_status.append(0)
        graph.block_flags.append(flags)
    graph.links = links
    return graph


def partition(result):
    return sorted(sorted(n.blocks) for n in result.networks)


def test_modes():
    # 0: 1067, 1: dual, 2: 1435, 3: 1067 linked only to the dual block
    graph = make_graph([(1, 0, 10, 0), (3, None, 5, 0), (2, 1, 20, 0), (1, None, 1, 0)], [(0, 1), (1, 2), (1, 3)])
    per = compute_networks(graph, Rules())
    assert partition(per) == [[0, 1, 3], [1, 2]]
    assert per.primary[1] == per.primary[0] and per.secondary[1] == per.primary[2]
    assert per.secondary[0] == -1
    assert partition(compute_networks(graph, Rules(gaugeMode="dual"))) == [[0, 1, 2, 3]]
    assert partition(compute_networks(graph, Rules(gaugeMode="any"))) == [[0, 1, 2, 3]]


def test_dual_needs_a_common_gauge_but_any_does_not():
    graph = make_graph([(1, 0, 1, 0), (2, 1, 1, 0)], [(0, 1)])
    assert partition(compute_networks(graph, Rules(gaugeMode="dual"))) == [[0], [1]]
    assert partition(compute_networks(graph, Rules(gaugeMode="any"))) == [[0, 1]]


def test_disabled_blocks_break_paths():
    graph = make_graph([(1, 0, 1, 0), (1, None, 1, FLAG_FREIGHT_ONLY), (1, 1, 1, 0)], [(0, 1), (1, 2)])
    result = compute_networks(graph, Rules(includeFreight=False))
    assert result.primary == [0, -1, 1]
    assert partition(result) == [[0], [2]]


def test_lengths_and_representative_name():
    graph = make_graph([(1, 0, 10, 0), (1, 1, 30, 0), (1, 0, 25, 0)], [(0, 1), (1, 2)])
    (network,) = compute_networks(graph).networks
    assert network.length == pytest.approx(65)
    assert graph.names[network.name] == "A"  # 35 m of A beats 30 m of B


def test_dual_gauge_length_counts_in_both_networks():
    graph = make_graph([(3, None, 7, 0)], [])
    result = compute_networks(graph)
    assert [n.length for n in result.networks] == [7, 7]
    assert result.networks[0].name == NO_NAME


def test_rules_from_mapping():
    assert Rules.from_mapping({"gaugeMode": "dual", "includeTram": False}) == Rules("dual", includeTram=False)
    with pytest.raises(ValueError):
        Rules.from_mapping({"gaugeMode": "loose"})
    with pytest.raises(ValueError):
        Rules.from_mapping({"includeTrams": True})
    with pytest.raises(ValueError):
        Rules.from_mapping({"includeTram": "no"})
