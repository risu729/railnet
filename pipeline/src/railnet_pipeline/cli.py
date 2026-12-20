"""Command line: `railnet-pipeline build|tiles|budget|update-extract` (docs/development.md)."""

import argparse
import json
import sys
from pathlib import Path

from .build import REPORT_MD, BuildPaths, run_build
from .osmfile import GEOFABRIK_URL, update_extract
from .report import DiffLimits
from .tiles import BudgetError, TileError, check_budget, measure, run_tiles


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="railnet-pipeline", description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)

    def outputs(sub: argparse.ArgumentParser) -> None:
        sub.add_argument(
            "--dist",
            type=Path,
            default=Path("dist"),
            help="published output (default: dist)",
        )
        sub.add_argument(
            "--work",
            type=Path,
            default=Path("build/railnet"),
            help="intermediate files (default: build/railnet)",
        )

    build = commands.add_parser(
        "build", help="extract, build the graph, write the graph files and the report"
    )
    build.add_argument("input", type=Path, help="an .osm.pbf or .osm file")
    build.add_argument("--overrides", type=Path, default=Path("data/overrides.yaml"))
    build.add_argument("--no-overrides", action="store_true", help="ignore --overrides")
    build.add_argument(
        "--expected", type=Path, action="append", default=None, help="repeatable"
    )
    build.add_argument(
        "--previous",
        type=Path,
        help="networks.json of the previous build, to compare against",
    )
    build.add_argument(
        "--accept-changes",
        action="store_true",
        help="report the changes from --previous without failing on them",
    )
    build.add_argument(
        "--max-network-change", type=float, default=DiffLimits.max_change
    )
    build.add_argument("--min-network-km", type=float, default=DiffLimits.min_km)
    outputs(build)

    tiles = commands.add_parser(
        "tiles", help="tile the last build, check the budget, write latest.json"
    )
    tiles.add_argument("--tippecanoe", default="tippecanoe")
    outputs(tiles)

    budget = commands.add_parser(
        "budget", help="check the file-count and file-size budget of dist"
    )
    outputs(budget)

    update = commands.add_parser(
        "update-extract",
        help="update an OSM extract with pyosmium-up-to-date, downloading it only when needed; "
        "prints downloaded, updated or unchanged",
    )
    update.add_argument("extract", type=Path)
    update.add_argument("--url", default=GEOFABRIK_URL)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    if args.command == "update-extract":
        print(update_extract(args.extract, args.url))
        return 0
    paths = BuildPaths(dist=args.dist, work=args.work)
    if args.command == "build":
        expected = args.expected
        if expected is None:
            expected = sorted(Path("data/expected").glob("*.yaml"))
        report = run_build(
            args.input,
            paths,
            overrides_path=None if args.no_overrides else args.overrides,
            expected_paths=expected,
            previous=args.previous,
            limits=DiffLimits(args.max_network_change, args.min_network_km),
            accept_changes=args.accept_changes,
        )
        failed = [e["name"] for e in report["expected"] if e["status"] == "fail"]
        print(
            f"build {report['build_id']}: {'pass' if report['ok'] else 'FAIL'}; report in {paths.work / REPORT_MD}"
        )
        for name in failed:
            print(f"  failed: {name}", file=sys.stderr)
        if (
            report["previous"]
            and report["previous"]["failed"]
            and not report["previous"]["accepted"]
        ):
            print(
                "  failed: network length change against the previous build",
                file=sys.stderr,
            )
        for problem in report["override_problems"]:
            print(f"  failed: override {problem}", file=sys.stderr)
        breaks = report["gauge_breaks"]
        if breaks["failed"]:
            print(
                f"  failed: {breaks['unchecked']} unchecked gauge breaks (joins with no common gauge or ends of short networks),"
                f" {len(breaks['stale'])} gauge_breaks entries that match no join",
                file=sys.stderr,
            )
        return 0 if report["ok"] else 1
    try:
        if args.command == "tiles":
            result = run_tiles(paths, args.tippecanoe)
        else:
            budget = measure(paths.dist)
            result = budget.as_dict()
            check_budget(budget)
    except (BudgetError, TileError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 1
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
