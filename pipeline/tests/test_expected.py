from pathlib import Path

import pytest
from conftest import EXPECTED

from senro_pipeline.expected import (
    ExpectedError,
    evaluate,
    load_expected,
    normalize_line,
    normalize_station,
    parse_expected,
)

DATA = Path(__file__).resolve().parents[2] / "data" / "expected"


def test_fixture_expectations(mini):
    results = evaluate(mini, load_expected(EXPECTED))
    statuses = {r.check.name: r.status for r in results}
    assert statuses.pop("Unverified expectation that does not hold") == "unverified-fail"
    failing = {name: r.detail for r in results if (name := r.check.name) in statuses and not r.passed}
    assert not failing


def test_failures_are_reported(mini):
    expected = parse_expected(
        {
            "checks": [
                {"name": "wrong", "same": ["津軽線", "高浜線"]},
                {"name": "missing", "same": ["津軽線", "無い線"]},
                {"name": "connected", "different": ["津軽線", "函館本線"]},
                {"name": "present", "absent": ["津軽線"]},
                {"name": "disabled", "rules": {"includeTram": False}, "same": ["城南線", "城南線"]},
            ]
        },
        "inline",
    )
    results = {r.check.name: r for r in evaluate(mini, expected)}
    assert all(r.status == "fail" for r in results.values())
    assert "not found" in results["missing"].detail
    assert "no enabled track" in results["disabled"].detail


@pytest.mark.parametrize(
    "data",
    [
        {},
        {"checks": [{"same": ["a", "b"]}]},
        {"checks": [{"name": "x", "same": ["a"]}]},
        {"checks": [{"name": "x", "same": ["a", "b"], "different": ["a", "b"]}]},
        {"checks": [{"name": "x", "same": ["a", {"gauge": "1067"}]}]},
        {"checks": [{"name": "x", "same": ["a", "b"], "rules": {"gaugeMode": "x"}}]},
        {"checks": [{"name": "x", "same": ["a", "b"], "color": 1}]},
        {"bbox": [1, 2, 3], "checks": []},
    ],
)
def test_reject_invalid(data):
    with pytest.raises(ExpectedError):
        parse_expected(data, "inline")


def test_normalize():
    assert normalize_line("JR東北本線") == "東北本線"
    assert normalize_line("ＪＲ北海道 函館本線") == "函館本線"
    assert normalize_line("東北本線（盛岡 → 青森）") == "東北本線"
    assert normalize_station("青森駅") == "青森"


def test_repository_expectations_parse():
    files = sorted(DATA.glob("*.yaml"))
    assert files
    for path in files:
        expected = load_expected(path)
        assert expected.checks
