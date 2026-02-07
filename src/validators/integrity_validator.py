"""
Integrity Validator
====================
Validates referential integrity, detects duplicates, checks value
ranges, and verifies cross-system ID consistency.
"""

import time
from typing import Dict, List, Optional, Set

import pandas as pd

from src.models.validation_models import (
    CheckResult, CheckStatus, Severity, ValidationFinding,
    ValidationRule, ValidationType,
)


class IntegrityValidator:
    """Validates data integrity across and within data sources."""

    def validate_referential_integrity(
        self,
        source_df: pd.DataFrame,
        target_df: pd.DataFrame,
        rule: ValidationRule,
    ) -> CheckResult:
        """Verify foreign key relationships between two datasets."""
        start = time.time()
        source_col = rule.params.get("source_column", "")
        target_col = rule.params.get("target_column", "")
        findings = []

        if source_col not in source_df.columns or target_col not in target_df.columns:
            return CheckResult(
                rule_id=rule.rule_id,
                rule_name=rule.name,
                validation_type=ValidationType.INTEGRITY,
                source=rule.source,
                status=CheckStatus.SKIPPED,
                message=f"Column not found: {source_col} or {target_col}",
            )

        source_ids = set(source_df[source_col].dropna().unique())
        target_ids = set(target_df[target_col].dropna().unique())
        orphans = source_ids - target_ids
        match_pct = round(((len(source_ids) - len(orphans)) / max(len(source_ids), 1)) * 100, 1)

        if orphans:
            findings.append(ValidationFinding(
                rule_id=rule.rule_id,
                source=rule.source,
                check="referential_integrity",
                severity=rule.severity,
                message=f"{len(orphans)} orphan record(s) — {source_col} not found in target",
                affected_records=len(orphans),
                sample_values=list(orphans)[:10],
            ))

        elapsed = (time.time() - start) * 1000
        return CheckResult(
            rule_id=rule.rule_id,
            rule_name=rule.name,
            validation_type=ValidationType.INTEGRITY,
            source=rule.source,
            status=CheckStatus.FAILED if orphans else CheckStatus.PASSED,
            message=f"{match_pct}% match ({len(source_ids) - len(orphans)}/{len(source_ids)} IDs)",
            findings=findings,
            execution_time_ms=round(elapsed, 2),
        )

    def validate_duplicates(
        self, df: pd.DataFrame, rule: ValidationRule
    ) -> CheckResult:
        """Detect duplicate records based on key columns."""
        start = time.time()
        key_columns = rule.params.get("key_columns", [])
        findings = []

        valid_cols = [c for c in key_columns if c in df.columns]
        if not valid_cols:
            return CheckResult(
                rule_id=rule.rule_id,
                rule_name=rule.name,
                validation_type=ValidationType.INTEGRITY,
                source=rule.source,
                status=CheckStatus.SKIPPED,
                message="No valid key columns found",
            )

        duplicates = df[df.duplicated(subset=valid_cols, keep=False)]
        dup_count = len(duplicates)

        if dup_count > 0:
            dup_groups = duplicates.groupby(valid_cols).size().reset_index(name="count")
            dup_groups = dup_groups[dup_groups["count"] > 1]
            samples = dup_groups.head(5).to_dict("records")

            findings.append(ValidationFinding(
                rule_id=rule.rule_id,
                source=rule.source,
                check="duplicates",
                severity=rule.severity,
                message=f"{dup_count} duplicate record(s) on key: {', '.join(valid_cols)}",
                affected_records=dup_count,
                sample_values=samples,
            ))

        elapsed = (time.time() - start) * 1000
        return CheckResult(
            rule_id=rule.rule_id,
            rule_name=rule.name,
            validation_type=ValidationType.INTEGRITY,
            source=rule.source,
            status=CheckStatus.FAILED if dup_count > 0 else CheckStatus.PASSED,
            message=f"{'No' if dup_count == 0 else dup_count} duplicate(s) on [{', '.join(valid_cols)}]",
            findings=findings,
            execution_time_ms=round(elapsed, 2),
        )

    def validate_value_range(
        self, df: pd.DataFrame, rule: ValidationRule
    ) -> CheckResult:
        """Validate numeric column values fall within expected range."""
        start = time.time()
        column = rule.params.get("column", "")
        min_val = rule.params.get("min_value")
        max_val = rule.params.get("max_value")
        findings = []

        if column not in df.columns:
            return CheckResult(
                rule_id=rule.rule_id,
                rule_name=rule.name,
                validation_type=ValidationType.INTEGRITY,
                source=rule.source,
                status=CheckStatus.SKIPPED,
                message=f"Column '{column}' not found",
            )

        series = pd.to_numeric(df[column], errors="coerce").dropna()
        out_of_range = pd.Series(dtype=float)

        if min_val is not None and max_val is not None:
            out_of_range = series[(series < min_val) | (series > max_val)]
        elif min_val is not None:
            out_of_range = series[series < min_val]
        elif max_val is not None:
            out_of_range = series[series > max_val]

        if len(out_of_range) > 0:
            findings.append(ValidationFinding(
                rule_id=rule.rule_id,
                source=rule.source,
                check="value_range",
                severity=rule.severity,
                message=f"{len(out_of_range)} value(s) outside range [{min_val}, {max_val}]",
                affected_records=len(out_of_range),
                sample_values=out_of_range.head(5).tolist(),
            ))

        elapsed = (time.time() - start) * 1000
        return CheckResult(
            rule_id=rule.rule_id,
            rule_name=rule.name,
            validation_type=ValidationType.INTEGRITY,
            source=rule.source,
            status=CheckStatus.FAILED if len(out_of_range) > 0 else CheckStatus.PASSED,
            message=f"{len(series) - len(out_of_range)}/{len(series)} values within range",
            findings=findings,
            execution_time_ms=round(elapsed, 2),
        )

    def validate_unique(
        self, df: pd.DataFrame, rule: ValidationRule
    ) -> CheckResult:
        """Validate that a column contains only unique values."""
        start = time.time()
        column = rule.params.get("column", "")
        findings = []

        if column not in df.columns:
            return CheckResult(
                rule_id=rule.rule_id,
                rule_name=rule.name,
                validation_type=ValidationType.INTEGRITY,
                source=rule.source,
                status=CheckStatus.SKIPPED,
                message=f"Column '{column}' not found",
            )

        dups = df[df[column].duplicated(keep=False)]
        if len(dups) > 0:
            dup_values = dups[column].value_counts().head(5).to_dict()
            findings.append(ValidationFinding(
                rule_id=rule.rule_id,
                source=rule.source,
                check="unique",
                severity=rule.severity,
                message=f"{len(dups)} non-unique value(s) in '{column}'",
                affected_records=len(dups),
                sample_values=list(dup_values.keys()),
            ))

        elapsed = (time.time() - start) * 1000
        return CheckResult(
            rule_id=rule.rule_id,
            rule_name=rule.name,
            validation_type=ValidationType.INTEGRITY,
            source=rule.source,
            status=CheckStatus.FAILED if len(dups) > 0 else CheckStatus.PASSED,
            message=f"{'All' if len(dups) == 0 else f'{len(df) - len(dups)}/{len(df)}'} values unique in '{column}'",
            findings=findings,
            execution_time_ms=round(elapsed, 2),
        )
