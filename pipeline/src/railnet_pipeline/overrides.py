"""Load and validate data/overrides.yaml (docs/data.md#補正)."""

from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import urlsplit

import yaml

from .model import PSEUDO_GAUGES, STATUS_ACTIVE, STATUS_SUSPENDED
from .tags import parse_gauge

STATUSES = {"active": STATUS_ACTIVE, "suspended": STATUS_SUSPENDED}
WAY_FIELDS = {"gauge", "status", "linear_motor", "freight_only", "label"}
NODE_FIELDS = {"force_join", "force_split", "split_ways"}
ALLOWED_KEYS = (
    {"way", "name", "node", "nodes", "source", "note"} | WAY_FIELDS | NODE_FIELDS
)


class OverrideError(ValueError):
    pass


@dataclass
class WayOverride:
    gauges: frozenset[str] | None = None
    status: int | None = None
    linear_motor: bool | None = None
    freight_only: bool | None = None
    # A name for track that OSM leaves unnamed, shown where the way's `name` would be.
    label: str | None = None
    sources: list[str] = field(default_factory=list)


@dataclass
class Overrides:
    ways: dict[int, WayOverride] = field(default_factory=dict)
    # `name` entries: ways whose `name` tag, or the name of a route relation they are
    # in, is one of these are linear-motor track.
    linear_names: dict[str, list[str]] = field(default_factory=dict)
    joins: list[tuple[int, int]] = field(default_factory=list)
    # force_split node -> the ways that pass through it and are cut there too
    splits: dict[int, frozenset[int]] = field(default_factory=dict)


def _check_source(value: object, where: str) -> str:
    if not isinstance(value, str):
        raise OverrideError(f"{where}: `source` is required and must be a URL")
    parts = urlsplit(value)
    if parts.scheme not in ("https", "http") or not parts.netloc or " " in value:
        raise OverrideError(f"{where}: `source` must be an http(s) URL, got {value!r}")
    return value


def _check_id(value: object, where: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
        raise OverrideError(
            f"{where}: OSM IDs must be positive integers, got {value!r}"
        )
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


def _check_bool(entry: dict, key: str, where: str) -> bool:
    value = entry[key]
    if not isinstance(value, bool):
        raise OverrideError(f"{where}: {key} must be true or false")
    return value


def _set(way: WayOverride, name: str, value: object, way_id: int, where: str) -> None:
    """Set one field of a way override; two entries that disagree are an error."""
    current = getattr(way, name)
    if current is not None and current != value:
        raise OverrideError(
            f"{where}: way {way_id} already has a different {name} from another entry"
        )
    setattr(way, name, value)


def parse_overrides(data: object, origin: str = "overrides") -> Overrides:
    """Validate the parsed YAML and return the overrides.

    The file is a list of entries. Each entry has exactly one of `way` (an ID or a
    list of IDs, with `gauge`, `status`, `linear_motor`, `freight_only` or `label`), `name` (a
    way `name` tag or a list of them, with `linear_motor: true`), `nodes` (two
    node IDs, with `force_join: true`) or `node` (one node ID, with
    `force_split: true` and optionally `split_ways`, the ways passing through the node
    that are cut there too), plus a required `source` URL and an optional `note`.
    Entries that set one field of a way to different values, and a node that is both
    force-joined and force-split, are errors.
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
        targets = [key for key in ("way", "name", "node", "nodes") if key in entry]
        if len(targets) != 1:
            raise OverrideError(
                f"{where}: needs exactly one of `way`, `name`, `node` or `nodes`"
            )
        if "name" in entry:
            if entry.get("linear_motor") is not True or set(entry) & (
                (WAY_FIELDS | NODE_FIELDS) - {"linear_motor"}
            ):
                raise OverrideError(f"{where}: `name` takes `linear_motor: true` only")
            names = (
                entry["name"] if isinstance(entry["name"], list) else [entry["name"]]
            )
            if not names or not all(
                isinstance(n, str) and n.strip() == n and n for n in names
            ):
                raise OverrideError(
                    f"{where}: `name` is a way name or a list of way names"
                )
            for name in names:
                if name in result.linear_names:
                    raise OverrideError(f"{where}: name {name!r} is listed twice")
                result.linear_names[name] = [source]
        elif "way" in entry:
            if NODE_FIELDS & set(entry):
                raise OverrideError(
                    f"{where}: force_join, force_split and split_ways take node IDs"
                )
            if not WAY_FIELDS & set(entry):
                raise OverrideError(
                    f"{where}: a way entry sets gauge, status, linear_motor, freight_only or label"
                )
            ids = entry["way"] if isinstance(entry["way"], list) else [entry["way"]]
            if not ids:
                raise OverrideError(f"{where}: `way` is empty")
            values: dict[str, object] = {}
            if "gauge" in entry:
                values["gauges"] = _parse_gauge(entry["gauge"], where)
            if "status" in entry:
                if entry["status"] not in STATUSES:
                    raise OverrideError(f"{where}: status must be active or suspended")
                values["status"] = STATUSES[entry["status"]]
            for key in ("linear_motor", "freight_only"):
                if key in entry:
                    values[key] = _check_bool(entry, key, where)
            if "label" in entry:
                label = entry["label"]
                if not isinstance(label, str) or not label or label.strip() != label:
                    raise OverrideError(
                        f"{where}: label must be a non-empty name without surrounding spaces"
                    )
                values["label"] = label
            for way_id in ids:
                way_id = _check_id(way_id, where)
                way = result.ways.setdefault(way_id, WayOverride())
                for name, value in values.items():
                    _set(way, name, value, way_id, where)
                way.sources.append(source)
        elif "nodes" in entry:
            nodes = entry["nodes"]
            if entry.get("force_join") is not True or set(entry) & (
                WAY_FIELDS | (NODE_FIELDS - {"force_join"})
            ):
                raise OverrideError(f"{where}: `nodes` takes `force_join: true` only")
            if not isinstance(nodes, list) or len(nodes) != 2 or nodes[0] == nodes[1]:
                raise OverrideError(f"{where}: force_join needs two distinct node IDs")
            result.joins.append(
                (_check_id(nodes[0], where), _check_id(nodes[1], where))
            )
        else:
            if entry.get("force_split") is not True or set(entry) & (
                WAY_FIELDS | {"force_join"}
            ):
                raise OverrideError(
                    f"{where}: `node` takes `force_split: true` and optionally `split_ways`"
                )
            node = _check_id(entry["node"], where)
            split_ways = entry.get("split_ways", [])
            if not isinstance(split_ways, list):
                raise OverrideError(f"{where}: split_ways is a list of way IDs")
            ways = frozenset(_check_id(w, where) for w in split_ways)
            result.splits[node] = result.splits.get(node, frozenset()) | ways
    joined = {node for pair in result.joins for node in pair}
    both = sorted(joined & set(result.splits))
    if both:
        raise OverrideError(
            f"{origin}: nodes {both} are both force_join and force_split"
        )
    return result


def load_overrides(path: Path | None) -> Overrides:
    if path is None:
        return Overrides()
    with path.open(encoding="utf-8") as stream:
        return parse_overrides(yaml.safe_load(stream), str(path))
