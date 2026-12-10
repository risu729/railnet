"""Joins between tracks with no common gauge (docs/data.md#gauge-breaks)."""

import pytest
from conftest import build_osm, rail

from railnet_pipeline.expected import ExpectedError, KnownBreak, parse_expected
from railnet_pipeline.report import build_report, report_markdown

LAT = 40.0


def _junction(tmp_path, branch_gauge: str, third: str | None = None, overrides=None):
    """Way 1 (1067 mm) passes through node 2; way 2 leaves it with `branch_gauge`, and
    way 3, when given, leaves it with `third`."""
    nodes = {
        1: (140.0, LAT),
        2: (140.001, LAT),
        3: (140.002, LAT),
        4: (140.002, LAT + 0.001),
        5: (140.001, LAT + 0.001),
    }
    ways = {1: ([1, 2, 3], rail("1067")), 2: ([2, 4], rail(branch_gauge, service="siding"))}
    if third:
        ways[3] = ([2, 5], rail(third, service="siding"))
    return build_osm(tmp_path / "a.osm.pbf", nodes, ways, overrides=overrides)


def test_a_siding_of_another_gauge_is_a_break(tmp_path):
    build = _junction(tmp_path, "1435")
    assert [(b.node, b.ways) for b in build.gauge_breaks] == [(2, ((1, ("1067",)), (2, ("1435",))))]
    assert build.gauge_breaks[0].point == pytest.approx((140.001, LAT))


def test_a_siding_that_shares_a_gauge_is_not_a_break(tmp_path):
    assert _junction(tmp_path, "1067;1435").gauge_breaks == []


def test_a_dual_gauge_way_where_its_gauges_part_is_not_a_break(tmp_path):
    """At the end of a dual-gauge section the 1435 mm track and the 1067 mm track share
    no gauge, but both continue the dual-gauge way."""
    nodes = {1: (140.0, LAT), 2: (140.001, LAT), 3: (140.002, LAT), 4: (140.002, LAT + 0.001)}
    ways = {
        1: ([1, 2], rail("1067;1435")),
        2: ([2, 3], rail("1067")),
        3: ([2, 4], rail("1435")),
    }
    assert build_osm(tmp_path / "a.osm.pbf", nodes, ways).gauge_breaks == []


def test_two_lines_that_pass_through_one_node_are_a_break(tmp_path):
    nodes = {
        1: (140.0, LAT),
        2: (140.001, LAT),
        3: (140.002, LAT),
        4: (140.001, LAT - 0.001),
        5: (140.001, LAT + 0.001),
    }
    ways = {1: ([1, 2, 3], rail("1067")), 2: ([4, 2, 5], rail("1435"))}
    assert [b.node for b in build_osm(tmp_path / "a.osm.pbf", nodes, ways).gauge_breaks] == [2]


def test_an_override_that_fixes_the_gauge_removes_the_break(tmp_path):
    overrides = [{"way": 2, "gauge": "1067", "source": "https://example.com/diagram"}]
    assert _junction(tmp_path, "1435", overrides=overrides).gauge_breaks == []


def test_a_force_split_removes_the_break(tmp_path):
    overrides = [{"node": 2, "force_split": True, "source": "https://example.com/diagram"}]
    assert _junction(tmp_path, "1435", overrides=overrides).gauge_breaks == []


def test_unchecked_breaks_and_stale_entries_fail_the_build(tmp_path):
    build = _junction(tmp_path, "1435")
    report = build_report(build, "test", [], None, [])
    assert report["gauge_breaks"]["unchecked"] == 1 and not report["ok"]
    assert "FAIL unchecked: [node 2]" in report_markdown(report)

    known = [KnownBreak((2,), "A gauge changer", "https://example.com/changer")]
    report = build_report(build, "test", [], None, known)
    assert report["gauge_breaks"]["items"][0]["status"] == "known" and report["ok"]
    assert "known: A gauge changer" in report_markdown(report)

    report = build_report(build, "test", [], None, [*known, KnownBreak((9,), "Gone", "https://example.com/gone")])
    assert report["gauge_breaks"]["stale"] == [{"node": 9, "name": "Gone"}] and not report["ok"]
    assert "FAIL entry matches no join: node 9 (Gone)" in report_markdown(report)

    unsettled = [KnownBreak((2,), "A display track", "https://example.com/museum", unverified=True)]
    report = build_report(build, "test", [], None, unsettled)
    assert report["gauge_breaks"]["unverified"] == 1 and report["ok"]
    assert "unverified: A display track" in report_markdown(report)


def test_gauge_break_entries_are_parsed_and_checked():
    data = {"gauge_breaks": [{"node": 5, "name": "Changer", "source": "https://example.com/x", "note": "n"}]}
    parsed = parse_expected(data, "f.yaml")
    assert parsed.checks == [] and parsed.gauge_breaks == [
        KnownBreak((5,), "Changer", "https://example.com/x", note="n")
    ]
    listed = parse_expected(
        {"gauge_breaks": [{"node": [5, 6], "name": "x", "source": "https://e.com", "unverified": True}]}, "f"
    )
    assert listed.gauge_breaks[0].nodes == (5, 6) and listed.gauge_breaks[0].unverified
    for bad in (
        {"node": "5", "name": "x", "source": "https://example.com/x"},
        {"node": 5, "source": "https://example.com/x"},
        {"node": 5, "name": "x", "source": "example.com"},
        {"node": 5, "name": "x", "source": "https://example.com/x", "extra": 1},
        {"node": [], "name": "x", "source": "https://example.com/x"},
        {"node": 5, "name": "x", "source": "https://example.com/x", "unverified": "yes"},
    ):
        with pytest.raises(ExpectedError):
            parse_expected({"gauge_breaks": [bad]}, "f.yaml")
    with pytest.raises(ExpectedError):
        parse_expected({"bbox": [0, 0, 1, 1]}, "f.yaml")
