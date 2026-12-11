"""
Nexora AI Operating System — First-Run Setup & Guided Readiness CLI.

Usage:
    python nexora_setup.py
    python nexora_setup.py --skip-diagnostics
    python nexora_setup.py --json
"""

import argparse
import json
import sys
from pathlib import Path

# Add project root to path
ROOT_DIR = Path(__file__).resolve().parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from core.first_run import FirstRunReadinessEngine, run_first_run_cli, FirstRunVerdict


def main():
    parser = argparse.ArgumentParser(
        description="MEREV OS — First-Run Readiness & Guided Setup (Your intelligence. Your machine. Your future.)"
    )
    parser.add_argument(
        "--skip-diagnostics",
        action="store_true",
        help="Skip live kernel diagnostic execution (runs only static environment checks).",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="Output full readiness report as machine-readable JSON.",
    )

    args = parser.parse_args()

    if args.json:
        engine = FirstRunReadinessEngine(root_dir=ROOT_DIR)
        report = engine.evaluate_first_run_readiness(
            run_diagnostic=not args.skip_diagnostics
        )
        print(json.dumps(report.to_dict(), indent=2))
        return 0 if report.verdict != FirstRunVerdict.BLOCKED else 1

    return run_first_run_cli(run_diagnostic=not args.skip_diagnostics)


if __name__ == "__main__":
    sys.exit(main())
