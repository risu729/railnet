"""Derive segment attributes from OSM tags (docs/connectivity.md#セグメント)."""

import re
from collections.abc import Mapping
from dataclasses import dataclass

from .model import (
    FLAG_FREIGHT_ONLY,
    FLAG_SIDING,
    GAUGE_AGT,
    GAUGE_FUNICULAR,
    GAUGE_MONORAIL,
    KINDS,
    POWER_NONE,
    POWER_SUPPLIES,
    STATUS_ACTIVE,
    STATUS_SUSPENDED,
)

SIDING_SERVICES = frozenset({"siding", "yard", "spur", "crossover"})
# Operators whose own lines carry no passengers: JR Freight and the port railways.
FREIGHT_OPERATORS = (
    "日本貨物鉄道",
    "JR貨物",
    "ＪＲ貨物",
    "臨海鉄道",
    "Japan Freight Railway",
)
# Tags that mark a rubber-tyred guideway (AGT, rubber-tyred subways).
RUBBER_TYRE_TAGS = (("rubber_tyres", "yes"), ("tyres", "rubber"), ("wheels", "rubber"))
STATION_RAILWAY = frozenset({"station", "halt"})
TURNTABLE_RAILWAY = frozenset({"turntable", "traverser"})
# `usage` values of a working line on their own (docs/connectivity.md#孤立した線路).
MAIN_USAGES = frozenset({"main", "branch"})
# `usage` values of a private or freight railway, a line of its own when it joins nothing.
OWN_USAGES = frozenset({"industrial", "freight", "military"})
STATION_MODES = ("train", "subway", "light_rail", "tram", "monorail", "funicular")

_GAUGE_ITEM = re.compile(r"^\s*(\d+)\s*(mm)?\s*$")
_NUMBER = re.compile(r"^\s*(\d+)\s*$")
# A `voltage` without `frequency` is read as direct current up to this value: Japanese
# DC systems use 600 to 1500 V and AC systems 20 kV or 25 kV.
DC_MAX_VOLTS = 3000


@dataclass(frozen=True)
class WayClass:
    kind: str
    status: int


def classify_way(tags: Mapping[str, str], as_of: str = "") -> WayClass | None:
    """Return the kind and status of an included way, or None for an excluded one.

    `railway=<kind>` and `railway=preserved` are active track. `railway=disused` and
    `disused:railway=<kind>` without another `railway` value are suspended track: in
    OSM, disused means the rails are still in place. Disused track whose `end_date` has
    passed by `as_of` (`is_abolished`) is taken as abolished (廃止), not suspended, and
    is excluded. Everything else (abandoned, razed, construction, proposed, miniature,
    platforms) is excluded.
    """
    railway = tags.get("railway")
    if railway in KINDS:
        return WayClass(railway, STATUS_ACTIVE)
    if railway == "preserved":
        return WayClass("rail", STATUS_ACTIVE)
    disused = tags.get("disused:railway")
    if is_abolished(tags, as_of):
        return None
    if railway == "disused" and disused in (None, *KINDS):
        return WayClass(disused or "rail", STATUS_SUSPENDED)
    if railway is None and disused in KINDS:
        return WayClass(disused, STATUS_SUSPENDED)
    return None


def is_abolished(tags: Mapping[str, str], as_of: str = "") -> bool:
    """Disused track with an `end_date` on or before `as_of` (an ISO date, the OSM data's
    date; empty for any date): rails that remain on a line whose service has ended for
    good (廃止). A later `end_date` is an abolition still to come, such as 久留里線
    久留里-上総亀山 (suspended until 2027-04-01), so that track stays suspended. The build
    report lists every abolished way, so a suspended line that carries the tag is found
    and an override with `status` can bring it back."""
    railway = tags.get("railway")
    disused = tags.get("disused:railway")
    is_disused = (railway == "disused" and disused in (None, *KINDS)) or (
        railway is None and disused in KINDS
    )
    end = tags.get("end_date", "").strip()
    # Partial dates such as `2019` or `2005-08` compare before any day of that period.
    return is_disused and bool(end) and (not as_of or end[:10] <= as_of)


def kind_for_override(tags: Mapping[str, str]) -> str:
    """Kind of a way that only an override includes (for example `railway=abandoned`)."""
    for key in ("railway", "disused:railway", "abandoned:railway"):
        if tags.get(key) in KINDS:
            return tags[key]
    return "rail"


def parse_gauge_items(value: str) -> tuple[frozenset[str], bool]:
    """Parse a `gauge` value such as `1067;1435`.

    Returns the gauges read and whether every item could be read.
    """
    gauges: set[str] = set()
    readable = True
    for item in value.split(";"):
        if item.strip().lower() == "standard":
            gauges.add("1435")
            continue
        match = _GAUGE_ITEM.match(item)
        if match and int(match.group(1)) > 0:
            gauges.add(str(int(match.group(1))))
        else:
            readable = False
    return frozenset(gauges), readable


def parse_gauge(value: str) -> frozenset[str] | None:
    """Parse a `gauge` value such as `1067;1435`; None when nothing is usable."""
    return parse_gauge_items(value)[0] or None


def gauges_from_tags(tags: Mapping[str, str], kind: str) -> frozenset[str] | None:
    """Gauge keys of a way; None when the gauge is missing and has to be inferred."""
    if kind == "monorail":
        return frozenset({GAUGE_MONORAIL})
    # A cable-hauled car never runs onto other track, whatever its rails' gauge.
    if kind == "funicular":
        return frozenset({GAUGE_FUNICULAR})
    if any(tags.get(key) == value for key, value in RUBBER_TYRE_TAGS):
        return frozenset({GAUGE_AGT})
    value = tags.get("gauge")
    return parse_gauge(value) if value else None


def unreadable_gauge(tags: Mapping[str, str], kind: str) -> str | None:
    """The raw `gauge` value when the pipeline reads it only in part or not at all."""
    value = tags.get("gauge")
    pseudo = (
        frozenset({GAUGE_MONORAIL}),
        frozenset({GAUGE_AGT}),
        frozenset({GAUGE_FUNICULAR}),
    )
    if not value or gauges_from_tags(tags, kind) in pseudo:
        return None
    return None if parse_gauge_items(value)[1] else value


def _items(value: str | None) -> list[str]:
    return [item.strip() for item in value.split(";")] if value else []


def powers_from_tags(tags: Mapping[str, str]) -> frozenset[str] | None:
    """Electrification keys of a way (docs/connectivity.md#電化と駆動), or None
    when `electrified`, `voltage` or `frequency` is missing or unreadable and the
    electrification has to be inferred.

    `electrified=no` is `none`. Otherwise each `;`-separated item of `electrified`,
    `voltage` and `frequency` gives one key; a tag with one item applies to all items
    of the others, and lists of different lengths are unreadable. A `voltage` without
    `frequency` is direct current up to DC_MAX_VOLTS and unreadable above it.
    """
    electrified = tags.get("electrified")
    if electrified is None:
        return None
    if electrified.strip() == "no":
        return frozenset({POWER_NONE})
    supplies = _items(electrified)
    volts = _items(tags.get("voltage"))
    hertz = _items(tags.get("frequency"))
    if not supplies or not volts or any(s not in POWER_SUPPLIES for s in supplies):
        return None
    count = max(len(supplies), len(volts), len(hertz))
    if any(len(items) not in (0, 1, count) for items in (supplies, volts, hertz)):
        return None
    keys: set[str] = set()
    for i in range(count):
        supply = supplies[0 if len(supplies) == 1 else i]
        volt_match = _NUMBER.match(volts[0 if len(volts) == 1 else i])
        if volt_match is None or int(volt_match.group(1)) == 0:
            return None
        volt = int(volt_match.group(1))
        if hertz:
            hertz_match = _NUMBER.match(hertz[0 if len(hertz) == 1 else i])
            if hertz_match is None:
                return None
            frequency = int(hertz_match.group(1))
        elif volt <= DC_MAX_VOLTS:
            frequency = 0
        else:
            return None
        keys.add(
            f"dc:{volt}:{supply}"
            if frequency == 0
            else f"ac:{volt}:{frequency}:{supply}"
        )
    return frozenset(keys)


def unreadable_power(tags: Mapping[str, str]) -> str | None:
    """The raw electrification tags when the way has `electrified` but the pipeline
    cannot read a key from them, as `electrified=... voltage=... frequency=...`."""
    if "electrified" not in tags or powers_from_tags(tags) is not None:
        return None
    return " ".join(
        f"{key}={tags[key]}"
        for key in ("electrified", "voltage", "frequency")
        if key in tags
    )


# Train protection keys used in Japan, in the order they are shown.
PROTECTION_KEYS = ("atc", "ats", "atacs")


def train_protection(tags: Mapping[str, str]) -> tuple[str, ...]:
    """Train protection from `railway:atc`, `railway:ats` and `railway:atacs`, for display
    only: `atc` for `yes`, `atc:DS` for a named system, nothing for `no`. A `;` list
    gives one item per value."""
    items: dict[str, None] = {}  # ordered, without repeats
    for key in PROTECTION_KEYS:
        for value in _items(tags.get(f"railway:{key}")):
            if value.lower() in ("", "no"):
                continue
            items[key if value.lower() == "yes" else f"{key}:{value}"] = None
    return tuple(items)


def is_linear_motor(tags: Mapping[str, str]) -> bool:
    """`propulsion=linear_motor`: track for cars driven by linear motors."""
    return tags.get("propulsion") == "linear_motor"


def flags_from_tags(tags: Mapping[str, str], passenger_route: bool) -> int:
    """Flags freight_only and siding; linear_motor is set in graph.py.

    `passenger_route` is True when the way is a member of a passenger route relation
    (route=train|subway|tram|light_rail|monorail|funicular): such a way is never freight_only.
    """
    flags = 0
    usage = tags.get("usage")
    if tags.get("service") in SIDING_SERVICES:
        flags |= FLAG_SIDING
    if usage == "industrial":
        # A private siding (専用線): a siding that also only carries freight.
        flags |= FLAG_SIDING
    if not passenger_route:
        operator = tags.get("operator", "")
        if usage in ("freight", "industrial") or any(
            o in operator for o in FREIGHT_OPERATORS
        ):
            flags |= FLAG_FREIGHT_ONLY
    return flags


def is_station(tags: Mapping[str, str]) -> bool:
    """A named station: `railway=station|halt`, or `public_transport=station` with a rail
    mode. A node, a closed way or a multipolygon relation."""
    if "name" not in tags:
        return False
    if tags.get("railway") in STATION_RAILWAY:
        return True
    return tags.get("public_transport") == "station" and any(
        tags.get(mode) == "yes" for mode in STATION_MODES
    )


def is_railway_landuse(tags: Mapping[str, str]) -> bool:
    """A named `landuse=railway` area. Some freight stations are mapped only this way,
    such as 仙台北港 (way 1498023093); expected.py uses such an area only when no
    station of that name exists."""
    return tags.get("landuse") == "railway" and "name" in tags


def is_anchor_area(tags: Mapping[str, str]) -> bool:
    """A closed way or multipolygon relation whose name can anchor a station reference."""
    return is_station(tags) or is_railway_landuse(tags)


def is_crossing(tags: Mapping[str, str]) -> bool:
    return tags.get("railway") == "railway_crossing"


def is_turntable(tags: Mapping[str, str]) -> bool:
    """A turntable or traverser (遷車台): every track that ends on it reaches the others."""
    return tags.get("railway") in TURNTABLE_RAILWAY
