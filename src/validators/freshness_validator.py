"""
Freshness Validator
====================
Checks data source freshness by comparing file modification times
and last-record timestamps against configurable thresholds.
"""

import os
import time
from datetime import datetime, timedelta
from typing import Dict, Optional

import pandas as pd

from src.models.validation_models import (
    CheckResult, CheckStatus, Severity, ValidationFinding,
    ValidationRule, ValidationType,
)


class FreshnessValidator:
    """Validates data source freshness and update windows."""

    def validate_file_freshness(
        self, file_path: str, rule: ValidationRule
    ) -> CheckResult:
        """Check if a file was modified within the expected window."""
        start = time.time()
        max_age_hours = rule.params.get("max_age_hours", 24)
        findings = []

        if not os.path.exists(file_path):
            return CheckResult(
                rule_id=rule.rule_id,
                rule_name=rule.name,
                validation_type=ValidationType.FRESHNESS,
                source=rule.source,
                status=CheckStatus.SKIPPED,
                message=f"File not found: {file_path}",
            )

        mod_time = datetime.fromtimestamp(os.path.getmtime(file_path))
        age = datetime.now() - mod_time
        age_hours = round(age.total_seconds() / 3600, 1)

        is_stale = age_hours > max_age_hours

        if is_stale:
            findings.append(ValidationFinding(
                rule_id=rule.rule_id,
                source=rule.source,
                check="file_freshness",
                severity=Severity.CRITICAL if age_hours > max_age_hours * 3 else Severity.WARNING,
                message=f"Data is {age_hours}h old (threshold: {max_age_hours}h)",
                details={
                    "last_modified": mod_time.isoformat(),
                    "age_hours": age_hours,
                    "threshold_hours": max_age_hours,
                },
            ))

        elapsed = (time.time() - start) * 1000
        return CheckResult(
            rule_id=rule.rule_id,
            rule_name=rule.name,
            validation_type=ValidationType.FRESHNESS,
            source=rule.source,
            status=CheckStatus.FAILED if is_stale else CheckStatus.PASSED,
            message=f"Updated {age_hours}h ago (threshold: {max_age_hours}h)"
                    + (" — STALE" if is_stale else ""),
            findings=findings,
            execution_time_ms=round(elapsed, 2),
        )

    def validate_record_freshness(
        self, df: pd.DataFrame, rule: ValidationRule
    ) -> CheckResult:
        """Check if the latest record timestamp is within expected window."""
        start = time.time()
        timestamp_column = rule.params.get("timestamp_column", "")
        max_age_hours = rule.params.get("max_age_hours", 24)
        findings = []

        if timestamp_column not in df.columns:
            return CheckResult(
                rule_id=rule.rule_id,
                rule_name=rule.name,
                validation_type=ValidationType.FRESHNESS,
                source=rule.source,
                status=CheckStatus.SKIPPED,
                message=f"Timestamp column '{timestamp_column}' not found",
            )

        timestamps = pd.to_datetime(df[timestamp_column], errors="coerce").dropna()
        if timestamps.empty:
            return CheckResult(
                rule_id=rule.rule_id,
                rule_name=rule.name,
                validation_type=ValidationType.FRESHNESS,
                source=rule.source,
                status=CheckStatus.SKIPPED,
                message="No valid timestamps found",
            )

        latest = timestamps.max()
        age = datetime.now() - latest
        age_hours = round(age.total_seconds() / 3600, 1)
        is_stale = age_hours > max_age_hours

        if is_stale:
            findings.append(ValidationFinding(
                rule_id=rule.rule_id,
                source=rule.source,
                check="record_freshness",
                severity=Severity.CRITICAL if age_hours > max_age_hours * 3 else Severity.WARNING,
                message=f"Latest record is {age_hours}h old (threshold: {max_age_hours}h)",
                details={
                    "latest_record": latest.isoformat(),
                    "age_hours": age_hours,
                    "threshold_hours": max_age_hours,
                },
            ))

        elapsed = (time.time() - start) * 1000
        return CheckResult(
            rule_id=rule.rule_id,
            rule_name=rule.name,
            validation_type=ValidationType.FRESHNESS,
            source=rule.source,
            status=CheckStatus.FAILED if is_stale else CheckStatus.PASSED,
            message=f"Latest record: {latest.strftime('%Y-%m-%d %H:%M')} ({age_hours}h ago)",
            findings=findings,
            execution_time_ms=round(elapsed, 2),
        )
