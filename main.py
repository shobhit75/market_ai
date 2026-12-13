"""Command-line interface for the business lead scraper."""

from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path

from sales_agent.lead_store import leads_to_csv
from sales_agent.workflow import run_scrape

logger = logging.getLogger(__name__)


def _read_seeds(args: argparse.Namespace) -> list[str]:
    seeds = list(args.seed or [])
    if args.seeds_file:
        for line in args.seeds_file.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line and not line.startswith("#"):
                seeds.append(line)
    return seeds


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(
        description=(
            "Collect public business contact details and buying signals from company websites "
            "you choose. Respects robots.txt and rate-limits every host."
        )
    )
    parser.add_argument("--seed", action="append", help="company website to scrape; repeatable")
    parser.add_argument("--seeds-file", type=Path, help="text file with one website per line")
    parser.add_argument(
        "-k",
        "--keyword",
        action="append",
        default=[],
        help="term that marks a good fit; repeatable",
    )
    parser.add_argument("--max-pages", type=int, default=4, help="pages per site (1-10, default 4)")
    parser.add_argument(
        "--delay", type=float, default=2.0, help="seconds between requests to one host (default 2)"
    )
    parser.add_argument("--min-score", type=int, default=0, help="only show leads at or above this")
    parser.add_argument("--no-save", action="store_true", help="do not write to the leads database")
    parser.add_argument("-o", "--csv", type=Path, help="save the leads as a CSV file")
    args = parser.parse_args()

    seeds = _read_seeds(args)
    if not seeds:
        parser.error("give at least one --seed or --seeds-file")
    try:
        state = run_scrape(
            seeds=seeds,
            keywords=args.keyword,
            max_pages=args.max_pages,
            delay_seconds=args.delay,
            save=not args.no_save,
        )
    except ValueError as exc:
        print(f"Scrape failed: {exc}")
        return 2

    for warning in state.get("warnings", []):
        print(f"Warning: {warning}")
    leads = [lead for lead in state.get("leads", []) if lead.score >= args.min_score]
    if not leads:
        print("No leads collected.")
        return 0

    print(f"\n{len(leads)} lead(s), best first:\n")
    for index, lead in enumerate(leads, 1):
        print(f"{index}. {lead.name} [{lead.domain}]  score {lead.score}")
        if lead.emails:
            print(f"   email: {', '.join(lead.emails)}")
        if lead.phones:
            print(f"   phone: {', '.join(lead.phones)}")
        print(f"   why:   {'; '.join(lead.score_reasons) or 'no signals found'}\n")
    if not args.no_save:
        print(f"Stored {state.get('stored_count', 0)} lead(s) in the leads database.")
    if args.csv:
        args.csv.parent.mkdir(parents=True, exist_ok=True)
        args.csv.write_text(leads_to_csv(leads), encoding="utf-8", newline="")
        print(f"Saved CSV to {args.csv.resolve()}")
    return 0


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    raise SystemExit(main())
