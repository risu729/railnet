import json
import re
import shutil

import pytest
from conftest import EXPECTED, MINI, OVERRIDES

from senro_pipeline.build import BUILD_FILE, SEGMENTS_FILE, BuildPaths, run_build
from senro_pipeline.cli import main
from senro_pipeline.graphbin import read_graph_dir
from senro_pipeline.report import DiffLimits
from senro_pipeline.tiles import MAX_FILES, BudgetError, measure, run_tiles, tippecanoe_command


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
    assert meta["build_id"] == build_id and meta["osm_timestamp"] == "2026-12-08T12:00:00Z"
    assert meta["kinds"] == ["rail", "narrow_gauge", "subway", "light_rail", "tram", "monorail"]
    records = (paths.work / SEGMENTS_FILE).read_bytes().split(b"\x1e")[1:]
    features = [json.loads(r) for r in records]
    assert len(features) == report["counts"]["segments"]
    for feature in features:
        props = feature["properties"]
        assert set(props) <= {"block", "kind", "status", "flags", "name"}
        assert 0 <= props["block"] < graph.nblocks
    assert (paths.work / "report.md").read_text(encoding="utf-8").startswith("# Data build report")
    assert report["near_misses"]["count"] == 1
    assert report["gauge"]["length_km_by_source"]["inferred"] > 0


def test_build_is_reproducible(built, tmp_path):
    _, report = built
    again = run_build(MINI, BuildPaths(tmp_path / "dist", tmp_path / "work"), OVERRIDES, [EXPECTED])
    assert again["build_id"] == report["build_id"]


def test_tiles_budget_and_latest(built):
    paths, report = built
    if shutil.which("tippecanoe") is None:
        pytest.fail("tippecanoe is not on PATH; run the tests through mise (`mise run //pipeline:test`)")
    result = run_tiles(paths)
    tiles = paths.dist / "tiles" / report["build_id"]
    assert (tiles / "12").is_dir() and not (tiles / "13").exists()
    assert any(tiles.rglob("*.pbf"))
    latest = json.loads((paths.dist / "latest.json").read_text(encoding="utf-8"))
    assert latest == {"build_id": report["build_id"], "osm_timestamp": "2026-12-08T12:00:00Z"}
    assert result["files"] == measure(paths.dist).files <= MAX_FILES
    pbf = next(tiles.rglob("*.pbf")).read_bytes()
    assert pbf[:2] != b"\x1f\x8b", "tiles must not be gzip-compressed"


def test_tippecanoe_command():
    command = tippecanoe_command(MINI, MINI)
    assert "--no-tile-compression" in command and "--maximum-zoom=12" in command and "--layer=track" in command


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
    previous = paths.graph_dir(report["build_id"])
    same = run_build(MINI, BuildPaths(tmp_path / "a", tmp_path / "wa"), OVERRIDES, [EXPECTED], previous=previous)
    assert same["previous"]["changes"] == [] and same["ok"]
    # Without the overrides the force-joined U線/V線 network loses V線, and the
    # tow-only connector no longer exists as a separate flag.
    changed = run_build(MINI, BuildPaths(tmp_path / "b", tmp_path / "wb"), None, [], previous=previous)
    assert changed["previous"]["failed"] is False  # all fixture networks are below 20 km
    strict = run_build(
        MINI,
        BuildPaths(tmp_path / "c", tmp_path / "wc"),
        None,
        [],
        previous=previous,
        limits=DiffLimits(0.1, 0.5),
    )
    assert strict["previous"]["failed"] and not strict["ok"]


def test_cli(tmp_path, capsys):
    args = ["--dist", str(tmp_path / "dist"), "--work", str(tmp_path / "work")]
    code = main(["build", str(MINI), "--overrides", str(OVERRIDES), "--expected", str(EXPECTED), *args])
    assert code == 0
    assert "pass" in capsys.readouterr().out
    failing = tmp_path / "failing.yaml"
    failing.write_text("checks:\n  - name: wrong\n    same: [津軽線, 高浜線]\n", encoding="utf-8")
    assert main(["build", str(MINI), "--no-overrides", "--expected", str(failing), *args]) == 1
    assert main(["budget", *args]) == 0
