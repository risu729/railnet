import pytest

from railnet_pipeline.model import (
    FLAG_FREIGHT_ONLY,
    FLAG_SIDING,
    STATUS_ACTIVE,
    STATUS_SUSPENDED,
)
from railnet_pipeline.tags import (
    WayClass,
    classify_way,
    flags_from_tags,
    gauges_from_tags,
    is_linear_motor,
    is_station,
    parse_gauge,
    powers_from_tags,
    train_protection,
    unreadable_gauge,
    unreadable_power,
)


@pytest.mark.parametrize(
    ("tags", "expected"),
    [
        ({"railway": "rail"}, WayClass("rail", STATUS_ACTIVE)),
        ({"railway": "narrow_gauge"}, WayClass("narrow_gauge", STATUS_ACTIVE)),
        ({"railway": "tram"}, WayClass("tram", STATUS_ACTIVE)),
        (
            {"railway": "rail", "railway:preserved": "yes"},
            WayClass("rail", STATUS_ACTIVE),
        ),
        ({"railway": "preserved"}, WayClass("rail", STATUS_ACTIVE)),
        ({"railway": "disused"}, WayClass("rail", STATUS_SUSPENDED)),
        (
            {"railway": "disused", "disused:railway": "tram"},
            WayClass("tram", STATUS_SUSPENDED),
        ),
        ({"disused:railway": "rail"}, WayClass("rail", STATUS_SUSPENDED)),
        ({"disused:railway": "platform"}, None),
        ({"railway": "abandoned", "disused:railway": "rail"}, None),
        # Abolished (廃止) track whose rails remain: disused with an end_date.
        ({"railway": "disused", "end_date": "2020-04-17"}, None),
        ({"disused:railway": "rail", "end_date": "2019"}, None),
        ({"railway": "disused", "end_date": " "}, WayClass("rail", STATUS_SUSPENDED)),
        # A planned closure does not end active track.
        ({"railway": "rail", "end_date": "2030"}, WayClass("rail", STATUS_ACTIVE)),
        ({"railway": "abandoned"}, None),
        ({"railway": "razed"}, None),
        ({"railway": "construction"}, None),
        ({"railway": "proposed"}, None),
        ({"railway": "funicular"}, WayClass("funicular", STATUS_ACTIVE)),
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
    assert gauges_from_tags({"railway": "monorail", "gauge": "1067"}, "monorail") == {
        "monorail"
    }
    assert gauges_from_tags({"railway": "subway", "rubber_tyres": "yes"}, "subway") == {
        "agt"
    }
    assert gauges_from_tags({"railway": "rail"}, "rail") is None


def test_flags():
    assert (
        flags_from_tags({"usage": "freight"}, passenger_route=False)
        == FLAG_FREIGHT_ONLY
    )
    assert flags_from_tags({"usage": "freight"}, passenger_route=True) == 0
    assert (
        flags_from_tags({"operator": "仙台臨海鉄道"}, passenger_route=False)
        == FLAG_FREIGHT_ONLY
    )
    assert (
        flags_from_tags({"operator": "日本貨物鉄道"}, passenger_route=False)
        == FLAG_FREIGHT_ONLY
    )
    assert flags_from_tags({"service": "yard"}, passenger_route=False) == FLAG_SIDING
    assert (
        flags_from_tags({"usage": "industrial"}, passenger_route=False)
        == FLAG_SIDING | FLAG_FREIGHT_ONLY
    )
    assert (
        flags_from_tags({"usage": "main", "service": "crossover"}, passenger_route=True)
        == FLAG_SIDING
    )


def test_is_station():
    assert is_station({"railway": "station", "name": "青森"})
    assert is_station({"public_transport": "station", "train": "yes", "name": "青森"})
    assert not is_station(
        {"public_transport": "station", "bus": "yes", "name": "青森駅前"}
    )
    assert not is_station({"railway": "station"})


def test_unreadable_gauge():
    assert unreadable_gauge({"gauge": "1067;foo"}, "rail") == "1067;foo"
    assert unreadable_gauge({"gauge": "1,067"}, "rail") == "1,067"
    assert unreadable_gauge({"gauge": "1067 mm"}, "rail") is None
    assert unreadable_gauge({}, "rail") is None
    # A monorail's or a rubber-tyred line's gauge tag is not used.
    assert unreadable_gauge({"gauge": "straddle"}, "monorail") is None
    assert unreadable_gauge({"gauge": "x", "rubber_tyres": "yes"}, "subway") is None


@pytest.mark.parametrize(
    ("tags", "expected"),
    [
        (
            {"electrified": "contact_line", "voltage": "1500", "frequency": "0"},
            {"dc:1500:contact_line"},
        ),
        ({"electrified": "contact_line", "voltage": "1500"}, {"dc:1500:contact_line"}),
        ({"electrified": "rail", "voltage": "600", "frequency": "0"}, {"dc:600:rail"}),
        (
            {"electrified": "contact_line", "voltage": "20000", "frequency": "50"},
            {"ac:20000:50:contact_line"},
        ),
        ({"electrified": "no"}, {"none"}),
        ({"electrified": "no", "voltage": "1500"}, {"none"}),
        (
            {
                "electrified": "contact_line",
                "voltage": "1500;20000",
                "frequency": "0;50",
            },
            {"dc:1500:contact_line", "ac:20000:50:contact_line"},
        ),
        (
            {"electrified": "contact_line;rail", "voltage": "1500;600"},
            {"dc:1500:contact_line", "dc:600:rail"},
        ),
        # Missing or unreadable: inferred from the neighbours.
        ({}, None),
        ({"electrified": "yes", "voltage": "1500"}, None),
        ({"electrified": "", "voltage": "1500"}, None),
        ({"electrified": "contact_line"}, None),
        ({"electrified": "contact_line", "voltage": "20000"}, None),
        ({"electrified": "contact_line", "voltage": "1.5kV"}, None),
        ({"electrified": "contact_line", "voltage": "1500", "frequency": "x"}, None),
        ({"electrified": "contact_line;rail;rail", "voltage": "1500;600"}, None),
    ],
)
def test_powers_from_tags(tags, expected):
    assert powers_from_tags(tags) == (None if expected is None else frozenset(expected))


def test_unreadable_power():
    assert (
        unreadable_power({"electrified": "yes", "voltage": "1500"})
        == "electrified=yes voltage=1500"
    )
    assert unreadable_power({"electrified": "no"}) is None
    assert (
        unreadable_power({"electrified": "", "voltage": "1500"})
        == "electrified= voltage=1500"
    )
    assert unreadable_power({}) is None


def test_linear_motor_tag():
    assert is_linear_motor({"propulsion": "linear_motor"})
    assert not is_linear_motor({"propulsion": "motor"})


def test_train_protection():
    assert train_protection({"railway:atc": "DS"}) == ("atc:DS",)
    assert train_protection(
        {"railway:ats": "yes", "railway:atc": "no", "railway:atacs": "yes"}
    ) == ("ats", "atacs")
    assert train_protection({"railway:atc": "DS;yes", "railway:ats": ";"}) == (
        "atc:DS",
        "atc",
    )
    assert train_protection({"railway:atc": "NO", "railway:ats": "Yes;yes"}) == ("ats",)
    assert train_protection({"railway:atc": "DS;DS"}) == ("atc:DS",)
    assert train_protection({}) == ()


def test_a_disused_line_whose_end_date_is_still_to_come_stays_suspended():
    tags = {"railway": "disused", "end_date": "2027-03-31"}
    assert classify_way(tags, "2026-12-08") == WayClass("rail", STATUS_SUSPENDED)
    assert classify_way(tags, "2027-03-31") is None
    assert (
        classify_way({"railway": "disused", "end_date": "2019"}, "2026-12-08") is None
    )
