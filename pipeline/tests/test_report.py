import copy
import dataclasses

from conftest import build_osm, rail

from railnet_pipeline.model import FLAG_FREIGHT_ONLY, FLAG_SIDING
from railnet_pipeline.report import (
    DiffLimits,
    build_report,
    diff_networks,
    network_gaps,
    network_snapshot,
    report_markdown,
)


def snapshot(*networks):
    """Networks as (name, km, way IDs)."""
    return {
        "version": 1,
        "build_id": "x",
        "rules": "default",
        "networks": [
            {"name": n, "km": km, "ways": sorted(ways)} for n, km, ways in networks
        ],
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
    assert [(c["previous"], c["current"]) for c in diff["changes"]] == [
        ("東北本線", "東北線")
    ]


def test_growth_split_merge_and_loss_fail():
    previous = snapshot(
        ("A", 100.0, range(1, 11)), ("B", 30.0, range(20, 25)), (None, 25.0, [30])
    )
    grown = diff_networks(
        previous,
        snapshot(("A", 120.0, range(1, 12)), ("B", 30.0, range(20, 25))),
        DiffLimits(),
    )
    failing = {(c["previous"], c["current"]) for c in grown["changes"] if c["fail"]}
    # A grew by 20%, and the unnamed 25 km network (way 30) is gone.
    assert failing == {("A", "A"), (None, None)}
    split = diff_networks(
        previous,
        snapshot(
            ("A", 70.0, range(1, 8)),
            ("A2", 30.0, range(8, 11)),
            ("B", 30.0, range(20, 25)),
            (None, 25.0, [30]),
        ),
        DiffLimits(),
    )
    assert {(c["previous"], c["current"]) for c in split["changes"] if c["fail"]} == {
        ("A", "A"),
        ("A", "A2"),
    }
    merged = diff_networks(
        previous,
        snapshot(("A", 130.0, [*range(1, 11), *range(20, 25)]), (None, 25.0, [30])),
        DiffLimits(),
    )
    assert {(c["previous"], c["current"]) for c in merged["changes"] if c["fail"]} == {
        ("A", "A"),
        ("B", "A"),
    }


def test_small_networks_and_accepted_changes():
    previous = snapshot(("A", 10.0, [1]))
    small = diff_networks(previous, snapshot(("A", 19.0, [1])), DiffLimits())
    assert not small["failed"] and small["changes"]
    accepted = diff_networks(
        snapshot(("A", 100.0, [1])),
        snapshot(("A", 200.0, [1])),
        DiffLimits(),
        accepted=True,
    )
    assert accepted["failed"] and accepted["accepted"]


def test_report_lists_gauges_and_main_names_per_network(mini):
    report = build_report(mini, "b", [], None)
    largest = report["networks_default_rules"]["largest"]
    # Both networks run through the dual-gauge tunnel, so each has its own gauge and
    # 海峡線 among its names.
    assert sorted(g for n in largest[:2] for g in n["gauges"]) == ["1067", "1435"]
    assert all("海峡線" in n["main_names"] for n in largest[:2])
    assert "gauge 1067" in report_markdown(report) or "gauge 1435" in report_markdown(
        report
    )


def test_report_lists_industrial_lines_with_their_networks(mini):
    build = copy.deepcopy(mini)
    siding = next(s for s in build.segments if s.way == 120)
    siding.attrs = dataclasses.replace(
        siding.attrs, flags=siding.attrs.flags | FLAG_SIDING | FLAG_FREIGHT_ONLY
    )
    siding.name = "テスト専用線"
    industrial = build_report(build, "b", [], None)["freight_sidings"]
    item = next(i for i in industrial["items"] if i["name"] == "テスト専用線")
    # Way 120 is the freight connector between the Honshu line and the tunnel.
    assert item["km"] > 0 and item["networks"][0]["name"] == "海峡線"
    assert "テスト専用線" in report_markdown(build_report(build, "b", [], None))


def test_fragments_sharing_a_way_with_a_long_network_match_themselves():
    # Way 5 is split between the long network and a short fragment, as in the build
    # of 2026-12-08, where an unchanged build failed against its own snapshot.
    same = snapshot(
        ("A", 100.0, range(1, 11)), (None, 0.1, [5]), ("B", 30.0, range(20, 25))
    )
    assert diff_networks(same, same, DiffLimits())["changes"] == []


def test_fragments_that_appear_or_go_away_next_to_a_long_network_pass():
    base = snapshot(("A", 100.0, range(1, 11)), ("B", 30.0, range(20, 25)))
    with_fragment = snapshot(
        ("A", 100.0, range(1, 11)), (None, 0.1, [5]), ("B", 30.0, range(20, 25))
    )
    assert not diff_networks(base, with_fragment, DiffLimits())["failed"]
    assert not diff_networks(with_fragment, base, DiffLimits())["failed"]
    assert diff_networks(base, with_fragment, DiffLimits())["changes"] == []
    # A 2 km piece splitting off still fails, and so does a network that goes away.
    split = snapshot(
        ("A", 98.0, range(1, 10)), ("A2", 2.0, [10]), ("B", 30.0, range(20, 25))
    )
    assert diff_networks(base, split, DiffLimits())["failed"]
    assert diff_networks(base, snapshot(("A", 100.0, range(1, 11))), DiffLimits())[
        "failed"
    ]


def test_long_networks_that_leave_only_a_fragment_still_fail():
    base = snapshot(("A", 100.0, range(1, 11)), ("B", 30.0, range(20, 25)))
    # A shrinks to its way 5, or goes away while a fragment on way 5 stays.
    for after in (
        snapshot(("A", 0.5, [5]), ("B", 30.0, range(20, 25))),
        snapshot((None, 0.1, [5]), ("B", 30.0, range(20, 25))),
    ):
        assert diff_networks(base, after, DiffLimits())["failed"]
        assert diff_networks(after, base, DiffLimits())[
            "failed"
        ]  # and a fragment that grows


def test_report_lists_electrification_and_linear_track(mini):
    report = build_report(mini, "b", [], None)
    power = report["electrification"]
    assert report["counts"]["powers"] == mini.graph.powers
    assert set(power["length_km_by_source"]) == {"tag", "inferred", "unknown"}
    assert 805 in [w["way"] for w in power["unknown_ways"]]
    assert [o["way"] for o in power["odd_values"]] == [805]
    assert set(power["linear_motor_km_by_name"]) == {"大江戸線", "(unnamed)"}
    markdown = report_markdown(report)
    assert (
        "## Electrification" in markdown and "`electrified=yes` (unreadable" in markdown
    )


def test_report_lists_every_network_under_1_km(tmp_path):
    nodes = {1: (140.0, 40.0), 2: (140.03, 40.0), 3: (141.0, 40.0), 4: (141.001, 40.0)}
    ways = {1: ([1, 2], rail()), 2: ([3, 4], rail(gauge="1435", name="短い線"))}
    report = build_report(build_osm(tmp_path / "a.osm.pbf", nodes, ways), "b", [], None)
    small = report["small_networks"]
    assert small["count"] == 1
    [item] = small["items"]
    assert item["name"] == "短い線" and item["km"] < 1 and item["ways"] == [2]
    assert (
        item["gauges"] == ["1435"]
        and item["kinds"] == ["rail"]
        and item["gauge_sources"] == ["tag"]
    )
    assert "## Networks under 1.0 km under the default rules" in report_markdown(report)


def _gap_build(tmp_path, gap_deg: float, yard_gauge: str | None = "1067"):
    """Main line 11 runs east; yard way 21 (no usage, so isolated) ends `gap_deg` north of it,
    and a 1435 mm line 31 ends 0.0002 degrees (about 22 m) south of it."""
    lat = 40.0
    nodes = {
        1: (139.99, lat),
        2: (140.01, lat),
        3: (140.0, lat + 0.01),
        4: (140.0, lat + gap_deg),
        5: (140.0, lat - 0.01),
        6: (140.0, lat - 0.0002),
    }
    ways = {
        11: ([1, 2], rail(name="本線")),
        21: ([3, 4], rail(yard_gauge, usage="", service="yard")),
        31: ([5, 6], rail("1435", name="標準軌線")),
    }
    return build_osm(tmp_path / "a.osm.pbf", nodes, ways)


def test_network_gaps_list_isolated_track_that_stops_short(tmp_path):
    build = _gap_build(tmp_path, 0.0001)  # about 11 m
    [gap] = network_gaps(build)
    assert (gap["node"], gap["way"], gap["other_way"]) == (4, 21, 11)
    assert 10 < gap["distance_m"] < 12
    assert gap["network"]["isolated"] and not gap["other_network"]["isolated"]
    assert gap["other_network"]["name"] == "本線"
    # The 1435 mm line 31 is 22 m away but cannot meet 1067 mm track, so it is not listed.
    report = build_report(build, "b", [], None)
    assert report["network_gaps"]["items"] == [gap]
    assert "## Rail ends within 50 m of another network" in report_markdown(report)


def test_network_gaps_take_unknown_gauge_as_able_to_meet(tmp_path):
    """A yard without a gauge tag may meet the 1435 mm line too, 33 m away."""
    gaps = network_gaps(_gap_build(tmp_path, 0.0001, yard_gauge=None))
    assert [(g["way"], g["other_way"]) for g in gaps] == [(21, 11), (21, 31)]


def test_network_gaps_skip_track_farther_than_the_limit(tmp_path):
    assert network_gaps(_gap_build(tmp_path, 0.0006)) == []  # about 67 m


def test_network_gaps_skip_ends_near_their_own_network(tmp_path):
    """A siding of the main line that stops 11 m from it is in the same network."""
    lat = 40.0
    nodes = {1: (139.99, lat), 2: (140.01, lat), 3: (140.0, lat + 0.0001)}
    ways = {11: ([1, 2], rail(name="本線")), 12: ([2, 3], rail(service="siding"))}
    assert network_gaps(build_osm(tmp_path / "a.osm.pbf", nodes, ways)) == []


def test_network_gaps_skip_suspended_track(tmp_path):
    lat = 40.0
    nodes = {
        1: (139.99, lat),
        2: (140.01, lat),
        3: (140.0, lat + 0.01),
        4: (140.0, lat + 0.0001),
    }
    ways = {
        11: ([1, 2], rail(name="本線")),
        21: ([3, 4], {"railway": "disused", "gauge": "1067", "usage": "main"}),
    }
    assert network_gaps(build_osm(tmp_path / "a.osm.pbf", nodes, ways)) == []


def test_network_gaps_pair_dual_gauge_track_by_the_gauge_that_meets(tmp_path):
    """A 1067 mm yard stops 11 m from dual-gauge track 11, which a long 1435 mm line 12
    continues. Only the 1067 mm network of way 11 is listed, not the 1435 mm one."""
    lat = 40.0
    nodes = {
        1: (139.99, lat),
        2: (140.0, lat),
        7: (140.1, lat),
        3: (139.995, lat + 0.01),
        4: (139.995, lat + 0.0001),
    }
    ways = {
        11: ([1, 2], rail("1067;1435", name="三線軌条")),
        12: ([2, 7], rail("1435", name="標準軌線")),
        21: ([3, 4], rail("1067", usage="", service="yard")),
    }
    [gap] = network_gaps(build_osm(tmp_path / "a.osm.pbf", nodes, ways))
    assert (gap["way"], gap["other_way"]) == (21, 11)
    assert gap["other_network"]["name"] == "三線軌条" and gap["other_network"]["km"] < 1


def test_network_gaps_count_each_gauge_of_dual_gauge_track(tmp_path):
    """Dual-gauge ways 41 and 43 share a 1435 mm network through way 42, but their 1067 mm
    networks are separate. The end of way 41 stops 11 m from way 43, so that pair is listed."""
    lat = 40.0
    nodes = {
        11: (140.0, lat + 0.0001),
        12: (140.0, lat + 0.01),
        13: (140.02, lat + 0.01),
        14: (140.02, lat),
        15: (139.99, lat),
    }
    ways = {
        41: ([11, 12], rail("1067;1435", name="甲線")),
        42: ([12, 13], rail("1435", name="標準軌線")),
        43: ([13, 14, 15], rail("1067;1435", name="乙線")),
    }
    [gap] = network_gaps(build_osm(tmp_path / "a.osm.pbf", nodes, ways))
    assert (gap["node"], gap["way"], gap["other_way"]) == (11, 41, 43)
    assert 10 < gap["distance_m"] < 12
