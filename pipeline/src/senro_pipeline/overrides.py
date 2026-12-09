"""Load and validate data/overrides.yaml (docs/data.md#overrides)."""

from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import urlsplit

import yaml

from .model import PSEUDO_GAUGES, STATUS_ACTIVE, STATUS_SUSPENDED
from .tags import parse_gauge

STATUSES = {"active": STATUS_ACTIVE, "suspended": STATUS_SUSPENDED}
WAY_FIELDS = {"gauge", "status", "tow_only"}
ALLOWED_KEYS = {"way", "node", "nodes", "force_join", "force_split", "source", "note"} | WAY_FIELDS


class OverrideError(ValueError):
    pass


@dataclass
class WayOverride:
    gauges: frozenset[str] | None = None
    status: int | None = None
    tow_only: bool | None = None
    sources: list[str] = field(default_factory=list)


@dataclass
class Overrides:
    ways: dict[int, WayOverride] = field(default_factory=dict)
    joins: list[tuple[int, int]] = field(default_factory=list)
    splits: set[int] = field(default_factory=set)


def _check_source(value: object, where: str) -> str:
    if not isinstance(value, str):
        raise OverrideError(f"{where}: `source` is required and must be a URL")
    parts = urlsplit(value)
    if parts.scheme not in ("https", "http") or not parts.netloc or " " in value:
        raise OverrideError(f"{where}: `source` must be an http(s) URL, got {value!r}")
    return value


def _check_id(value: object, where: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
        raise OverrideError(f"{where}: OSM IDs must be positive integers, got {value!r}")
    return value


def _parse_gauge(value: object, where: str) -> frozenset[str]:
    if isinstance(value, int) and not isinstance(value, bool):
        value = str(value)
    if not isinstance(value, str):
        raise OverrideError(f'{where}: `gauge` must be a string such as "1067;1435"')
    pseudo = value.strip()
    if pseudo in PSEUDO_GAUGES:
        return frozenset({pseudo})
    gauges = parse_gauge(value)
    if gauges is None or len(gauges) != len(value.split(";")):
        raise OverrideError(f"{where}: cannot parse gauge {value!r}")
    return gauges


def parse_overrides(data: object, origin: str = "overrides") -> Overrides:
    """Validate the parsed YAML and return the overrides.

    The file is a list of entries. Each entry has exactly one of `way` (an ID or a
    list of IDs, with `gauge`, `status` or `tow_only`), `nodes` (two node IDs, with
    `force_join: true`) or `node` (one node ID, with `force_split: true`), plus a
    required `source` URL and an optional `note`.
    """
    result = Overrides()
    if data is None:
        return result
    if not isinstance(data, list):
        raise OverrideError(f"{origin}: expected a list of entries")
    for index, entry in enumerate(data):
        where = f"{origin}[{index}]"
        if not isinstance(entry, dict):
            raise OverrideError(f"{where}: expected a mapping")
        unknown = set(entry) - ALLOWED_KEYS
        if unknown:
            raise OverrideError(f"{where}: unknown keys {sorted(unknown)}")
        source = _check_source(entry.get("source"), where)
        targets = [key for key in ("way", "node", "nodes") if key in entry]
        if len(targets) != 1:
            raise OverrideError(f"{where}: needs exactly one of `way`, `node` or `nodes`")
        if "way" in entry:
            if "force_join" in entry or "force_split" in entry:
                raise OverrideError(f"{where}: force_join and force_split take node IDs")
            if not WAY_FIELDS & set(entry):
                raise OverrideError(f"{where}: a way entry sets gauge, status or tow_only")
            ids = entry["way"] if isinstance(entry["way"], list) else [entry["way"]]
            if not ids:
                raise OverrideError(f"{where}: `way` is empty")
            for way_id in ids:
                way = result.ways.setdefault(_check_id(way_id, where), WayOverride())
                if "gauge" in entry:
                    way.gauges = _parse_gauge(entry["gauge"], where)
                if "status" in entry:
                    if entry["status"] not in STATUSES:
                        raise OverrideError(f"{where}: status must be active or suspended")
                    way.status = STATUSES[entry["status"]]
                if "tow_only" in entry:
                    if not isinstance(entry["tow_only"], bool):
                        raise OverrideError(f"{where}: tow_only must be true or false")
                    way.tow_only = entry["tow_only"]
                way.sources.append(source)
        elif "nodes" in entry:
            nodes = entry["nodes"]
            if entry.get("force_join") is not True or set(entry) & (WAY_FIELDS | {"force_split"}):
                raise OverrideError(f"{where}: `nodes` takes `force_join: true` only")
            if not isinstance(nodes, list) or len(nodes) != 2 or nodes[0] == nodes[1]:
                raise OverrideError(f"{where}: force_join needs two distinct node IDs")
            result.joins.append((_check_id(nodes[0], where), _check_id(nodes[1], where)))
        else:
            if entry.get("force_split") is not True or set(entry) & (WAY_FIELDS | {"force_join"}):
                raise OverrideError(f"{where}: `node` takes `force_split: true` only")
            result.splits.add(_check_id(entry["node"], where))
    return result


def load_overrides(path: Path | None) -> Overrides:
    if path is None:
        return Overrides()
    with path.open(encoding="utf-8") as stream:
        return parse_overrides(yaml.safe_load(stream), str(path))
