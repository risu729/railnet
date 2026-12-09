from pathlib import Path

import pytest

from senro_pipeline.extract import extract
from senro_pipeline.graph import BuildResult, build_graph
from senro_pipeline.overrides import load_overrides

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
