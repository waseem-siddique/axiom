"""What a KITS roll number means.

One table, ``app/db/data/roll_numbers.json``, holds the college code, the entry codes and
the branch code of every B.Tech branch. This module reads it: it parses a roll number,
builds one, and answers which programme a branch code belongs to.

The format is the JNTUH hall-ticket pattern: two digits of admission year, two of college
code, one of entry type (1 regular, 5 lateral), the course letter, two of branch code and
two of serial. Nothing here decides policy; it only reads the table.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

TABLE_FILE = Path(__file__).resolve().parent.parent / "db" / "data" / "roll_numbers.json"

ROLL_PATTERN = re.compile(r"^(?P<year>\d{2})(?P<college>[0-9A-Z]{2})(?P<entry>\d)"
                          r"(?P<course>[A-Z])(?P<branch>\d{2})(?P<serial>\d{2})$")
MAX_SERIAL = 99


@lru_cache(maxsize=1)
def table() -> dict:
    """The branch-code table, read once."""
    with open(TABLE_FILE, encoding="utf-8") as handle:
        return json.load(handle)


@dataclass(frozen=True)
class RollNumber:
    """A parsed roll number, with whatever the table knows about its branch."""

    roll: str
    year: int
    college_code: str
    entry_code: str
    course_code: str
    branch_code: str
    serial: int
    programme_code: str | None = None
    branch_name: str | None = None

    @property
    def entry_name(self) -> str:
        return table().get("entry_codes", {}).get(self.entry_code, f"entry code {self.entry_code}")

    @property
    def known_branch(self) -> bool:
        return self.programme_code is not None

    def describe(self) -> str:
        branch = self.branch_name or f"branch code {self.branch_code} (not in the table)"
        return (f"{self.roll}: {self.year} admission, {self.entry_name}, {branch}, "
                f"serial {self.serial:02d}")


def _branches() -> list[dict]:
    return list(table().get("branches") or [])


def branch_by_code(code: str) -> dict | None:
    wanted = str(code or "").strip()
    return next((branch for branch in _branches() if branch["branch_code"] == wanted), None)


def branch_for_programme(programme_code: str) -> dict | None:
    wanted = str(programme_code or "").strip().upper()
    return next((branch for branch in _branches() if branch["programme_code"].upper() == wanted), None)


def aliases() -> dict[str, str]:
    """Every name a branch answers to, lower-cased, mapped to its programme code."""
    index: dict[str, str] = {}
    for branch in _branches():
        for alias in [branch.get("programme_code"), branch.get("department_code"),
                      branch.get("name"), branch.get("branch_code"), *(branch.get("aliases") or [])]:
            if alias:
                index.setdefault(str(alias).strip().lower(), branch["programme_code"])
    return index


def parse(roll: str) -> RollNumber | None:
    """The roll number, or None when it is not in the KITS/JNTUH shape at all."""
    text = re.sub(r"\s+", "", str(roll or "")).upper()
    match = ROLL_PATTERN.match(text)
    if match is None:
        return None
    branch = branch_by_code(match.group("branch"))
    return RollNumber(
        roll=text,
        year=2000 + int(match.group("year")),
        college_code=match.group("college"),
        entry_code=match.group("entry"),
        course_code=match.group("course"),
        branch_code=match.group("branch"),
        serial=int(match.group("serial")),
        programme_code=branch["programme_code"] if branch else None,
        branch_name=branch["name"] if branch else None,
    )


def format_roll(year: int, entry_code: str, branch_code: str, serial: int,
                college_code: str | None = None) -> str:
    """Build a roll number from its parts, checking the serial fits the two digits."""
    if not 1 <= int(serial) <= MAX_SERIAL:
        raise ValueError(f"serial {serial} does not fit two digits (1-{MAX_SERIAL})")
    college = str(college_code or table()["college_code"])
    if len(college) != 2:
        raise ValueError(f"college code {college!r} must be two characters")
    if branch_by_code(branch_code) is None:
        raise ValueError(f"branch code {branch_code!r} is not in roll_numbers.json")
    return (f"{int(year) % 100:02d}{college.upper()}{entry_code}"
            f"{table().get('course_code', 'A')}{branch_code}{int(serial):02d}")


def rolls_for(programme_code: str, *, year: int, entry_code: str) -> list[str]:
    """Every roll number the table says this branch has in this batch."""
    branch = branch_for_programme(programme_code)
    if branch is None:
        return []
    count = int((branch.get("intake") or {}).get(str(entry_code), 0))
    return [format_roll(year, entry_code, branch["branch_code"], serial) for serial in range(1, count + 1)]
