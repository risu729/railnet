"""Constants and value types shared by the pipeline (docs/connectivity.md)."""

from dataclasses import dataclass, field

# Segment kinds, in the order of their index in graph.bin (`meta.kinds`).
KINDS: tuple[str, ...] = (
    "rail",
    "narrow_gauge",
    "subway",
    "light_rail",
    "tram",
    "monorail",
    "funicular",
)

STATUS_ACTIVE = 0
STATUS_SUSPENDED = 1

FLAG_FREIGHT_ONLY = 1
FLAG_SIDING = 2
FLAG_LINEAR_MOTOR = 4
# Track in a connected piece that no route relation, no main, branch, industrial,
# freight or military track, no funicular and no named heritage or tourist track
# reaches: museums' display track, unnamed rides and remnants
# (docs/connectivity.md#孤立した線路).
FLAG_ISOLATED = 8

# Pseudo-gauges for systems that are not steel wheel on steel rail, sorted after the
# numeric gauges in `meta.gauges`.
GAUGE_MONORAIL = "monorail"
GAUGE_AGT = "agt"
GAUGE_FUNICULAR = "funicular"
GAUGE_UNKNOWN = "unknown"
PSEUDO_GAUGES: tuple[str, ...] = (
    GAUGE_MONORAIL,
    GAUGE_AGT,
    GAUGE_FUNICULAR,
    GAUGE_UNKNOWN,
)

# Electrification keys (`meta.powers`): `dc:<volts>:<supply>`, `ac:<volts>:<hertz>:<supply>`,
# `none` for track without electrification and `unknown`. The supply is the OSM
# `electrified` value: `contact_line`, `rail`, `4th_rail` or
# `ground-level_power_supply`.
POWER_NONE = "none"
POWER_UNKNOWN = "unknown"
POWER_SUPPLIES: tuple[str, ...] = (
    "contact_line",
    "rail",
    "4th_rail",
    "ground-level_power_supply",
)
MAX_POWERS = 32

# OSM route relations whose `name` names the lines of their member ways. `railway` is
# the infrastructure line (路線); the others are services.
LINE_ROUTE = "railway"
SERVICE_ROUTES: frozenset[str] = frozenset(
    {"train", "subway", "tram", "light_rail", "monorail", "funicular"}
)
ROUTE_TYPES: frozenset[str] = SERVICE_ROUTES | {LINE_ROUTE}

NO_NAME = 0xFFFFFFFF
GRAPH_MAGIC = b"SNRG"
GRAPH_VERSION = 3
MAX_GAUGES = 32


def gauge_sort_key(gauge: str) -> tuple[int, int, str]:
    """Numeric gauges ascending, then the pseudo-gauges in a fixed order."""
    if gauge.isdigit():
        return (0, int(gauge), gauge)
    if gauge in PSEUDO_GAUGES:
        return (1, PSEUDO_GAUGES.index(gauge), gauge)
    return (2, 0, gauge)


def power_current(key: str) -> str:
    """The current of an electrification key: `dc`, `ac`, `none` or `unknown`."""
    return key.split(":", 1)[0]


def power_sort_key(key: str) -> tuple[int, int, int, str]:
    """Direct current by voltage, then alternating current by voltage and frequency,
    then `none` and `unknown`."""
    parts = key.split(":")
    if parts[0] == "dc":
        return (0, int(parts[1]), 0, key)
    if parts[0] == "ac":
        return (1, int(parts[1]), int(parts[2]), key)
    return (2, 0 if key == POWER_NONE else 1, 0, key)


@dataclass(frozen=True)
class Attributes:
    """The attribute tuple that blocks are built from."""

    gauges: frozenset[str]
    powers: frozenset[str]
    kind: str
    status: int
    flags: int


@dataclass
class Graph:
    """Blocks and links as published in graph.meta.json and graph.bin."""

    gauges: list[str]
    powers: list[str]
    kinds: list[str]
    names: list[str]
    block_gauges: list[int] = field(default_factory=list)
    block_power: list[int] = field(default_factory=list)
    block_name: list[int] = field(default_factory=list)
    block_length: list[float] = field(default_factory=list)
    # Per block (west, south, east, north) in degrees, as f32 like in graph.bin.
    block_bbox: list[tuple[float, float, float, float]] = field(default_factory=list)
    block_kind: list[int] = field(default_factory=list)
    block_status: list[int] = field(default_factory=list)
    block_flags: list[int] = field(default_factory=list)
    links: list[tuple[int, int]] = field(default_factory=list)

    @property
    def nblocks(self) -> int:
        return len(self.block_gauges)

    def gauge_keys(self, block: int) -> list[str]:
        mask = self.block_gauges[block]
        return [g for i, g in enumerate(self.gauges) if mask >> i & 1]

    def power_keys(self, block: int) -> list[str]:
        mask = self.block_power[block]
        return [p for i, p in enumerate(self.powers) if mask >> i & 1]

    def name_of(self, block: int) -> str | None:
        index = self.block_name[block]
        return None if index == NO_NAME else self.names[index]
