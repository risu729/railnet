import pytest

from railnet_pipeline.model import STATUS_SUSPENDED
from railnet_pipeline.overrides import OverrideError, parse_overrides

SOURCE = "https://www.haisenryakuzu.net/"


def test_parse_valid_entries():
    overrides = parse_overrides(
        [
            {"way": [1, 2], "gauge": "1067;1435", "source": SOURCE},
            {
                "way": 3,
                "status": "suspended",
                "linear_motor": True,
                "source": SOURCE,
                "note": "x",
            },
            {"way": 4, "gauge": "agt", "source": SOURCE},
            {"way": 5, "freight_only": True, "source": SOURCE},
            {"way": 9, "label": "構内線", "source": SOURCE},
            {
                "way": [5, 6],
                "freight_only": True,
                "linear_motor": False,
                "source": SOURCE,
            },
            {"name": ["A線", "B線"], "linear_motor": True, "source": SOURCE},
            {"nodes": [10, 11], "force_join": True, "source": SOURCE},
            {"node": 12, "force_split": True, "source": SOURCE},
            {"node": 13, "force_split": True, "split_ways": [7, 8], "source": SOURCE},
        ]
    )
    assert overrides.ways[1].gauges == {"1067", "1435"}
    assert overrides.ways[3].status == STATUS_SUSPENDED
    assert overrides.ways[3].linear_motor is True
    assert overrides.ways[4].gauges == {"agt"}
    assert overrides.ways[9].label == "構内線"
    assert (
        overrides.ways[5].freight_only is True
        and overrides.ways[5].linear_motor is False
    )
    assert overrides.linear_names == {"A線": [SOURCE], "B線": [SOURCE]}
    assert overrides.ways[5].sources == [SOURCE, SOURCE]
    assert overrides.joins == [(10, 11)]
    assert overrides.splits == {12: frozenset(), 13: frozenset({7, 8})}


def test_empty_file():
    assert parse_overrides(None).ways == {}
    assert parse_overrides([]).joins == []


@pytest.mark.parametrize(
    "entry",
    [
        {"way": 1, "gauge": "1067"},  # no source
        {"way": 1, "gauge": "1067", "source": "haisenryakuzu.net"},  # not a URL
        {"way": 1, "gauge": "1067", "source": "ftp://example.com/x"},
        {"way": 1, "gauge": "1067", "source": 7},
        {"way": 1, "source": SOURCE},  # nothing to set
        {"way": 1, "gauge": "wide", "source": SOURCE},
        {"way": 1, "gauge": "1067;x", "source": SOURCE},
        {"way": 1, "status": "closed", "source": SOURCE},
        {"way": 1, "linear_motor": "yes", "source": SOURCE},
        {"name": "A線", "source": SOURCE},  # nothing to set
        {"name": "A線", "linear_motor": False, "source": SOURCE},
        {"name": "A線", "linear_motor": True, "gauge": "1435", "source": SOURCE},
        {"name": [], "linear_motor": True, "source": SOURCE},
        {"name": " A線", "linear_motor": True, "source": SOURCE},
        {"name": "A線", "way": 1, "linear_motor": True, "source": SOURCE},
        {"way": 0, "gauge": "1067", "source": SOURCE},
        {"way": 1, "colour": "red", "source": SOURCE},
        {"way": 1, "node": 2, "gauge": "1067", "source": SOURCE},
        {"way": 1, "force_join": True, "source": SOURCE},
        {"nodes": [1], "force_join": True, "source": SOURCE},
        {"nodes": [1, 1], "force_join": True, "source": SOURCE},
        {"nodes": [1, 2], "source": SOURCE},
        {"node": 1, "source": SOURCE},
        {"node": 1, "force_split": True, "gauge": "1067", "source": SOURCE},
        {"way": 1, "freight_only": "true", "source": SOURCE},
        {"way": 1, "freight_only": 1, "source": SOURCE},
        {"way": 1, "label": "", "source": SOURCE},
        {"way": 1, "label": " 構内線", "source": SOURCE},
        {"way": 1, "label": 7, "source": SOURCE},
        {"way": 1, "split_ways": [2], "gauge": "1067", "source": SOURCE},
        {"node": 1, "force_split": True, "split_ways": 2, "source": SOURCE},
        {"node": 1, "force_split": True, "split_ways": [0], "source": SOURCE},
        {"nodes": [1, 2], "force_join": True, "split_ways": [3], "source": SOURCE},
    ],
)
def test_reject_invalid_entries(entry):
    with pytest.raises(OverrideError):
        parse_overrides([entry])


def test_reject_non_list():
    with pytest.raises(OverrideError):
        parse_overrides({"way": 1})


@pytest.mark.parametrize(
    "entries",
    [
        [
            {"way": 1, "gauge": "1067", "source": SOURCE},
            {"way": [2, 1], "gauge": "1435", "source": SOURCE},
        ],
        [
            {"way": 1, "status": "active", "source": SOURCE},
            {"way": 1, "status": "suspended", "source": SOURCE},
        ],
        [
            {"way": 1, "freight_only": True, "source": SOURCE},
            {"way": 1, "freight_only": False, "source": SOURCE},
        ],
        [
            {"way": 1, "label": "A", "source": SOURCE},
            {"way": 1, "label": "B", "source": SOURCE},
        ],
        [
            {"nodes": [1, 2], "force_join": True, "source": SOURCE},
            {"node": 2, "force_split": True, "source": SOURCE},
        ],
    ],
)
def test_reject_conflicting_entries(entries):
    with pytest.raises(OverrideError):
        parse_overrides(entries)


def test_repeated_identical_values_are_allowed():
    overrides = parse_overrides(
        [
            {"way": 1, "gauge": "1067", "source": SOURCE},
            {"way": 1, "gauge": "1067", "status": "active", "source": SOURCE},
        ]
    )
    assert overrides.ways[1].gauges == {"1067"}
