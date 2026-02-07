"""
Enterprise Data Integrity Monitor — Main Entry Point
=====================================================
Runs all configured validation rules and generates audit reports.
"""

import argparse
import os
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from src.engine.rules_engine import RulesEngine
from src.models.validation_models import CheckStatus, ValidationType
from src.reports.integrity_report import IntegrityReportGenerator


STATUS_ICON = {
    CheckStatus.PASSED: "✅",
    CheckStatus.FAILED: "🔴",
    CheckStatus.WARNING: "⚠️",
    CheckStatus.SKIPPED: "⏭️",
}


def main():
    parser = argparse.ArgumentParser(description="Enterprise Data Integrity Monitor")
    parser.add_argument(
        "--check", choices=["schema", "integrity", "freshness", "reconciliation"],
        help="Run only a specific type of validation",
    )
    parser.add_argument(
        "--config", default="config/validation_rules.json",
        help="Path to validation rules config (default: config/validation_rules.json)",
    )
    parser.add_argument(
        "--data-dir", default="data",
        help="Path to data directory (default: data)",
    )
    parser.add_argument(
        "--output", default="reports_output",
        help="Output directory for reports (default: reports_output)",
    )
    args = parser.parse_args()

    print("=" * 60)
    print("  Enterprise Data Integrity Monitor")
    print(f"  Run: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print("=" * 60)

    # ── Load & Execute Rules ──
    engine = RulesEngine(config_path=args.config, data_dir=args.data_dir)
    rules = engine.load_rules()
    print(f"\n  Loaded {len(rules)} validation rules")

    if args.check:
        print(f"  Filter: {args.check} checks only")

    report = engine.run_all(filter_type=args.check)
    summary = report.summary()

    # ── Print Results by Category ──
    for vtype in ValidationType:
        typed = report.get_by_type(vtype)
        if not typed:
            continue
        print(f"\n[{vtype.value.replace('_', ' ').title()}]")
        for r in typed:
            icon = STATUS_ICON.get(r.status, "❓")
            src = r.source.ljust(25)
            print(f"  {icon} {src} — {r.message}")

    # ── Summary ──
    print(f"\n{'=' * 60}")
    print(f"  Overall: {summary['passed']}/{summary['total_checks']} checks passed", end="")
    if summary["warnings"] > 0:
        print(f" | {summary['warnings']} warning(s)", end="")
    if summary["failed"] > 0:
        print(f" | {summary['failed']} critical", end="")
    print()
    print(f"  Pass Rate: {summary['pass_rate']}%")

    if summary["critical_findings"] > 0:
        print(f"\n  ⚠️  {summary['critical_findings']} critical finding(s) require attention:")
        for f in report.critical_findings:
            print(f"     • [{f.rule_id}] {f.source}: {f.message}")

    # ── Generate Reports ──
    reporter = IntegrityReportGenerator(output_dir=args.output)
    paths = reporter.save_reports(report)
    print(f"\n  Reports saved:")
    print(f"    Markdown: {paths['markdown']}")
    print(f"    HTML:     {paths['html']}")
    print("=" * 60)

    # Exit with non-zero if any critical failures
    if summary["failed"] > 0:
        sys.exit(1)


if __name__ == "__main__":
    main()
