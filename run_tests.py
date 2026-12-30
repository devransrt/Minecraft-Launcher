#!/usr/bin/env python3
"""
Automated Test Runner for ördex Launcher.
Executes 4-Tier test suite headlessly using Python standard library unittest.

Usage:
    python run_tests.py [--all] [--tier {1,2,3,4}] [--allow-skip-binary] [--json] [-v]
"""

import os
import sys
import time
import argparse
import unittest
import json

# ENFORCE headless Qt execution before any Qt/test import
os.environ["QT_QPA_PLATFORM"] = "offscreen"


def build_suite(tiers: list[int]) -> unittest.TestSuite:
    """Builds a test suite combining the specified tiers."""
    suite = unittest.TestSuite()
    loader = unittest.TestLoader()

    tier_modules = {
        1: "tests.test_tier1_features",
        2: "tests.test_tier2_boundaries",
        3: "tests.test_tier3_interactions",
        4: "tests.test_tier4_executable",
    }

    for tier in tiers:
        mod_name = tier_modules.get(tier)
        if mod_name:
            try:
                mod_suite = loader.loadTestsFromName(mod_name)
                suite.addTests(mod_suite)
            except Exception as e:
                print(f"[ERROR] Failed to load {mod_name}: {e}", file=sys.stderr)
                raise

    return suite


class CustomTestResult(unittest.TextTestResult):
    """Custom result collector tracking pass/fail/skip counts and execution duration."""

    def __init__(self, stream, descriptions, verbosity):
        super().__init__(stream, descriptions, verbosity)
        self.success_count = 0
        self.test_records = []

    def addSuccess(self, test):
        super().addSuccess(test)
        self.success_count += 1
        self.test_records.append({"name": str(test), "status": "PASS", "message": ""})

    def addFailure(self, test, err):
        super().addFailure(test, err)
        self.test_records.append({"name": str(test), "status": "FAIL", "message": self._exc_info_to_string(err, test)})

    def addError(self, test, err):
        super().addError(test, err)
        self.test_records.append({"name": str(test), "status": "ERROR", "message": self._exc_info_to_string(err, test)})

    def addSkip(self, test, reason):
        super().addSkip(test, reason)
        self.test_records.append({"name": str(test), "status": "SKIP", "message": reason})


def main():
    parser = argparse.ArgumentParser(description="ördex Launcher Automated Test Runner")
    parser.add_argument(
        "--all", action="store_true", default=False,
        help="Run all test tiers (1, 2, 3, and 4). Default if no tier is specified."
    )
    parser.add_argument(
        "--tier", type=int, choices=[1, 2, 3, 4], action="append",
        help="Specify which tier(s) to execute (e.g. --tier 1 --tier 2). Can be specified multiple times."
    )
    parser.add_argument(
        "--allow-skip-binary", action="store_true", default=True,
        help="Allow Tier 4 standalone binary tests to skip gracefully when dist/ordex_launcher.exe is not present."
    )
    parser.add_argument(
        "--json", action="store_true", default=False,
        help="Emit machine-readable JSON results to stdout."
    )
    parser.add_argument(
        "-v", "--verbose", action="count", default=1,
        help="Increase verbosity level."
    )

    args = parser.parse_args()

    # Determine selected tiers
    if args.tier:
        selected_tiers = sorted(list(set(args.tier)))
    else:
        selected_tiers = [1, 2, 3, 4]

    if not args.json:
        print("=" * 70)
        print("  🦆 ördex Launcher — Automated 4-Tier Test Runner")
        print("=" * 70)
        print(f"  Target Tiers: {', '.join(f'Tier {t}' for t in selected_tiers)}")
        print(f"  Headless Mode: QT_QPA_PLATFORM={os.environ.get('QT_QPA_PLATFORM')}")
        print(f"  Working Dir  : {os.getcwd()}")
        print("-" * 70)

    start_time = time.time()
    suite = build_suite(selected_tiers)

    # Execute tests
    runner = unittest.TextTestRunner(
        verbosity=args.verbose if not args.json else 0,
        resultclass=CustomTestResult,
        stream=sys.stdout if not args.json else open(os.devnull, "w")
    )

    result = runner.run(suite)
    duration = time.time() - start_time

    total_run = result.testsRun
    failures = len(result.failures)
    errors = len(result.errors)
    skipped = len(result.skipped)
    passed = result.success_count

    success = (failures == 0 and errors == 0)

    if args.json:
        payload = {
            "success": success,
            "duration": round(duration, 3),
            "tiers": selected_tiers,
            "total": total_run,
            "passed": passed,
            "failed": failures,
            "errors": errors,
            "skipped": skipped,
            "tests": result.test_records,
        }
        print(json.dumps(payload, indent=2))
    else:
        print("\n" + "=" * 70)
        print("  TEST EXECUTION SUMMARY")
        print("=" * 70)
        print(f"  Total Tests Executed : {total_run}")
        print(f"  Passed               : {passed}")
        print(f"  Skipped              : {skipped}")
        print(f"  Failed               : {failures}")
        print(f"  Errors               : {errors}")
        print(f"  Duration             : {duration:.2f} seconds")
        print("-" * 70)
        if success:
            print("  STATUS: [PASSED] All executed tests passed successfully!")
        else:
            print("  STATUS: [FAILED] One or more tests failed.")
        print("=" * 70)

    sys.exit(0 if success else 1)


if __name__ == "__main__":
    main()
