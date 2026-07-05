"""Stage 1 — lead ingestion.

Parses a CSV of leads, validates the rows, and returns clean Lead objects.
Invalid rows are skipped (not fatal) and reported back to the caller so a
human can fix the source data.
"""

from __future__ import annotations

import csv
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import List

from .models import Lead

REQUIRED_COLUMNS = {"first_name", "email", "company"}
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
NOTE_SEPARATOR = ";"


@dataclass
class IngestResult:
    leads: List[Lead] = field(default_factory=list)
    skipped: List[str] = field(default_factory=list)  # human-readable reasons


def parse_research_notes(raw: str) -> List[str]:
    """Split the free-text research_notes column into individual facts."""
    if not raw:
        return []
    return [note.strip() for note in raw.split(NOTE_SEPARATOR) if note.strip()]


def load_leads(path: str | Path) -> IngestResult:
    """Read leads from a CSV file.

    Required columns: first_name, email, company.
    Optional columns: last_name, job_title, website, industry, research_notes.
    """
    path = Path(path)
    result = IngestResult()

    with open(path, "r", encoding="utf-8-sig", newline="") as fh:
        reader = csv.DictReader(fh)
        columns = set(reader.fieldnames or [])
        missing = REQUIRED_COLUMNS - columns
        if missing:
            raise ValueError(
                f"Lead file {path} is missing required column(s): {sorted(missing)}"
            )

        for line_no, row in enumerate(reader, start=2):
            first_name = (row.get("first_name") or "").strip()
            email = (row.get("email") or "").strip().lower()
            company = (row.get("company") or "").strip()

            if not first_name or not company:
                result.skipped.append(
                    f"line {line_no}: missing first_name or company"
                )
                continue
            if not EMAIL_RE.match(email):
                result.skipped.append(
                    f"line {line_no}: invalid email {email!r}"
                )
                continue

            result.leads.append(
                Lead(
                    first_name=first_name,
                    last_name=(row.get("last_name") or "").strip(),
                    email=email,
                    company=company,
                    job_title=(row.get("job_title") or "").strip(),
                    website=(row.get("website") or "").strip(),
                    industry=(row.get("industry") or "").strip(),
                    research_notes=parse_research_notes(
                        (row.get("research_notes") or "").strip()
                    ),
                )
            )

    return result
