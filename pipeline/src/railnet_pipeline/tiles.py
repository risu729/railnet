"""Build the vector tiles with tippecanoe, check the asset budget and write latest.json."""

import json
import re
import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .build import BOUNDARIES_FILE, BUILD_FILE, SEGMENTS_FILE, BuildPaths

MAX_ZOOM = 12
LAYER = "track"
BOUNDARY_LAYER = "boundary"
# Uncompressed, since the tiles are written with --no-tile-compression; Workers
# compresses them in transit.
MAX_TILE_BYTES = 2 * 1024 * 1024
# tippecanoe reports each tile that it has to shrink ("tile 12/3638/1612 size is ...",
# "tile 12/3638/1612 has 200001 features, ...") before it drops or coalesces features.
_SHRUNK_TILE = re.compile(r"^tile (\d+)/(\d+)/(\d+) (?:size is|has) ", re.MULTILINE)
# Cloudflare Workers static assets on the free plan (ADR 0003).
MAX_FILES = 20_000
MAX_FILE_BYTES = 25 * 1024 * 1024


class BudgetError(RuntimeError):
    pass


class TileError(RuntimeError):
    pass


@dataclass
class Budget:
    files: int
    total_bytes: int
    largest: tuple[str, int]
    tile_files: int

    def as_dict(self) -> dict[str, Any]:
        return {
            "files": self.files,
            "total_bytes": self.total_bytes,
            "largest_file": {"path": self.largest[0], "bytes": self.largest[1]},
            "tile_files": self.tile_files,
            "max_files": MAX_FILES,
            "max_file_bytes": MAX_FILE_BYTES,
        }


def tippecanoe_command(
    work: Path,
    out_dir: Path,
    tippecanoe: str = "tippecanoe",
    max_tile_bytes: int = MAX_TILE_BYTES,
) -> list[str]:
    return [
        tippecanoe,
        f"--output-to-directory={out_dir}",
        "--no-tile-compression",
        f"--maximum-zoom={MAX_ZOOM}",
        f"--named-layer={LAYER}:{work / SEGMENTS_FILE}",
        f"--named-layer={BOUNDARY_LAYER}:{work / BOUNDARIES_FILE}",
        # Keep every boundary point at every zoom; dropping applies to points only.
        "--drop-rate=1",
        f"--maximum-tile-bytes={max_tile_bytes}",
        # Below the maximum zoom, a tile that is still too large keeps every line's
        # geometry but merges some features into their neighbours.
        "--coalesce-densest-as-needed",
        "--read-parallel",
        "--no-progress-indicator",
        "--name=railnet track",
        "--attribution=© OpenStreetMap contributors",
    ]


def shrunk_max_zoom_tiles(stderr: str) -> list[str]:
    """Tiles at the maximum zoom that tippecanoe had to shrink, from its messages."""
    return [
        f"{z}/{x}/{y}" for z, x, y in _SHRUNK_TILE.findall(stderr) if int(z) == MAX_ZOOM
    ]


def run_tippecanoe(
    paths: BuildPaths,
    build_id: str,
    tippecanoe: str = "tippecanoe",
    max_tile_bytes: int = MAX_TILE_BYTES,
) -> Path:
    """Run tippecanoe; fail when it cannot finish or leaves out features at zoom 12.

    Lower zooms may coalesce features; the maximum zoom must keep every feature, since
    it is the only zoom where each block is drawn on its own.
    """
    out_dir = paths.dist / "tiles" / build_id
    if out_dir.exists():
        shutil.rmtree(out_dir)
    out_dir.parent.mkdir(parents=True, exist_ok=True)
    command = tippecanoe_command(paths.work, out_dir, tippecanoe, max_tile_bytes)
    process = subprocess.run(command, stderr=subprocess.PIPE, text=True, check=False)
    sys.stderr.write(process.stderr)
    if process.returncode != 0:
        raise TileError(f"tippecanoe exited with status {process.returncode}")
    shrunk = sorted(set(shrunk_max_zoom_tiles(process.stderr)))
    if shrunk:
        raise TileError(
            f"tippecanoe left out features in {len(shrunk)} zoom {MAX_ZOOM} tiles: {', '.join(shrunk[:20])}"
        )
    return out_dir


def measure(dist: Path) -> Budget:
    files = [p for p in dist.rglob("*") if p.is_file()]
    sizes = [(str(p.relative_to(dist)), p.stat().st_size) for p in files]
    largest = max(sizes, key=lambda item: item[1], default=("", 0))
    tile_files = sum(1 for p in files if p.suffix == ".pbf")
    return Budget(len(files), sum(size for _, size in sizes), largest, tile_files)


def check_budget(budget: Budget) -> None:
    if budget.files > MAX_FILES:
        raise BudgetError(
            f"{budget.files} files under dist exceed the budget of {MAX_FILES}"
        )
    if budget.largest[1] > MAX_FILE_BYTES:
        raise BudgetError(
            f"{budget.largest[0]} has {budget.largest[1]} bytes, over {MAX_FILE_BYTES}"
        )


def run_tiles(
    paths: BuildPaths,
    tippecanoe: str = "tippecanoe",
    max_tile_bytes: int = MAX_TILE_BYTES,
) -> dict[str, Any]:
    """Tile the last build, check the budget, and point latest.json at the build.

    latest.json is written only when the build report passed and the budget holds,
    so a failed validation never becomes the current build.
    """
    info = json.loads((paths.work / BUILD_FILE).read_text(encoding="utf-8"))
    build_id = info["build_id"]
    if not info["ok"]:
        raise BudgetError(
            f"build {build_id} failed validation; see {paths.work / 'report.md'}"
        )
    run_tippecanoe(paths, build_id, tippecanoe, max_tile_bytes)
    budget = measure(paths.dist)
    check_budget(budget)
    latest = {"build_id": build_id, "osm_timestamp": info["osm_timestamp"]}
    (paths.dist / "latest.json").write_text(json.dumps(latest) + "\n", encoding="utf-8")
    result = {"build_id": build_id, **measure(paths.dist).as_dict()}
    (paths.work / "budget.json").write_text(
        json.dumps(result, indent=2) + "\n", encoding="utf-8"
    )
    return result
