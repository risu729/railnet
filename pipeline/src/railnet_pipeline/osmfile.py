"""Keep the cached Japan extract current (docs/data.md#openstreetmap-の抽出ファイル).

Geofabrik asks for updates with replication diffs instead of repeated downloads, so
the file is downloaded only when it is missing, unreadable, or too old for
`pyosmium-up-to-date` to update.
"""

import os
import subprocess
import sys
from collections.abc import Callable, Sequence
from datetime import UTC, datetime, timedelta
from pathlib import Path

import osmium

GEOFABRIK_URL = "https://download.geofabrik.de/asia/japan-latest.osm.pbf"
# pyosmium-up-to-date refuses to update a file whose data is more than 90 days old.
MAX_AGE = timedelta(days=90)
# Status 1 means that more diffs are waiting than one round applies.
MAX_ROUNDS = 10

Runner = Callable[[Sequence[str]], int]


def _run(command: Sequence[str]) -> int:
    return subprocess.run(command, check=False).returncode


def _log(message: str) -> None:
    print(message, file=sys.stderr)


def extract_timestamp(path: Path) -> datetime | None:
    """The replication timestamp of an OSM file (its modification time when the header
    has none), or None when the file cannot be read."""
    try:
        header = osmium.FileProcessor(str(path)).header
        value = header.get("osmosis_replication_timestamp", "")
    except RuntimeError:
        return None
    if value:
        return datetime.fromisoformat(value).astimezone(UTC)
    return datetime.fromtimestamp(path.stat().st_mtime, UTC)


def _fingerprint(path: Path) -> tuple[int, int, int]:
    stat = path.stat()
    return (stat.st_ino, stat.st_size, stat.st_mtime_ns)


def _up_to_date_command() -> str:
    beside = Path(sys.executable).with_name("pyosmium-up-to-date")
    return str(beside) if beside.exists() else "pyosmium-up-to-date"


def download(path: Path, url: str, run: Runner) -> None:
    partial = path.with_name(path.name + ".partial")
    status = run(
        [
            "curl",
            "--fail",
            "--location",
            "--silent",
            "--show-error",
            "--retry",
            "3",
            "--output",
            str(partial),
            url,
        ]
    )
    if status != 0:
        partial.unlink(missing_ok=True)
        raise RuntimeError(f"downloading {url} failed with status {status}")
    os.replace(partial, path)


def update_extract(
    path: Path,
    url: str = GEOFABRIK_URL,
    run: Runner = _run,
    now: datetime | None = None,
    log: Callable[[str], None] = _log,
) -> str:
    """Update the extract in place; return "downloaded", "updated" or "unchanged".

    A failed update (any status but 0 and 1, such as 3 for a download problem) is
    retried once. If it fails again, the file is downloaded anew only when its data
    is older than MAX_AGE; otherwise the cached file is used as it is.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    stamp = extract_timestamp(path) if path.exists() else None
    if stamp is None:
        log(f"No readable extract at {path}; downloading {url}")
        download(path, url, run)
        return "downloaded"
    before = _fingerprint(path)
    retried = False
    for _ in range(MAX_ROUNDS):
        status = run([_up_to_date_command(), "-v", str(path)])
        if status == 0:
            break
        if status == 1:
            continue
        if not retried:
            retried = True
            log(f"pyosmium-up-to-date failed with status {status}; retrying once")
            continue
        current = extract_timestamp(path) or stamp
        if (now or datetime.now(UTC)) - current > MAX_AGE:
            log(
                f"pyosmium-up-to-date failed again and the extract is from {current:%Y-%m-%d}; downloading {url}"
            )
            download(path, url, run)
            return "downloaded"
        log(
            f"::warning::pyosmium-up-to-date failed with status {status}; using the cached extract as it is"
        )
        break
    return "updated" if _fingerprint(path) != before else "unchanged"
