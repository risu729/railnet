from datetime import UTC, datetime
from pathlib import Path

import osmium
import pytest

from railnet_pipeline.extract import extract
from railnet_pipeline.graph import BuildResult, build_graph
from railnet_pipeline.overrides import load_overrides, parse_overrides

FIXTURES = Path(__file__).resolve().parents[2] / "tests" / "fixtures"
MINI = FIXTURES / "mini.osm"
OVERRIDES = FIXTURES / "overrides.yaml"
EXPECTED = FIXTURES / "expected.yaml"
EXPECTED_GRAPH = FIXTURES / "expected-graph"


@pytest.fixture(scope="session")
def mini() -> BuildResult:
    overrides = load_overrides(OVERRIDES)
    return build_graph(extract(MINI, set(overrides.ways)), overrides)


def block_of_way(build: BuildResult, way: int) -> int:
    blocks = {s.block for s in build.segments if s.way == way}
    assert len(blocks) == 1, f"way {way} spans blocks {blocks}"
    return blocks.pop()


Node = tuple[float, float] | tuple[float, float, dict[str, str]]
STAMP = datetime(2026, 12, 1, tzinfo=UTC)


Member = tuple[str, int, str]


def write_osm(
    path: Path,
    nodes: dict[int, Node],
    ways: dict[int, tuple[list[int], dict[str, str]]],
    relations: dict[int, tuple[list[Member], dict[str, str]]] | None = None,
) -> Path:
    """Write a small OSM file: nodes are (lon, lat[, tags]), ways (node IDs, tags),
    relations (members as (type, ID, role), tags)."""
    writer = osmium.SimpleWriter(str(path), overwrite=True)
    try:
        for node_id, (lon, lat, *rest) in sorted(nodes.items()):
            tags = rest[0] if rest else {}
            writer.add_node(
                osmium.osm.mutable.Node(
                    id=node_id,
                    version=1,
                    timestamp=STAMP,
                    location=(lon, lat),
                    tags=tags,
                )
            )
        for way_id, (refs, tags) in sorted(ways.items()):
            writer.add_way(
                osmium.osm.mutable.Way(
                    id=way_id, version=1, timestamp=STAMP, nodes=refs, tags=tags
                )
            )
        for relation_id, (members, tags) in sorted((relations or {}).items()):
            writer.add_relation(
                osmium.osm.mutable.Relation(
                    id=relation_id,
                    version=1,
                    timestamp=STAMP,
                    members=members,
                    tags=tags,
                )
            )
    finally:
        writer.close()
    return path


def build_osm(
    path: Path,
    nodes: dict[int, Node],
    ways: dict[int, tuple[list[int], dict[str, str]]],
    overrides: list[dict] | None = None,
    relations: dict[int, tuple[list[Member], dict[str, str]]] | None = None,
) -> BuildResult:
    parsed = parse_overrides(overrides or [])
    return build_graph(
        extract(write_osm(path, nodes, ways, relations), set(parsed.ways)), parsed
    )


def rail(gauge: str | None = "1067", **tags: str) -> dict[str, str]:
    """A rail way; `usage=main` unless given, so that it is never isolated track.
    Pass `usage=""` for a way without `usage`."""
    tags = {"usage": "main", **tags}
    if not tags["usage"]:
        del tags["usage"]
    return {"railway": "rail", **({"gauge": gauge} if gauge else {}), **tags}
