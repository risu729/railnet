from pathlib import Path

import pytest
from conftest import EXPECTED, build_osm, rail

from railnet_pipeline.expected import (
    ExpectedError,
    evaluate,
    load_expected,
    normalize_line,
    normalize_station,
    parse_expected,
)

DATA = Path(__file__).resolve().parents[2] / "data" / "expected"


def test_fixture_expectations(mini):
    results = evaluate(mini, load_expected(EXPECTED))
    statuses = {r.check.name: r.status for r in results}
    assert (
        statuses.pop("Unverified expectation that does not hold") == "unverified-fail"
    )
    failing = {
        name: r.detail
        for r in results
        if (name := r.check.name) in statuses and not r.passed
    }
    assert not failing


def test_failures_are_reported(mini):
    expected = parse_expected(
        {
            "checks": [
                {"name": "wrong", "same": ["津軽線", "高浜線"]},
                {"name": "missing", "same": ["津軽線", "無い線"]},
                {"name": "connected", "different": ["津軽線", "函館本線"]},
                {"name": "present", "absent": ["津軽線"]},
                {
                    "name": "disabled",
                    "rules": {"includeTram": False},
                    "same": ["城南線", "城南線"],
                },
            ]
        },
        "inline",
    )
    results = {r.check.name: r for r in evaluate(mini, expected)}
    assert all(r.status == "fail" for r in results.values())
    assert "not found" in results["missing"].detail
    assert "no enabled track" in results["disabled"].detail


@pytest.mark.parametrize(
    "data",
    [
        {},
        {"checks": [{"same": ["a", "b"]}]},
        {"checks": [{"name": "x", "same": [{"station": "s"}]}]},
        {"checks": [{"name": "x", "different": ["a"]}]},
        {"checks": [{"name": "x", "same": ["a", "b"], "different": ["a", "b"]}]},
        {"checks": [{"name": "x", "same": ["a", {"gauge": "1067"}]}]},
        {"checks": [{"name": "x", "same": ["a", "b"], "rules": {"gaugeMode": "any"}}]},
        {"checks": [{"name": "x", "same": ["a", "b"], "color": 1}]},
        {"checks": [{"name": "x", "same": ["a", "b"], "unverified": "false"}]},
        {"checks": [{"name": "x", "absent": ["a"], "allow_missing": "yes"}]},
        {"checks": [{"name": "x", "same": ["a", "b"], "allow_missing": True}]},
        {"bbox": [1, 2, 3], "checks": []},
        # `at` needs a station, a [lon, lat] inside the bbox and a source URL, and a
        # source needs `at`.
        {
            "checks": [
                {
                    "name": "x",
                    "same": ["a", {"at": [140.0, 40.0], "source": "https://e.org"}],
                }
            ]
        },
        {
            "checks": [
                {"name": "x", "same": ["a", {"station": "s", "at": [140.0, 40.0]}]}
            ]
        },
        {
            "checks": [
                {
                    "name": "x",
                    "same": [
                        "a",
                        {"station": "s", "at": [140.0, 40.0], "source": "e.org"},
                    ],
                }
            ]
        },
        {
            "checks": [
                {
                    "name": "x",
                    "same": [
                        "a",
                        {"station": "s", "at": [140.0], "source": "https://e.org"},
                    ],
                }
            ]
        },
        {
            "checks": [
                {
                    "name": "x",
                    "same": ["a", {"station": "s", "source": "https://e.org"}],
                }
            ]
        },
        {
            "bbox": [135.9, 35.0, 146.0, 45.7],
            "checks": [
                {
                    "name": "x",
                    "same": [
                        "a",
                        {
                            "station": "s",
                            "at": [40.0, 140.0],
                            "source": "https://e.org",
                        },
                    ],
                }
            ],
        },
    ],
)
def test_reject_invalid(data):
    with pytest.raises(ExpectedError):
        parse_expected(data, "inline")


def test_same_with_one_line(mini):
    expected = parse_expected(
        {
            "checks": [
                {"name": "whole", "same": ["函館本線"]},
                {"name": "subway", "same": ["浅草線"]},
            ]
        },
        "inline",
    )
    assert [r.status for r in evaluate(mini, expected)] == ["pass", "pass"]


def test_normalize():
    assert normalize_line("JR東北本線") == "東北本線"
    assert normalize_line("ＪＲ北海道 函館本線") == "函館本線"
    assert normalize_line("東北本線（盛岡 → 青森）") == "東北本線"
    assert normalize_station("青森駅") == "青森"


def test_repository_expectations_parse():
    files = sorted(DATA.glob("*.yaml"))
    assert files
    for path in files:
        expected = load_expected(path)
        assert expected.checks or expected.gauge_breaks


def test_same_detects_a_break_inside_a_line(mini):
    """One reference spans 函館本線 and 先端線, which the suspended way 150 separates by
    default: 函館 shares a network with it, but 1.7 km of it lie elsewhere."""
    expected = parse_expected(
        {
            "checks": [
                {
                    "name": "broken",
                    "same": [{"line": ["函館本線", "先端線"]}, {"station": "函館"}],
                },
                {
                    "name": "whole with suspended track",
                    "rules": {"includeSuspended": True},
                    "same": [{"line": ["函館本線", "先端線"]}, {"station": "函館"}],
                },
            ]
        },
        "inline",
    )
    broken, whole = evaluate(mini, expected)
    assert broken.status == "fail"
    assert "先端線" in broken.detail and "1.7 km in #" in broken.detail
    assert whole.passed, whole.detail


def _fragmented_line(tmp_path, stray_lon: float):
    """A 8.5 km line 甲線 in one piece, plus a detached piece of 甲線 east of it, and
    the separate 乙線 that passes 甲駅 without joining."""
    lat = 40.0
    nodes = {
        1: (140.0, lat),
        2: (140.1, lat),
        3: (140.2, lat),
        4: (140.2 + stray_lon, lat),
        5: (140.05, lat + 0.001),
        6: (140.06, lat + 0.001),
        7: (140.05, lat + 0.0005, {"railway": "station", "name": "甲"}),
    }
    ways = {
        11: ([1, 2], rail(name="甲線")),
        12: ([3, 4], rail(name="甲線")),
        13: ([5, 6], rail(name="乙線")),
    }
    return build_osm(tmp_path / "f.osm.pbf", nodes, ways)


def test_same_ignores_small_fragments_and_station_neighbours(tmp_path):
    build = _fragmented_line(tmp_path, 0.005)  # a 0.4 km fragment
    expected = parse_expected(
        {"checks": [{"name": "x", "same": ["甲線", {"station": "甲"}]}]}, "inline"
    )
    (result,) = evaluate(build, expected)
    assert result.passed, result.detail
    assert "ignored 0.43 km" in result.detail
    longer = _fragmented_line(tmp_path, 0.02)  # a 1.7 km fragment: 83% in the network
    (result,) = evaluate(longer, expected)
    assert result.status == "fail" and "83% of" in result.detail


def test_absent_needs_the_reference_to_exist(mini):
    checks = {
        "checks": [
            {"name": "typo", "absent": ["存在しない線"]},
            {
                "name": "allowed",
                "allow_missing": True,
                "absent": ["存在しない線", {"station": "無い駅"}],
            },
            {
                "name": "line of station missing",
                "absent": [{"station": "函館", "line": "無い線"}],
            },
        ]
    }
    results = {
        r.check.name: r for r in evaluate(mini, parse_expected(checks, "inline"))
    }
    assert results["typo"].status == "fail" and "not found" in results["typo"].detail
    assert results["allowed"].passed and "not found" in results["allowed"].detail
    assert results["line of station missing"].status == "fail"


def test_absent_passes_for_a_station_without_track(tmp_path):
    nodes = {
        1: (140.0, 40.0),
        2: (140.1, 40.0),
        3: (140.05, 40.05, {"railway": "station", "name": "廃駅"}),
    }
    build = build_osm(tmp_path / "a.osm.pbf", nodes, {11: ([1, 2], rail())})
    expected = parse_expected(
        {"checks": [{"name": "x", "absent": [{"station": "廃駅"}]}]}, "inline"
    )
    (result,) = evaluate(build, expected)
    assert result.passed and result.detail == "absent"


def _two_lines(tmp_path):
    """甲線 and the separate 乙線 5.5 km north of it. A station node 甲 lies on 甲線;
    landuse=railway areas named 甲 and 北港 lie on 乙線."""

    def area(
        lon: float, lat: float, first: int, name: str
    ) -> tuple[dict, tuple[list[int], dict[str, str]]]:
        corners = [
            (lon - 0.001, lat - 0.001),
            (lon + 0.001, lat - 0.001),
            (lon + 0.001, lat + 0.001),
        ]
        corners.append((lon - 0.001, lat + 0.001))
        nodes = {first + i: corner for i, corner in enumerate(corners)}
        return nodes, ([*nodes, first], {"landuse": "railway", "name": name})

    nodes = {1: (140.0, 40.0), 2: (140.1, 40.0), 3: (140.0, 40.05), 4: (140.1, 40.05)}
    nodes[5] = (140.05, 40.0005, {"railway": "station", "name": "甲"})
    area_ko, way_ko = area(140.05, 40.05, 10, "甲")
    area_kitako, way_kitako = area(140.08, 40.05, 20, "北港駅")
    ways = {
        11: ([1, 2], rail(name="甲線")),
        12: ([3, 4], rail(name="乙線")),
        21: way_ko,
        22: way_kitako,
    }
    return build_osm(tmp_path / "two.osm.pbf", nodes | area_ko | area_kitako, ways)


def test_landuse_areas_anchor_only_stations_without_a_station_object(tmp_path):
    build = _two_lines(tmp_path)
    expected = parse_expected(
        {
            "checks": [
                {"name": "landuse area", "same": [{"station": "北港"}, "乙線"]},
                {"name": "node wins", "different": [{"station": "甲"}, "乙線"]},
                {"name": "node", "same": [{"station": "甲"}, "甲線"]},
            ]
        },
        "inline",
    )
    results = {r.check.name: r for r in evaluate(build, expected)}
    assert all(r.passed for r in results.values()), {
        n: r.detail for n, r in results.items()
    }


def test_at_locates_a_station_that_osm_does_not_name(tmp_path):
    build = _two_lines(tmp_path)
    source = "https://example.com/station"
    expected = parse_expected(
        {
            "bbox": [139.0, 39.0, 141.0, 41.0],
            "checks": [
                {
                    "name": "near",
                    "same": [
                        {"station": "港", "at": [140.02, 40.001], "source": source},
                        "甲線",
                    ],
                },
                # The name is a label only: 甲 is given a point on 乙線.
                {
                    "name": "label",
                    "same": [
                        {"station": "甲", "at": [140.02, 40.05], "source": source},
                        "乙線",
                    ],
                },
                {
                    "name": "far",
                    "same": [
                        {"station": "港", "at": [140.02, 40.02], "source": source},
                        "甲線",
                    ],
                },
            ],
        },
        "inline",
    )
    near, label, far = evaluate(build, expected)
    assert near.passed, near.detail
    assert label.passed, label.detail
    assert far.status == "fail"
    assert far.detail == "not found in the build: ['station 港, at 140.02, 40.02']"


def test_station_areas_never_widen_a_station_node(tmp_path):
    """A railway=station area named 甲 lies on 乙線 while the node 甲 lies on 甲線: the
    node alone locates 甲. The area-only station 丙 on 乙線 is located by its area."""

    def station_area(lon: float, lat: float, first: int, name: str):
        corners = [
            (lon - 0.001, lat - 0.001),
            (lon + 0.001, lat - 0.001),
            (lon + 0.001, lat + 0.001),
        ]
        corners.append((lon - 0.001, lat + 0.001))
        nodes = {first + i: corner for i, corner in enumerate(corners)}
        return nodes, ([*nodes, first], {"railway": "station", "name": name})

    nodes = {1: (140.0, 40.0), 2: (140.1, 40.0), 3: (140.0, 40.05), 4: (140.1, 40.05)}
    nodes[5] = (140.05, 40.0005, {"railway": "station", "name": "甲"})
    area_ko, way_ko = station_area(140.05, 40.05, 10, "甲")
    area_hei, way_hei = station_area(140.08, 40.05, 20, "丙")
    ways = {
        11: ([1, 2], rail(name="甲線")),
        12: ([3, 4], rail(name="乙線")),
        21: way_ko,
        22: way_hei,
    }
    build = build_osm(tmp_path / "areas.osm.pbf", nodes | area_ko | area_hei, ways)
    expected = parse_expected(
        {
            "checks": [
                {"name": "node only", "different": [{"station": "甲"}, "乙線"]},
                {"name": "node", "same": [{"station": "甲"}, "甲線"]},
                {"name": "area", "same": [{"station": "丙"}, "乙線"]},
            ]
        },
        "inline",
    )
    results = {r.check.name: r for r in evaluate(build, expected)}
    assert all(r.passed for r in results.values()), {
        n: r.detail for n, r in results.items()
    }
