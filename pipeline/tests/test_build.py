import json
import re
import shutil
from pathlib import Path

import pytest
from conftest import EXPECTED, MINI, OVERRIDES, block_of_way, rail, write_osm

from railnet_pipeline.build import (
    BOUNDARIES_FILE,
    BUILD_FILE,
    NETWORKS_FILE,
    SEGMENTS_FILE,
    BuildPaths,
    run_build,
)
from railnet_pipeline.cli import main
from railnet_pipeline.graphbin import read_graph_dir
from railnet_pipeline.report import DiffLimits
from railnet_pipeline.tiles import (
    MAX_FILES,
    BudgetError,
    TileError,
    measure,
    run_tiles,
    shrunk_max_zoom_tiles,
    tippecanoe_command,
)


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    root = tmp_path_factory.mktemp("build")
    paths = BuildPaths(root / "dist", root / "work")
    report = run_build(MINI, paths, OVERRIDES, [EXPECTED])
    return paths, report


def test_build_outputs(built):
    paths, report = built
    assert report["ok"]
    build_id = report["build_id"]
    assert re.fullmatch(r"20261208T120000Z-[0-9a-f]{8}", build_id)
    meta, graph = read_graph_dir(paths.graph_dir(build_id))
    assert (
        meta["build_id"] == build_id and meta["osm_timestamp"] == "2026-12-08T12:00:00Z"
    )
    assert meta["kinds"] == [
        "rail",
        "narrow_gauge",
        "subway",
        "light_rail",
        "tram",
        "monorail",
        "funicular",
    ]
    records = (paths.work / SEGMENTS_FILE).read_bytes().split(b"\x1e")[1:]
    features = [json.loads(r) for r in records]
    # One feature per block, way name and train protection, with the segments merged.
    assert len(features) < report["counts"]["segments"]
    assert {f["properties"]["block"] for f in features} == set(range(graph.nblocks))
    keys = [
        (
            f["properties"]["block"],
            f["properties"].get("name"),
            f["properties"].get("protection"),
        )
        for f in features
    ]
    assert len(keys) == len(set(keys))
    for feature in features:
        props = feature["properties"]
        assert set(props) <= {
            "block",
            "kind",
            "status",
            "flags",
            "multi_gauge",
            "name",
            "protection",
        }
        assert props["multi_gauge"] == (
            1 if len(graph.gauge_keys(props["block"])) > 1 else 0
        )
    assert (
        sum(f["properties"]["multi_gauge"] for f in features) == 1
    )  # the tunnel, way 110
    assert (
        (paths.work / "report.md")
        .read_text(encoding="utf-8")
        .startswith("# Data build report")
    )
    assert report["near_misses"]["count"] == 1
    assert report["override_problems"] == []
    assert (
        json.loads((paths.work / NETWORKS_FILE).read_text(encoding="utf-8"))["build_id"]
        == build_id
    )
    assert report["gauge"]["length_km_by_source"]["inferred"] > 0


def test_build_is_reproducible(built, tmp_path):
    _, report = built
    again = run_build(
        MINI, BuildPaths(tmp_path / "dist", tmp_path / "work"), OVERRIDES, [EXPECTED]
    )
    assert again["build_id"] == report["build_id"]


def test_tiles_budget_and_latest(built):
    paths, report = built
    if shutil.which("tippecanoe") is None:
        pytest.fail(
            "tippecanoe is not on PATH; run the tests through mise (`mise run //pipeline:test`)"
        )
    result = run_tiles(paths)
    tiles = paths.dist / "tiles" / report["build_id"]
    assert (tiles / "12").is_dir() and not (tiles / "13").exists()
    assert any(tiles.rglob("*.pbf"))
    latest = json.loads((paths.dist / "latest.json").read_text(encoding="utf-8"))
    assert latest == {
        "build_id": report["build_id"],
        "osm_timestamp": "2026-12-08T12:00:00Z",
    }
    assert result["files"] == measure(paths.dist).files <= MAX_FILES
    pbf = next(tiles.rglob("*.pbf")).read_bytes()
    assert pbf[:2] != b"\x1f\x8b", "tiles must not be gzip-compressed"
    layers = json.loads(
        json.loads((tiles / "metadata.json").read_text(encoding="utf-8"))["json"]
    )["vector_layers"]
    assert {layer["id"]: layer["fields"] for layer in layers} == {
        "track": {
            "block": "Number",
            "flags": "Number",
            "kind": "String",
            "multi_gauge": "Number",
            "name": "String",
            "protection": "String",
            "status": "Number",
        },
        "boundary": {"link": "Number"},
    }


def test_merged_lines(mini):
    """函館本線 (ways 130, 131, 132) is one block split at nodes 16, 17, 18 and 19; its
    feature is one line from node 13 to node 20."""
    from railnet_pipeline.build import segment_features

    block = block_of_way(mini, 130)
    (feature,) = [
        f for f in segment_features(mini) if f["properties"]["block"] == block
    ]
    assert feature["geometry"]["type"] == "LineString"
    assert feature["geometry"]["coordinates"][0] == [140.1, 41.0]
    assert feature["geometry"]["coordinates"][-1] == [140.2, 41.0]


def test_tippecanoe_command():
    work = Path("work")
    command = tippecanoe_command(work, work)
    assert "--no-tile-compression" in command and "--maximum-zoom=12" in command
    assert "--named-layer=track:work/segments.geojsonseq" in command
    assert (
        "--named-layer=boundary:work/boundaries.geojsonseq" in command
        and "--drop-rate=1" in command
    )
    assert (
        "--maximum-tile-bytes=2097152" in command
        and "--coalesce-densest-as-needed" in command
    )
    assert "--quiet" not in command and "--drop-densest-as-needed" not in command


def test_shrunk_tiles_are_found_in_tippecanoe_messages():
    stderr = (
        "tile 11/1821/767 size is 501 with detail 12, >300    \n"
        "Going to try keeping the sparsest 59.88% of the features to make it fit\n"
        "tile 12/3642/1535 size is 381 with detail 12, >300    \n"
        "tile 12/3642/1536 has 200001 features, >200000    \n"
    )
    assert shrunk_max_zoom_tiles(stderr) == ["12/3642/1535", "12/3642/1536"]


def test_tiles_fail_when_zoom_12_loses_features(tmp_path):
    """100 parallel lines with long names, 22 m apart: with a 4000-byte tile limit
    tippecanoe has to coalesce features even at zoom 12."""
    if shutil.which("tippecanoe") is None:
        pytest.fail(
            "tippecanoe is not on PATH; run the tests through mise (`mise run //pipeline:test`)"
        )
    paths = BuildPaths(tmp_path / "dist", tmp_path / "work")
    paths.work.mkdir(parents=True)
    with (paths.work / SEGMENTS_FILE).open("w", encoding="utf-8") as stream:
        for i in range(100):
            line = [[140.0, 40.0 + i * 0.0002], [140.01, 40.0 + i * 0.0002]]
            properties = {
                "block": i,
                "kind": "rail",
                "status": 0,
                "flags": 0,
                "multi_gauge": 0,
            }
            feature = {
                "type": "Feature",
                "geometry": {"type": "LineString", "coordinates": line},
                "properties": {**properties, "name": f"line {i:03d} " + "x" * 40},
            }
            stream.write("\x1e" + json.dumps(feature) + "\n")
    (paths.work / BOUNDARIES_FILE).write_text("", encoding="utf-8")
    info = {"build_id": "test", "osm_timestamp": "2026-12-08T12:00:00Z", "ok": True}
    (paths.work / BUILD_FILE).write_text(json.dumps(info), encoding="utf-8")
    with pytest.raises(TileError, match="zoom 12 tiles"):
        run_tiles(paths, max_tile_bytes=4000)
    assert not (paths.dist / "latest.json").exists()
    assert run_tiles(paths)["build_id"] == "test"


def test_failed_build_is_not_published(tmp_path):
    paths = BuildPaths(tmp_path / "dist", tmp_path / "work")
    run_build(MINI, paths, OVERRIDES, [EXPECTED])
    info = json.loads((paths.work / BUILD_FILE).read_text())
    (paths.work / BUILD_FILE).write_text(json.dumps({**info, "ok": False}))
    with pytest.raises(BudgetError):
        run_tiles(paths)
    assert not (paths.dist / "latest.json").exists()


def test_previous_build_diff(built, tmp_path):
    paths, report = built
    previous = paths.work / NETWORKS_FILE
    same = run_build(
        MINI,
        BuildPaths(tmp_path / "a", tmp_path / "wa"),
        OVERRIDES,
        [EXPECTED],
        previous=previous,
    )
    assert same["previous"]["changes"] == [] and same["ok"]
    assert same["previous"]["previous_build_id"] == report["build_id"]
    # Without the overrides the force-joined U線/V線 network splits, and 大江戸線 is no
    # longer linear-motor track.
    changed = run_build(
        MINI, BuildPaths(tmp_path / "b", tmp_path / "wb"), None, [], previous=previous
    )
    assert (
        changed["previous"]["failed"] is False
    )  # all fixture networks are below 20 km
    strict = DiffLimits(0.1, 0.5)
    failed = run_build(
        MINI,
        BuildPaths(tmp_path / "c", tmp_path / "wc"),
        None,
        [],
        previous=previous,
        limits=strict,
    )
    assert failed["previous"]["failed"] and not failed["ok"]
    assert "FAIL U線 3.374 km -> U線 1.689 km" in (
        tmp_path / "wc" / "report.md"
    ).read_text(encoding="utf-8")
    accepted = run_build(
        MINI,
        BuildPaths(tmp_path / "d", tmp_path / "wd"),
        None,
        [],
        previous=previous,
        limits=strict,
        accept_changes=True,
    )
    assert (
        accepted["previous"]["failed"]
        and accepted["previous"]["accepted"]
        and accepted["ok"]
    )


def test_odd_gauges_and_unused_overrides_in_a_full_build(tmp_path):
    lat = 40.0
    nodes = {i: (140.0 + 0.01 * i, lat) for i in range(1, 7)}
    ways = {
        11: ([1, 2], rail("1,067")),
        12: ([2, 3], rail("narrow")),
        13: ([3, 4], rail("1067;foo")),
        14: ([4, 5], rail(" 1067 mm ")),
        15: ([5, 6], rail("0")),
    }
    source = write_osm(tmp_path / "odd.osm.pbf", nodes, ways)
    paths = BuildPaths(tmp_path / "dist", tmp_path / "work")
    report = run_build(source, paths, None, [])
    assert report["ok"]
    odd = {o["way"]: o["value"] for o in report["gauge"]["odd_values"]}
    assert odd == {11: "1,067", 12: "narrow", 13: "1067;foo", 15: "0"}
    meta, _ = read_graph_dir(paths.graph_dir(report["build_id"]))
    assert meta["gauges"] == [
        "1067"
    ]  # the unreadable ones are inferred from way 13 and 14
    markdown = (paths.work / "report.md").read_text(encoding="utf-8")
    assert "`1,067` (unreadable" in markdown
    overrides = tmp_path / "overrides.yaml"
    overrides.write_text(
        "- way: 99\n  gauge: '1067'\n  source: https://example.com/x\n",
        encoding="utf-8",
    )
    failing = run_build(
        source, BuildPaths(tmp_path / "dist2", tmp_path / "work2"), overrides, []
    )
    assert not failing["ok"] and failing["override_problems"] == [
        "way 99: not in the extract"
    ]
    overrides.write_text(
        "- name: 無い線\n  linear_motor: true\n  source: https://example.com/x\n",
        encoding="utf-8",
    )
    failing = run_build(
        source, BuildPaths(tmp_path / "dist3", tmp_path / "work3"), overrides, []
    )
    assert failing["override_problems"] == [
        "name 無い線: no included way or its route relation has this name"
    ]


def test_cli(tmp_path, capsys):
    args = ["--dist", str(tmp_path / "dist"), "--work", str(tmp_path / "work")]
    code = main(
        [
            "build",
            str(MINI),
            "--overrides",
            str(OVERRIDES),
            "--expected",
            str(EXPECTED),
            *args,
        ]
    )
    assert code == 0
    assert "pass" in capsys.readouterr().out
    failing = tmp_path / "failing.yaml"
    failing.write_text(
        "checks:\n  - name: wrong\n    same: [津軽線, 高浜線]\n", encoding="utf-8"
    )
    assert (
        main(["build", str(MINI), "--no-overrides", "--expected", str(failing), *args])
        == 1
    )
    assert main(["budget", *args]) == 0
    assert (
        main(
            [
                "build",
                str(MINI),
                "--overrides",
                str(OVERRIDES),
                "--expected",
                str(EXPECTED),
                *args,
            ]
        )
        == 0
    )
    previous = str(
        shutil.copy(tmp_path / "work" / NETWORKS_FILE, tmp_path / "previous.json")
    )
    code = main(
        [
            "build",
            str(MINI),
            "--no-overrides",
            "--expected",
            str(EXPECTED),
            "--previous",
            previous,
            *args,
        ]
    )
    assert code == 1  # the fixture expectations need the fixture overrides
    strict = ["--min-network-km", "0.5", "--previous", previous]
    assert (
        main(
            [
                "build",
                str(MINI),
                "--no-overrides",
                "--expected",
                str(failing),
                *strict,
                *args,
            ]
        )
        == 1
    )
    assert (
        main(
            [
                "build",
                str(MINI),
                "--overrides",
                str(OVERRIDES),
                "--expected",
                str(EXPECTED),
                *strict,
                *args,
            ]
        )
        == 0
    )
    no_overrides = [
        "build",
        str(MINI),
        "--no-overrides",
        "--expected",
        str(EXPECTED),
        *strict,
        *args,
    ]
    assert (
        main([*no_overrides, "--accept-changes"]) == 1
    )  # expected connectivity still fails


def test_train_protection_feature(mini):
    """Way 102 has railway:atc=DS and railway:ats=no: its feature says atc:DS only."""
    from railnet_pipeline.build import segment_features

    block = block_of_way(mini, 102)
    protections = {
        f["properties"].get("protection")
        for f in segment_features(mini)
        if f["properties"]["block"] == block
    }
    assert "atc:DS" in protections
    assert not any("ats" in (p or "") for p in protections)
