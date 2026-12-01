#!/usr/bin/env python3

import argparse
import sys
import xml.etree.ElementTree as ET
from pathlib import Path


def read_coverage_report(path: Path, label: str) -> tuple[int, int]:
    if not path.is_file():
        raise ValueError(f"{label} coverage report is missing: {path}")

    try:
        root = ET.parse(path).getroot()
    except (ET.ParseError, OSError) as exc:
        raise ValueError(f"{label} coverage report is invalid: {exc}") from exc

    if root.tag != "coverage":
        raise ValueError(f"{label} report is not a Cobertura coverage report.")

    try:
        total = int(root.attrib["lines-valid"])
        covered = int(root.attrib["lines-covered"])
    except (KeyError, ValueError) as exc:
        raise ValueError(
            f"{label} report must contain integer lines-valid "
            "and lines-covered attributes."
        ) from exc

    if total <= 0 or covered < 0 or covered > total:
        raise ValueError(
            f"{label} report has invalid totals: "
            f"{covered} covered out of {total}."
        )

    return covered, total


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Enforce a weighted application-wide line coverage threshold."
    )
    parser.add_argument("--backend", type=Path, required=True)
    parser.add_argument("--frontend", type=Path, required=True)
    parser.add_argument("--minimum", type=float, default=80.0)
    args = parser.parse_args()

    if not 0 < args.minimum <= 100:
        print("ERROR: Minimum coverage must be greater than 0 and at most 100.")
        return 2

    try:
        backend_covered, backend_total = read_coverage_report(
            args.backend, "Backend"
        )
        frontend_covered, frontend_total = read_coverage_report(
            args.frontend, "Frontend"
        )
    except ValueError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2

    covered = backend_covered + frontend_covered
    total = backend_total + frontend_total
    percentage = covered / total * 100

    print("Application-wide line coverage")
    print(f"  Backend:  {backend_covered}/{backend_total}")
    print(f"  Frontend: {frontend_covered}/{frontend_total}")
    print(f"  Combined: {covered}/{total} ({percentage:.2f}%)")
    print(f"  Required: {args.minimum:.2f}%")

    if percentage < args.minimum:
        print("FAIL: Application-wide coverage is below the required threshold.")
        return 1

    print("PASS: Application-wide coverage meets the required threshold.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())