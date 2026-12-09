import copy
import dataclasses

from conftest import build_osm, rail

from railnet_pipeline.model import FLAG_FREIGHT_ONLY, FLAG_SIDING
from railnet_pipeline.report import DiffLimits, build_report, diff_networks, network_snapshot, report_markdown


def snapshot(*networks):
    """Networks as (name, km, way IDs)."""
    return {
        "version": 1,
        "build_id": "x",
        "rules": "default",
        "networks": [{"name": n, "km": km, "ways": sorted(ways)} for n, km, ways in networks],
    }


def test_snapshot_lists_the_ways_of_each_network(mini):
    data = network_snapshot(mini, "b")
    assert data["build_id"] == "b"
    ways = [set(n["ways"]) for n in data["networks"]]
    # The dual-gauge tunnel (way 110) is in both the Shinkansen and the 1067 mm network,
    # and both networks take its line name, so names cannot tell them apart.
    assert {101, 110, 120, 130} <= ways[0] and ways[1] == {102, 103, 110}
    assert data["networks"][0]["name"] == data["networks"][1]["name"] == "海峡線"


def test_unchanged_and_renamed_networks_pass():
    previous = snapshot(("東北本線", 100.0, range(1, 11)), (None, 50.0, range(20, 25)))
    assert diff_networks(previous, previous, DiffLimits())["changes"] == []
    renamed = snapshot(("東北線", 101.0, range(1, 11)), ("新線", 50.0, range(20, 25)))
    diff = diff_networks(previous, renamed, DiffLimits())
    assert not diff["failed"]
    assert [(c["previous"], c["current"]) for c in diff["changes"]] == [("東北本線", "東北線")]


def test_growth_split_merge_and_loss_fail():
    previous = snapshot(("A", 100.0, range(1, 11)), ("B", 30.0, range(20, 25)), (None, 25.0, [30]))
    grown = diff_networks(previous, snapshot(("A", 120.0, range(1, 12)), ("B", 30.0, range(20, 25))), DiffLimits())
    failing = {(c["previous"], c["current"]) for c in grown["changes"] if c["fail"]}
    # A grew by 20%, and the unnamed 25 km network (way 30) is gone.
    assert failing == {("A", "A"), (None, None)}
    split = diff_networks(
        previous,
        snapshot(("A", 70.0, range(1, 8)), ("A2", 30.0, range(8, 11)), ("B", 30.0, range(20, 25)), (None, 25.0, [30])),
        DiffLimits(),
    )
    assert {(c["previous"], c["current"]) for c in split["changes"] if c["fail"]} == {("A", "A"), ("A", "A2")}
    merged = diff_networks(
        previous, snapshot(("A", 130.0, [*range(1, 11), *range(20, 25)]), (None, 25.0, [30])), DiffLimits()
    )
    assert {(c["previous"], c["current"]) for c in merged["changes"] if c["fail"]} == {("A", "A"), ("B", "A")}


def test_small_networks_and_accepted_changes():
    previous = snapshot(("A", 10.0, [1]))
    small = diff_networks(previous, snapshot(("A", 19.0, [1])), DiffLimits())
    assert not small["failed"] and small["changes"]
    accepted = diff_networks(snapshot(("A", 100.0, [1])), snapshot(("A", 200.0, [1])), DiffLimits(), accepted=True)
    assert accepted["failed"] and accepted["accepted"]


def test_report_lists_gauges_and_main_names_per_network(mini):
    report = build_report(mini, "b", [], None)
    largest = report["networks_default_rules"]["largest"]
    # Both networks run through the dual-gauge tunnel, so each has its own gauge and
    # 海峡線 among its names.
    assert sorted(g for n in largest[:2] for g in n["gauges"]) == ["1067", "1435"]
    assert all("海峡線" in n["main_names"] for n in largest[:2])
    assert "gauge 1067" in report_markdown(report) or "gauge 1435" in report_markdown(report)


def test_report_lists_industrial_lines_with_their_networks(mini):
    build = copy.deepcopy(mini)
    siding = next(s for s in build.segments if s.way == 120)
    siding.attrs = dataclasses.replace(siding.attrs, flags=siding.attrs.flags | FLAG_SIDING | FLAG_FREIGHT_ONLY)
    siding.name = "テスト専用線"
    industrial = build_report(build, "b", [], None)["freight_sidings"]
    item = next(i for i in industrial["items"] if i["name"] == "テスト専用線")
    # Way 120 is the freight connector between the Honshu line and the tunnel.
    assert item["km"] > 0 and item["networks"][0]["name"] == "海峡線"
    assert "テスト専用線" in report_markdown(build_report(build, "b", [], None))


def test_fragments_sharing_a_way_with_a_long_network_match_themselves():
    # Way 5 is split between the long network and a short fragment, as in the build
    # of 2026-12-08, where an unchanged build failed against its own snapshot.
    same = snapshot(("A", 100.0, range(1, 11)), (None, 0.1, [5]), ("B", 30.0, range(20, 25)))
    assert diff_networks(same, same, DiffLimits())["changes"] == []


def test_fragments_that_appear_or_go_away_next_to_a_long_network_pass():
    base = snapshot(("A", 100.0, range(1, 11)), ("B", 30.0, range(20, 25)))
    with_fragment = snapshot(("A", 100.0, range(1, 11)), (None, 0.1, [5]), ("B", 30.0, range(20, 25)))
    assert not diff_networks(base, with_fragment, DiffLimits())["failed"]
    assert not diff_networks(with_fragment, base, DiffLimits())["failed"]
    assert diff_networks(base, with_fragment, DiffLimits())["changes"] == []
    # A 2 km piece splitting off still fails, and so does a network that goes away.
    split = snapshot(("A", 98.0, range(1, 10)), ("A2", 2.0, [10]), ("B", 30.0, range(20, 25)))
    assert diff_networks(base, split, DiffLimits())["failed"]
    assert diff_networks(base, snapshot(("A", 100.0, range(1, 11))), DiffLimits())["failed"]


def test_long_networks_that_leave_only_a_fragment_still_fail():
    base = snapshot(("A", 100.0, range(1, 11)), ("B", 30.0, range(20, 25)))
    # A shrinks to its way 5, or goes away while a fragment on way 5 stays.
    for after in (
        snapshot(("A", 0.5, [5]), ("B", 30.0, range(20, 25))),
        snapshot((None, 0.1, [5]), ("B", 30.0, range(20, 25))),
    ):
        assert diff_networks(base, after, DiffLimits())["failed"]
        assert diff_networks(after, base, DiffLimits())["failed"]  # and a fragment that grows


def test_report_lists_electrification_and_linear_track(mini):
    report = build_report(mini, "b", [], None)
    power = report["electrification"]
    assert report["counts"]["powers"] == mini.graph.powers
    assert set(power["length_km_by_source"]) == {"tag", "inferred", "unknown"}
    assert 805 in [w["way"] for w in power["unknown_ways"]]
    assert [o["way"] for o in power["odd_values"]] == [805]
    assert set(power["linear_motor_km_by_name"]) == {"大江戸線", "(unnamed)"}
    markdown = report_markdown(report)
    assert "## Electrification" in markdown and "`electrified=yes` (unreadable" in markdown


def test_report_lists_every_network_under_1_km(tmp_path):
    nodes = {1: (140.0, 40.0), 2: (140.03, 40.0), 3: (141.0, 40.0), 4: (141.001, 40.0)}
    ways = {1: ([1, 2], rail()), 2: ([3, 4], rail(gauge="1435", name="短い線"))}
    report = build_report(build_osm(tmp_path / "a.osm.pbf", nodes, ways), "b", [], None)
    small = report["small_networks"]
    assert small["count"] == 1
    [item] = small["items"]
    assert item["name"] == "短い線" and item["km"] < 1 and item["ways"] == [2]
    assert item["gauges"] == ["1435"] and item["kinds"] == ["rail"] and item["gauge_sources"] == ["tag"]
    assert "## Networks under 1.0 km under the default rules" in report_markdown(report)
