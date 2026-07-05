# AI Outreach Engine

An AI-personalised B2B outreach pipeline: research a prospect, draft an email that opens with a verifiable fact about their company, hold it to a hard quality gate, and hand it to a human for review — never send anything automatically.

![Python](https://img.shields.io/badge/python-3.10%2B-blue)
![Tests](https://img.shields.io/badge/tests-22%20passing-brightgreen)
![License](https://img.shields.io/badge/license-MIT-green)
![LLM](https://img.shields.io/badge/LLM-Claude%20(claude--sonnet--5)-orange)

This is a generalised, public version of a production outbound system I built and ran for a real B2B consultancy pipeline (research → personalised email generation → CRM). All data in this repository is fictional; the architecture and the opinions baked into it are real.

## What it does

Most cold email fails for one of two reasons: it is generic (so nobody replies), or it is "personalised" by an LLM that invents details (so the sender's reputation is destroyed). This pipeline is built around a single rule that fixes both: **every email must open with a specific, verifiable fact about the recipient's company, and may contain no claim that cannot be traced to a source.**

The pipeline:

1. **Ingest** — parse leads from CSV, validate emails, skip bad rows with reasons.
2. **Research** — build a per-lead brief from curated notes plus the company's own website (title, description, headlines). Degrades gracefully offline: no network, no crash — just fewer facts.
3. **Personalise** — draft a first-touch email and follow-ups per the campaign cadence. Uses the Anthropic API (`claude-sonnet-5`) with configurable prompt templates when `ANTHROPIC_API_KEY` is set; otherwise a deterministic template-based fallback generator produces complete drafts offline.
4. **Quality gate** — every draft is checked against hard rules: length bounds, a banned-phrase list (spam triggers and AI filler), *must reference a researched fact*, and *no numeric claim without a source*. Failures are flagged, not discarded.
5. **Output** — drafts land in `outbox/` as Markdown files with a metadata header, plus a `review.csv` for the whole batch. CRM sync (Pipedrive) is implemented behind a clean interface and runs in **dry-run mode by default** — it prints exactly what it would write and touches nothing.

## Pipeline

```
 leads.csv          campaign.yaml            prompts/*.md
    │                    │                        │
    ▼                    ▼                        ▼
┌─────────┐      ┌──────────────┐      ┌──────────────────────┐
│ INGEST  │─────▶│   RESEARCH   │─────▶│     PERSONALISE      │
│ parse + │      │ CSV notes +  │      │ Claude via API, or   │
│ validate│      │ company site │      │ deterministic        │
└─────────┘      │ (offline-OK) │      │ template fallback    │
                 └──────────────┘      └──────────┬───────────┘
                                                  ▼
                                       ┌──────────────────────┐
                                       │     QUALITY GATE     │
                                       │ length · banned      │
                                       │ phrases · must cite  │
                                       │ research · no        │
                                       │ unverified claims    │
                                       └──────────┬───────────┘
                                                  ▼
                              ┌───────────────────┴───────────────────┐
                              ▼                                       ▼
                    ┌──────────────────┐                  ┌──────────────────────┐
                    │      OUTBOX      │                  │      CRM SYNC        │
                    │ drafts as .md +  │                  │ interface w/ dry-run │
                    │ review.csv for   │                  │ default; Pipedrive   │
                    │ HUMAN REVIEW     │                  │ client included      │
                    └──────────────────┘                  └──────────────────────┘
```

## Tech stack

- **Python 3.10+**, standard library first (csv, html.parser, dataclasses, argparse)
- **Anthropic SDK** — LLM drafting with `claude-sonnet-5`
- **PyYAML** — campaign definitions
- **Requests** — website enrichment and the Pipedrive client
- **pytest** — 22 tests covering the quality gate, the fallback generator, and lead parsing

## Quickstart

```bash
git clone <this repo>
cd ai-outreach-engine
python3 -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"

# Run the demo end-to-end with no API key and no network:
python -m outreach_engine run \
    --campaign examples/demo_campaign.yaml \
    --leads examples/demo_leads.csv \
    --offline --crm dry-run

# Inspect the results:
cat outbox/demo-workflow-automation-advisory/review.csv
open outbox/demo-workflow-automation-advisory/

# Run the tests:
pytest
```

With an `ANTHROPIC_API_KEY` exported, the same command uses Claude for drafting automatically (drop `--offline` to also enrich from live websites). Committed sample output from the fallback generator lives in [`examples/sample_output/`](examples/sample_output/demo-workflow-automation-advisory/) so you can judge the output without running anything.

## Example generated email

From the demo run (fallback generator, fictional lead — see `examples/sample_output/`):

> **Subject:** A note for Acme Analytics Ltd
>
> Hi Priya,
>
> My name is Alex Morgan, Partnerships Lead at Northstar Digital. Reaching out because of something specific at Acme Analytics Ltd: hiring for three backend engineering roles. That is usually the point where the way a team works starts to matter more than how hard it works.
>
> We help operations-heavy teams automate the manual reporting and lead-handling work that quietly eats their week, without adding headcount or replacing the tools they already use. We currently work with a small group of B2B teams across logistics, SaaS and analytics, and the response so far has been strong.
>
> Would a short call in the next week or two be useful? Happy to work around your diary.
>
> Best,
> Alex Morgan
> Partnerships Lead, Northstar Digital

The fifth demo lead has no research notes on purpose: her drafts are generated but flagged `needs_review` (`references_research` fails), which is the gate doing its job.

## Design decisions

**Why a quality gate at all?** LLM output is probabilistic and cold email is reputation-critical. One hallucinated funding round or one "I hope this email finds you well" costs more than a hundred good emails earn. The gate encodes the rules I actually learned running outbound: emails must reference a verifiable fact, numeric claims must have a source, and the spam-phrase list is a hard floor that campaign configs can extend but never shrink.

**Why human-in-the-loop review before send?** Because "AI writes and sends 1,000 emails" is how domains get burned. The pipeline's terminal output is a review surface — Markdown drafts plus a CSV a person can scan in minutes. The expensive part (research + drafting) is automated; the judgement call (send / edit / kill) stays human. Deliverability, compliance, and brand voice all depend on that last check.

**Why dry-run-first CRM sync?** Writing to a CRM is the one side effect in the pipeline that is hard to undo and easy to get wrong at scale. So the CRM layer is an interface (`CRMClient`) whose every implementation defaults to dry-run: it builds and prints the exact payloads, and performs zero network calls unless you pass `--live` *and* supply a token. Swapping Pipedrive for HubSpot is one new module; the pipeline never knows the difference.

**Why a deterministic fallback generator?** Three reasons: the demo and tests run anywhere with zero credentials; the repo can commit stable, reviewable sample output; and it forces an honest architecture — the fallback is held to the same quality gate as the LLM, so the gate can't quietly depend on model behaviour.

## Repository layout

```
src/outreach_engine/
├── ingest.py          # stage 1: CSV → validated Lead objects
├── research.py        # stage 2: research brief (CSV notes + website, offline-safe)
├── personalize.py     # stage 3: LLM generator + deterministic fallback
├── quality.py         # stage 4: the quality gate
├── output.py          # stage 5: outbox .md files + review.csv
├── pipeline.py        # orchestrator
├── config.py          # campaign YAML loading
├── models.py          # shared dataclasses
└── crm/               # CRMClient interface, DryRunCRM, PipedriveCRM
prompts/               # editable LLM prompt templates (first touch, follow-up)
examples/              # demo campaign, 5 fictional leads, committed sample output
tests/                 # pytest suite (quality gate, fallback, ingestion)
```

## Responsible use

This tool drafts email; it does not and will not send it. If you build on it:

- **Human review before send.** Keep the review step. It exists for a reason.
- **Respect opt-outs and email law.** CAN-SPAM, GDPR/PECR and equivalents apply to B2B outreach. Include a working opt-out, honour it immediately, and keep suppression lists.
- **No scraping of personal data.** The research stage reads a company's own public website — information the company chose to publish about itself. Do not point it at people's profiles or use it to harvest personal data.
- **Verifiable claims only.** The quality gate blocks unverified claims for an ethical reason as much as a commercial one: personalisation should mean "we did our homework", not "we manufactured familiarity".

All companies, people, and email addresses in `examples/` are fictional.

## License

MIT — see [LICENSE](LICENSE). Copyright (c) 2026 Nathaniel Gate.
