#!/usr/bin/env python3
"""
Find files that haven't been modified in git for N days.

Usage:
    python find_stale_files.py [days] [--patterns "*.py,*.rs"] [--exclude "venv,target"]

Example:
    python find_stale_files.py 365 --patterns "*.py,*.json" --exclude ".venv,__pycache__"
"""

import argparse
import subprocess
import sys
from datetime import datetime, timedelta
from pathlib import Path


def get_file_last_modified(filepath: str) -> datetime | None:
    """Get the last git commit date for a file."""
    try:
        result = subprocess.run(
            ["git", "log", "-1", "--format=%ct", "--", filepath],
            capture_output=True,
            text=True,
            check=False,
        )
        if result.stdout.strip():
            return datetime.fromtimestamp(int(result.stdout.strip()))
    except (ValueError, subprocess.SubprocessError):
        pass
    return None


def should_exclude(filepath: Path, exclude_patterns: list[str]) -> bool:
    """Check if filepath matches any exclusion pattern."""
    path_str = str(filepath)
    for pattern in exclude_patterns:
        if pattern in path_str:
            return True
    return False


def find_stale_files(
    path: str = ".",
    days: int = 365,
    patterns: list[str] | None = None,
    exclude: list[str] | None = None,
) -> list[tuple[str, int]]:
    """
    Find files not modified in git for N days.

    Returns list of (filepath, days_stale) tuples sorted by staleness.
    """
    if patterns is None:
        patterns = ["*.py", "*.rs", "*.ts", "*.tsx", "*.json"]
    if exclude is None:
        exclude = [".git", "target", "node_modules", ".venv", "venv", "__pycache__"]

    cutoff = datetime.now() - timedelta(days=days)
    stale: list[tuple[str, int]] = []

    root = Path(path)

    for pattern in patterns:
        for filepath in root.rglob(pattern):
            # Skip excluded paths
            if should_exclude(filepath, exclude):
                continue

            # Skip if not a file
            if not filepath.is_file():
                continue

            last_mod = get_file_last_modified(str(filepath))
            if last_mod and last_mod < cutoff:
                days_stale = (datetime.now() - last_mod).days
                stale.append((str(filepath), days_stale))

    # Sort by staleness (most stale first)
    return sorted(stale, key=lambda x: -x[1])


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Find files not modified in git for N days"
    )
    parser.add_argument(
        "days",
        type=int,
        nargs="?",
        default=365,
        help="Days threshold (default: 365)",
    )
    parser.add_argument(
        "--patterns",
        type=str,
        default="*.py,*.rs,*.ts,*.tsx,*.json,*.csv",
        help="Comma-separated glob patterns (default: *.py,*.rs,*.ts,*.tsx,*.json,*.csv)",
    )
    parser.add_argument(
        "--exclude",
        type=str,
        default=".git,target,node_modules,.venv,venv,__pycache__",
        help="Comma-separated paths to exclude",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="Output as JSON",
    )
    parser.add_argument(
        "--path",
        type=str,
        default=".",
        help="Root path to search (default: current directory)",
    )

    args = parser.parse_args()

    patterns = [p.strip() for p in args.patterns.split(",")]
    exclude = [e.strip() for e in args.exclude.split(",")]

    stale_files = find_stale_files(
        path=args.path,
        days=args.days,
        patterns=patterns,
        exclude=exclude,
    )

    if args.json:
        import json

        output = [{"file": f, "days_stale": d} for f, d in stale_files]
        print(json.dumps(output, indent=2))
    else:
        if not stale_files:
            print(f"No files found that are stale (>{args.days} days without changes)")
            return 0

        print(f"Files not modified in >{args.days} days:\n")
        for filepath, days_stale in stale_files:
            print(f"  {days_stale:4d} days: {filepath}")

        print(f"\nTotal: {len(stale_files)} stale files")

    return 0 if not stale_files else 1


if __name__ == "__main__":
    sys.exit(main())
