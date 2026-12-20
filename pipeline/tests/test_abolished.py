"""Disused track with an `end_date` is abolished and left out (docs/connectivity.md#含める-osm-の-way)."""

from conftest import build_osm, rail

from railnet_pipeline.report import build_report, report_markdown

LAT = 43.0


def _line(tmp_path, overrides=None):
    """Way 11 active; ways 21 and 22 abolished 札沼線, way 31 a disused siding without a date."""
    nodes = {
        1: (141.0, LAT),
        2: (141.01, LAT),
        3: (141.02, LAT),
        4: (141.03, LAT),
        5: (141.031, LAT),
        6: (141.04, LAT),
    }
    abolished = {
        "railway": "disused",
        "usage": "branch",
        "gauge": "1067",
        "end_date": "2020-04-17",
    }
    ways = {
        11: ([1, 2], rail()),
        21: ([2, 3], {**abolished, "name": "JR札沼線"}),
        22: ([3, 4], {**abolished, "name": "JR札沼線"}),
        31: ([4, 5], {"railway": "disused", "service": "siding"}),
        # Still running until an abolition after the data's date: suspended, not abolished.
        41: (
            [5, 6],
            {"railway": "disused", "usage": "branch", "end_date": "2027-03-31"},
        ),
    }
    return build_osm(tmp_path / "a.osm.pbf", nodes, ways, overrides=overrides)


def test_abolished_track_is_left_out_and_listed(tmp_path):
    build = _line(tmp_path)
    assert {s.way for s in build.segments} == {11, 31, 41}
    [line] = build.abolished
    assert (line.name, line.end_date, line.ways) == ("JR札沼線", "2020-04-17", 2)
    assert line.km > 1.5
    markdown = report_markdown(build_report(build, "b", [], None))
    assert "## Abolished track left out (disused with `end_date`)" in markdown
    assert "JR札沼線, end_date 2020-04-17" in markdown


def test_an_override_with_status_brings_abolished_track_back(tmp_path):
    override = {"way": 21, "status": "suspended", "source": "https://example.com/"}
    build = _line(tmp_path, overrides=[override])
    assert {s.way for s in build.segments} == {11, 21, 31, 41}
    assert [line.ways for line in build.abolished] == [1]
