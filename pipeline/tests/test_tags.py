import pytest

from railnet_pipeline.model import FLAG_FREIGHT_ONLY, FLAG_SIDING, STATUS_ACTIVE, STATUS_SUSPENDED
from railnet_pipeline.tags import (
    WayClass,
    classify_way,
    flags_from_tags,
    gauges_from_tags,
    is_station,
    parse_gauge,
    unreadable_gauge,
)


@pytest.mark.parametrize(
    ("tags", "expected"),
    [
        ({"railway": "rail"}, WayClass("rail", STATUS_ACTIVE)),
        ({"railway": "narrow_gauge"}, WayClass("narrow_gauge", STATUS_ACTIVE)),
        ({"railway": "tram"}, WayClass("tram", STATUS_ACTIVE)),
        ({"railway": "rail", "railway:preserved": "yes"}, WayClass("rail", STATUS_ACTIVE)),
        ({"railway": "preserved"}, WayClass("rail", STATUS_ACTIVE)),
        ({"railway": "disused"}, WayClass("rail", STATUS_SUSPENDED)),
        ({"railway": "disused", "disused:railway": "tram"}, WayClass("tram", STATUS_SUSPENDED)),
        ({"disused:railway": "rail"}, WayClass("rail", STATUS_SUSPENDED)),
        ({"disused:railway": "platform"}, None),
        ({"railway": "abandoned", "disused:railway": "rail"}, None),
        ({"railway": "abandoned"}, None),
        ({"railway": "razed"}, None),
        ({"railway": "construction"}, None),
        ({"railway": "proposed"}, None),
        ({"railway": "funicular"}, None),
        ({"railway": "miniature"}, None),
        ({"railway": "platform"}, None),
        ({"highway": "primary"}, None),
    ],
)
def test_classify_way(tags, expected):
    assert classify_way(tags) == expected


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("1067", {"1067"}),
        ("1067;1435", {"1067", "1435"}),
        (" 1435 mm ", {"1435"}),
        ("standard", {"1435"}),
        ("narrow", None),
        ("0", None),
        ("1,067", None),
        ("1067;foo", {"1067"}),
        ("", None),
    ],
)
def test_parse_gauge(value, expected):
    assert parse_gauge(value) == (None if expected is None else frozenset(expected))


def test_pseudo_gauges():
    assert gauges_from_tags({"railway": "monorail", "gauge": "1067"}, "monorail") == {"monorail"}
    assert gauges_from_tags({"railway": "subway", "rubber_tyres": "yes"}, "subway") == {"agt"}
    assert gauges_from_tags({"railway": "rail"}, "rail") is None


def test_flags():
    assert flags_from_tags({"usage": "freight"}, passenger_route=False) == FLAG_FREIGHT_ONLY
    assert flags_from_tags({"usage": "freight"}, passenger_route=True) == 0
    assert flags_from_tags({"operator": "仙台臨海鉄道"}, passenger_route=False) == FLAG_FREIGHT_ONLY
    assert flags_from_tags({"operator": "日本貨物鉄道"}, passenger_route=False) == FLAG_FREIGHT_ONLY
    assert flags_from_tags({"service": "yard"}, passenger_route=False) == FLAG_SIDING
    assert flags_from_tags({"usage": "industrial"}, passenger_route=False) == FLAG_SIDING | FLAG_FREIGHT_ONLY
    assert flags_from_tags({"usage": "main", "service": "crossover"}, passenger_route=True) == FLAG_SIDING


def test_is_station():
    assert is_station({"railway": "station", "name": "青森"})
    assert is_station({"public_transport": "station", "train": "yes", "name": "青森"})
    assert not is_station({"public_transport": "station", "bus": "yes", "name": "青森駅前"})
    assert not is_station({"railway": "station"})


def test_unreadable_gauge():
    assert unreadable_gauge({"gauge": "1067;foo"}, "rail") == "1067;foo"
    assert unreadable_gauge({"gauge": "1,067"}, "rail") == "1,067"
    assert unreadable_gauge({"gauge": "1067 mm"}, "rail") is None
    assert unreadable_gauge({}, "rail") is None
    # A monorail's or a rubber-tyred line's gauge tag is not used.
    assert unreadable_gauge({"gauge": "straddle"}, "monorail") is None
    assert unreadable_gauge({"gauge": "x", "rubber_tyres": "yes"}, "subway") is None
