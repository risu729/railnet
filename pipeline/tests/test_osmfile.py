import os
from datetime import UTC, datetime, timedelta

import osmium
import pytest
from conftest import MINI

from railnet_pipeline.osmfile import MAX_AGE, extract_timestamp, update_extract

STAMP = datetime(2026, 12, 8, 12, tzinfo=UTC)


@pytest.fixture
def extract(tmp_path):
    header = osmium.io.Header()
    header.set("osmosis_replication_timestamp", "2026-12-08T12:00:00Z")
    path = tmp_path / "osm" / "japan-latest.osm.pbf"
    path.parent.mkdir()
    writer = osmium.SimpleWriter(str(path), header=header)
    try:
        for obj in osmium.FileProcessor(str(MINI)):
            writer.add(obj)
    finally:
        writer.close()
    return path


class Runner:
    """Stands in for pyosmium-up-to-date and curl; `statuses` are the update results."""

    def __init__(self, statuses, change_on=()):
        self.statuses = list(statuses)
        self.change_on = set(change_on)
        self.calls: list[str] = []

    def __call__(self, command):
        if command[0] == "curl":
            self.calls.append("curl")
            target = command[command.index("--output") + 1]
            with open(target, "wb") as stream:
                stream.write(b"downloaded")
            return 0
        self.calls.append("update")
        if len(self.calls) in self.change_on:
            os.utime(command[-1], ns=(1, len(self.calls)))  # as if diffs were applied
        return self.statuses.pop(0)


def test_timestamp(extract, tmp_path):
    assert extract_timestamp(extract) == STAMP
    broken = tmp_path / "broken.osm.pbf"
    broken.write_bytes(b"not osm")
    assert extract_timestamp(broken) is None


def test_missing_or_unreadable_file_is_downloaded(tmp_path):
    run = Runner([])
    path = tmp_path / "osm" / "japan.osm.pbf"
    assert update_extract(path, run=run, log=lambda _: None) == "downloaded"
    assert run.calls == ["curl"] and path.read_bytes() == b"downloaded"
    assert (
        update_extract(path, run=Runner([]), log=lambda _: None) == "downloaded"
    )  # unreadable


def test_up_to_date_file_is_unchanged(extract):
    run = Runner([0])
    assert (
        update_extract(extract, run=run, now=STAMP, log=lambda _: None) == "unchanged"
    )
    assert run.calls == ["update"]


def test_more_diffs_are_applied(extract):
    run = Runner([1, 0], change_on={1})
    assert update_extract(extract, run=run, now=STAMP, log=lambda _: None) == "updated"
    assert run.calls == ["update", "update"]


def test_a_failure_is_retried_once(extract):
    run = Runner([3, 0])
    assert (
        update_extract(extract, run=run, now=STAMP, log=lambda _: None) == "unchanged"
    )
    assert run.calls == ["update", "update"]


def test_a_recent_file_is_kept_when_updates_keep_failing(extract):
    messages = []
    run = Runner([3, 3])
    assert (
        update_extract(
            extract, run=run, now=STAMP + timedelta(days=30), log=messages.append
        )
        == "unchanged"
    )
    assert run.calls == ["update", "update"]
    assert "using the cached extract" in messages[-1]


def test_an_old_file_is_downloaded_when_updates_keep_failing(extract):
    run = Runner([3, 3])
    now = STAMP + MAX_AGE + timedelta(days=1)
    assert update_extract(extract, run=run, now=now, log=lambda _: None) == "downloaded"
    assert run.calls == ["update", "update", "curl"]
