from __future__ import annotations

import argparse
import json
import logging
import sys
from pathlib import Path

from . import __version__
from .config import ConfigError, load_config
from .pipeline import Pipeline


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="official-jobs",
        description="Scrape public job postings from official company career sites.",
    )
    parser.add_argument("--version", action="version", version=__version__)
    parser.add_argument(
        "--config",
        default="config/companies.example.json",
        help="JSON config path",
    )
    parser.add_argument("--output", default=None, help="Override output directory")
    parser.add_argument("--company", action="append", default=[], help="Company name or id; repeatable")
    parser.add_argument("--browser", choices=["never", "fallback", "always"], default=None)
    parser.add_argument("--headed", action="store_true", help="Show Chromium when browser rendering is used")
    parser.add_argument("--verbose", action="store_true")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("check", help="Validate config and print execution prerequisites")
    sub.add_parser("plan", help="Print the selected companies and configured sources")
    discover = sub.add_parser("discover", help="Discover career links from official homepages")
    discover.add_argument("--force", action="store_true")
    scrape = sub.add_parser("scrape", help="Scrape selected official career pages")
    scrape.add_argument("--force", action="store_true")
    scrape.add_argument("--no-details", action="store_true")
    sub.add_parser("report", help="Rebuild aggregate JSON and Markdown from cached company files")
    run = sub.add_parser("run", help="Discover, scrape, and report")
    run.add_argument("--force", action="store_true")
    run.add_argument("--no-details", action="store_true")
    return parser


def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")
    args = build_parser().parse_args(argv)
    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.INFO,
        format="%(levelname)s %(message)s",
    )
    try:
        config = load_config(args.config)
    except ConfigError as exc:
        print(f"Config error: {exc}", file=sys.stderr)
        return 2

    selected = set(args.company)
    with Pipeline(
        config,
        output_dir=args.output,
        selected_companies=selected,
        browser_override=args.browser,
        headed=args.headed,
    ) as pipeline:
        if selected and not pipeline.companies:
            print("No configured company matched --company", file=sys.stderr)
            return 2
        if args.command == "check":
            print(f"Config: {Path(args.config).resolve()}")
            print(f"Output: {pipeline.output_dir}")
            print(f"Companies: {len(pipeline.companies)}")
            print("Browser fallback: python -m playwright install chromium")
            return 0
        if args.command == "plan":
            plan = [
                {
                    "id": company.key,
                    "name": company.name,
                    "tier": company.tier,
                    "adapter": company.adapter,
                    "browser": pipeline._browser_mode(company),
                    "homepage": company.homepage,
                    "career_urls": company.career_urls,
                }
                for company in pipeline.companies
            ]
            print(json.dumps(plan, ensure_ascii=False, indent=2))
            return 0
        if args.command == "discover":
            result = pipeline.discover(force=args.force)
            print(json.dumps(result, ensure_ascii=False, indent=2))
            return 0
        if args.command == "scrape":
            jobs = pipeline.scrape(force=args.force, fetch_details=not args.no_details)
            print(f"Scraped {len(jobs)} unique jobs into {pipeline.output_dir / 'raw'}")
            return 0
        if args.command == "report":
            jobs = pipeline.report()
            print(f"Reported {len(jobs)} unique jobs into {pipeline.output_dir}")
            return 0
        if args.command == "run":
            pipeline.discover(force=args.force)
            pipeline.scrape(force=args.force, fetch_details=not args.no_details)
            jobs = pipeline.report()
            print(f"Completed: {len(jobs)} unique jobs in {pipeline.output_dir}")
            return 0
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
