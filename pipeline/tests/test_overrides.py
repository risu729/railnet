import pytest

from senro_pipeline.model import STATUS_SUSPENDED
from senro_pipeline.overrides import OverrideError, parse_overrides

SOURCE = "https://www.haisenryakuzu.net/"


def test_parse_valid_entries():
    overrides = parse_overrides(
        [
            {"way": [1, 2], "gauge": "1067;1435", "source": SOURCE},
            {"way": 3, "status": "suspended", "tow_only": True, "source": SOURCE, "note": "x"},
            {"way": 4, "gauge": "agt", "source": SOURCE},
            {"nodes": [10, 11], "force_join": True, "source": SOURCE},
            {"node": 12, "force_split": True, "source": SOURCE},
        ]
    )
    assert overrides.ways[1].gauges == {"1067", "1435"}
    assert overrides.ways[3].status == STATUS_SUSPENDED
    assert overrides.ways[3].tow_only is True
    assert overrides.ways[4].gauges == {"agt"}
    assert overrides.joins == [(10, 11)]
    assert overrides.splits == {12}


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
        {"way": 1, "tow_only": "yes", "source": SOURCE},
        {"way": 0, "gauge": "1067", "source": SOURCE},
        {"way": 1, "colour": "red", "source": SOURCE},
        {"way": 1, "node": 2, "gauge": "1067", "source": SOURCE},
        {"way": 1, "force_join": True, "source": SOURCE},
        {"nodes": [1], "force_join": True, "source": SOURCE},
        {"nodes": [1, 1], "force_join": True, "source": SOURCE},
        {"nodes": [1, 2], "source": SOURCE},
        {"node": 1, "source": SOURCE},
        {"node": 1, "force_split": True, "gauge": "1067", "source": SOURCE},
    ],
)
def test_reject_invalid_entries(entry):
    with pytest.raises(OverrideError):
        parse_overrides([entry])


def test_reject_non_list():
    with pytest.raises(OverrideError):
        parse_overrides({"way": 1})
