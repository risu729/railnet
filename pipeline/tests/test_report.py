from senro_pipeline.model import KINDS, NO_NAME, Graph
from senro_pipeline.report import UNNAMED, DiffLimits, diff_networks, network_lengths


def graph(lengths_km, names=("東北本線",)):
    g = Graph(gauges=["1067"], kinds=list(KINDS), names=list(names))
    for name, km in lengths_km:
        g.block_gauges.append(1)
        g.block_name.append(NO_NAME if name is None else name)
        g.block_length.append(km * 1000)
        g.block_kind.append(0)
        g.block_status.append(0)
        g.block_flags.append(0)
    return g


def test_network_lengths():
    assert network_lengths(graph([(0, 100), (None, 30)])) == {"東北本線": 100, UNNAMED: 30}


def test_diff_limits():
    previous = graph([(0, 100), (None, 100)])
    assert not diff_networks(previous, graph([(0, 105), (None, 100)]), DiffLimits())["failed"]
    grown = diff_networks(previous, graph([(0, 120), (None, 100)]), DiffLimits())
    assert grown["failed"] and grown["changes"][0]["name"] == "東北本線"
    assert not diff_networks(previous, graph([(0, 100), (None, 10)]), DiffLimits())["failed"]
    small = diff_networks(graph([(0, 10)]), graph([(0, 19)]), DiffLimits())
    assert not small["failed"] and small["changes"]
