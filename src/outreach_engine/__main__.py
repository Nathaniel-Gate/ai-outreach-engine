"""Command-line entry point.

Usage:
    python -m outreach_engine run \
        --campaign examples/demo_campaign.yaml \
        --leads examples/demo_leads.csv \
        --offline --crm dry-run
"""

from __future__ import annotations

import argparse
import logging
import sys

from .pipeline import run_pipeline


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="outreach_engine",
        description="AI-personalised B2B outreach pipeline (drafts only, never sends).",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    run = sub.add_parser("run", help="Run the full pipeline for one campaign")
    run.add_argument("--campaign", required=True, help="Path to campaign YAML")
    run.add_argument("--leads", required=True, help="Path to leads CSV")
    run.add_argument("--out", default="outbox", help="Output directory (default: outbox)")
    run.add_argument(
        "--offline",
        action="store_true",
        help="Skip website enrichment; use CSV research notes only",
    )
    run.add_argument(
        "--no-llm",
        action="store_true",
        help="Force the deterministic template fallback even if an API key is set",
    )
    run.add_argument(
        "--crm",
        choices=["none", "dry-run", "pipedrive"],
        default="none",
        help="CRM sync target (default: none)",
    )
    run.add_argument(
        "--live",
        action="store_true",
        help="Actually write to the CRM. Without this flag every CRM client "
        "runs in dry-run mode.",
    )
    return parser


def main(argv=None) -> int:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s  %(message)s")
    args = build_parser().parse_args(argv)

    summary = run_pipeline(
        campaign_path=args.campaign,
        leads_path=args.leads,
        out_dir=args.out,
        offline=args.offline,
        force_fallback=args.no_llm,
        crm_name=args.crm,
        crm_live=args.live,
    )

    print()
    print(f"Campaign            {summary.campaign}")
    print(f"Generator           {summary.generator}")
    print(f"Leads processed     {summary.leads_processed}")
    print(f"Leads skipped       {len(summary.leads_skipped)}")
    print(f"Drafts written      {summary.drafts_written}")
    print(f"  passed gate       {summary.drafts_passed}")
    print(f"  need review       {summary.drafts_needing_review}")
    print(f"Outbox              {summary.batch_dir}")
    if summary.crm_results:
        actions = {}
        for r in summary.crm_results:
            actions[r.action] = actions.get(r.action, 0) + 1
        print(f"CRM sync            {actions}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
