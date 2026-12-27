"""Read a KITS roll number, or list what the branch-code table says.

Run from the backend folder:

    python -m scripts.roll_numbers --check 24285A0501
    python -m scripts.roll_numbers --check 23281A0506 23281A0545
    python -m scripts.roll_numbers --list

Every answer comes from ``app/db/data/roll_numbers.json``. Nothing is guessed: a roll whose
branch code is not in the table is reported as an unknown code, not as a nearby branch.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.services import roll_numbers  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--check", nargs="+", metavar="ROLL", help="explain these roll numbers")
    parser.add_argument("--list", action="store_true", help="print the branch-code table")
    args = parser.parse_args()
    if not args.check and not args.list:
        parser.error("give --check with one or more roll numbers, or --list")

    status = 0
    for roll in args.check or []:
        parsed = roll_numbers.parse(roll)
        if parsed is None:
            print(f"{roll}: not a KITS roll number (expected 10 characters, like 23281A0506)")
            status = 1
            continue
        print(parsed.describe())
        if not parsed.known_branch:
            print(f"  branch code {parsed.branch_code} is not in roll_numbers.json")
            status = 1

    if args.list:
        table = roll_numbers.table()
        print(f"College code {table['college_code']} - {table['college_name']}")
        print(f"Course code {table['course_code']}; entry codes "
              + ", ".join(f"{code} {name}" for code, name in table["entry_codes"].items()))
        print(f"{'branch':<8}{'dept':<6}{'code':<6}{'regular':>8}{'lateral':>8}  name")
        for branch in table["branches"]:
            intake = branch.get("intake") or {}
            print(f"{branch['programme_code']:<8}{branch['department_code']:<6}{branch['branch_code']:<6}"
                  f"{intake.get('1', 0):>8}{intake.get('5', 0):>8}  {branch['name']}")
    return status


if __name__ == "__main__":
    raise SystemExit(main())
