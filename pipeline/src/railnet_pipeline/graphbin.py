"""Write and read graph.meta.json and graph.bin (docs/connectivity.md#公開するファイル)."""

import json
import struct
from array import array
from pathlib import Path
from typing import Any

from .model import GRAPH_MAGIC, GRAPH_VERSION, Graph

HEADER = struct.Struct("<4sIII")


def _le(values: array) -> bytes:
    if struct.pack("=H", 1) != struct.pack("<H", 1):
        values = array(values.typecode, values)
        values.byteswap()
    return values.tobytes()


def encode_graph(graph: Graph) -> bytes:
    n = graph.nblocks
    columns = [
        graph.block_gauges,
        graph.block_power,
        graph.block_name,
        graph.block_length,
        graph.block_bbox,
        graph.block_kind,
        graph.block_status,
        graph.block_flags,
    ]
    if any(len(column) != n for column in columns):
        raise ValueError("block columns differ in length")
    parts = [
        HEADER.pack(GRAPH_MAGIC, GRAPH_VERSION, n, len(graph.links)),
        _le(array("I", graph.block_gauges)),
        _le(array("I", graph.block_power)),
        _le(array("I", graph.block_name)),
        _le(array("f", graph.block_length)),
        _le(array("f", [v for box in graph.block_bbox for v in box])),
        bytes(graph.block_kind),
        bytes(graph.block_status),
        bytes(graph.block_flags),
        bytes(-3 * n % 4),
        _le(array("I", [block for link in graph.links for block in link])),
    ]
    return b"".join(parts)


def graph_meta(graph: Graph, build_id: str, osm_timestamp: str) -> dict[str, Any]:
    return {
        "version": GRAPH_VERSION,
        "build_id": build_id,
        "osm_timestamp": osm_timestamp,
        "gauges": graph.gauges,
        "powers": graph.powers,
        "kinds": graph.kinds,
        "names": graph.names,
        "nblocks": graph.nblocks,
        "nlinks": len(graph.links),
    }


def meta_bytes(meta: dict[str, Any]) -> bytes:
    return (json.dumps(meta, ensure_ascii=False, indent=2) + "\n").encode()


def decode_graph(meta: dict[str, Any], data: bytes) -> Graph:
    """A reader that follows the published format; used by tests and the build report."""
    if len(data) < HEADER.size:
        raise ValueError("graph.bin is shorter than its header")
    magic, version, n, nlinks = HEADER.unpack_from(data)
    if magic != GRAPH_MAGIC or version != GRAPH_VERSION:
        raise ValueError(
            f"not a version {GRAPH_VERSION} graph.bin: {magic!r} {version}"
        )
    if meta["version"] != version or meta["nblocks"] != n or meta["nlinks"] != nlinks:
        raise ValueError("graph.meta.json does not match graph.bin")
    padding = -3 * n % 4
    expected = HEADER.size + 32 * n + 3 * n + padding + 8 * nlinks
    if len(data) != expected:
        raise ValueError(f"graph.bin has {len(data)} bytes, expected {expected}")
    offset = HEADER.size

    def take(typecode: str, count: int) -> list:
        nonlocal offset
        values = array(typecode)
        size = values.itemsize * count
        values.frombytes(data[offset : offset + size])
        if struct.pack("=H", 1) != struct.pack("<H", 1):
            values.byteswap()
        offset += size
        return values.tolist()

    graph = Graph(
        gauges=list(meta["gauges"]),
        powers=list(meta["powers"]),
        kinds=list(meta["kinds"]),
        names=list(meta["names"]),
    )
    graph.block_gauges = take("I", n)
    graph.block_power = take("I", n)
    graph.block_name = take("I", n)
    graph.block_length = take("f", n)
    flat_bbox = take("f", 4 * n)
    graph.block_bbox = [tuple(flat_bbox[i : i + 4]) for i in range(0, 4 * n, 4)]
    graph.block_kind = take("B", n)
    graph.block_status = take("B", n)
    graph.block_flags = take("B", n)
    if any(data[offset : offset + padding]):
        raise ValueError("graph.bin padding is not zero")
    offset += padding
    flat = take("I", 2 * nlinks)
    graph.links = list(zip(flat[0::2], flat[1::2], strict=True))
    if any(b >= n for b in flat):
        raise ValueError("graph.bin links refer to missing blocks")
    return graph


def read_graph_dir(directory: Path) -> tuple[dict[str, Any], Graph]:
    meta = json.loads((directory / "graph.meta.json").read_text(encoding="utf-8"))
    return meta, decode_graph(meta, (directory / "graph.bin").read_bytes())
