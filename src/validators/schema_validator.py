"""
Schema Validator
=================
Validates data source schemas: column presence, data types,
format patterns, and required field constraints.
"""

import re
import time
from typing import Any, Dict, List

import pandas as pd

from src.models.validation_models import (
    CheckResult, CheckStatus, Severity, ValidationFinding,
    ValidationRule, ValidationType,
)


class SchemaValidator:
    """Validates data source schemas against expected definitions."""

    def validate_required_columns(
        self, df: pd.DataFrame, rule: ValidationRule
    ) -> CheckResult:
        """Check that all required columns exist in the dataframe."""
        start = time.time()
        required = rule.params.get("columns", [])
        missing = [c for c in required if c not in df.columns]

        findings = []
        if missing:
            findings.append(ValidationFinding(
                rule_id=rule.rule_id,
                source=rule.source,
                check="required_columns",
                severity=Severity.CRITICAL,
                message=f"Missing {len(missing)} required column(s)",
                details={"missing_columns": missing},
            ))

        elapsed = (time.time() - start) * 1000
        present = len(required) - len(missing)

        return CheckResult(
            rule_id=rule.rule_id,
            rule_name=rule.name,
            validation_type=ValidationType.SCHEMA,
            source=rule.source,
            status=CheckStatus.FAILED if missing else CheckStatus.PASSED,
            message=(
                f"{present}/{len(required)} required columns present"
                + (f" — missing: {', '.join(missing)}" if missing else "")
            ),
            findings=findings,
            execution_time_ms=round(elapsed, 2),
        )

    def validate_data_types(
        self, df: pd.DataFrame, rule: ValidationRule
    ) -> CheckResult:
        """Validate column data types match expected definitions."""
        start = time.time()
        expected_types = rule.params.get("column_types", {})
        findings = []
        mismatches = []

        type_map = {
            "int": ["int64", "int32", "Int64"],
            "float": ["float64", "float32", "Float64"],
            "str": ["object", "string"],
            "bool": ["bool", "boolean"],
            "datetime": ["datetime64[ns]", "datetime64"],
        }

        for col, expected in expected_types.items():
            if col not in df.columns:
                continue
            actual = str(df[col].dtype)
            valid_types = type_map.get(expected, [expected])
            if actual not in valid_types:
                mismatches.append({"column": col, "expected": expected, "actual": actual})

        if mismatches:
            findings.append(ValidationFinding(
                rule_id=rule.rule_id,
                source=rule.source,
                check="data_types",
                severity=Severity.WARNING,
                message=f"{len(mismatches)} column type mismatch(es)",
                details={"mismatches": mismatches},
            ))

        elapsed = (time.time() - start) * 1000
        return CheckResult(
            rule_id=rule.rule_id,
            rule_name=rule.name,
            validation_type=ValidationType.SCHEMA,
            source=rule.source,
            status=CheckStatus.WARNING if mismatches else CheckStatus.PASSED,
            message=(
                f"{len(expected_types) - len(mismatches)}/{len(expected_types)} types valid"
                + (f" — {len(mismatches)} mismatch(es)" if mismatches else "")
            ),
            findings=findings,
            execution_time_ms=round((time.time() - start) * 1000, 2),
        )

    def validate_format_pattern(
        self, df: pd.DataFrame, rule: ValidationRule
    ) -> CheckResult:
        """Validate column values match a regex format pattern."""
        start = time.time()
        column = rule.params.get("column", "")
        pattern = rule.params.get("pattern", "")
        findings = []

        if column not in df.columns:
            return CheckResult(
                rule_id=rule.rule_id,
                rule_name=rule.name,
                validation_type=ValidationType.SCHEMA,
                source=rule.source,
                status=CheckStatus.SKIPPED,
                message=f"Column '{column}' not found",
            )

        series = df[column].dropna().astype(str)
        non_matching = series[~series.str.match(pattern, na=False)]

        if len(non_matching) > 0:
            findings.append(ValidationFinding(
                rule_id=rule.rule_id,
                source=rule.source,
                check="format_pattern",
                severity=rule.severity,
                message=f"{len(non_matching)} value(s) don't match pattern '{pattern}'",
                affected_records=len(non_matching),
                sample_values=non_matching.head(5).tolist(),
            ))

        elapsed = (time.time() - start) * 1000
        return CheckResult(
            rule_id=rule.rule_id,
            rule_name=rule.name,
            validation_type=ValidationType.SCHEMA,
            source=rule.source,
            status=CheckStatus.FAILED if non_matching.any() else CheckStatus.PASSED,
            message=f"{len(series) - len(non_matching)}/{len(series)} values match pattern",
            findings=findings,
            execution_time_ms=round(elapsed, 2),
        )

    def validate_not_null(
        self, df: pd.DataFrame, rule: ValidationRule
    ) -> CheckResult:
        """Validate that specified columns have no null values."""
        start = time.time()
        columns = rule.params.get("columns", [])
        threshold_pct = rule.params.get("null_threshold_pct", 0)
        findings = []
        violations = []

        for col in columns:
            if col not in df.columns:
                continue
            null_count = df[col].isna().sum()
            null_pct = round((null_count / len(df)) * 100, 2) if len(df) > 0 else 0
            if null_pct > threshold_pct:
                violations.append({
                    "column": col,
                    "null_count": int(null_count),
                    "null_pct": null_pct,
                })

        if violations:
            findings.append(ValidationFinding(
                rule_id=rule.rule_id,
                source=rule.source,
                check="not_null",
                severity=rule.severity,
                message=f"{len(violations)} column(s) exceed null threshold ({threshold_pct}%)",
                details={"violations": violations},
                affected_records=sum(v["null_count"] for v in violations),
            ))

        elapsed = (time.time() - start) * 1000
        return CheckResult(
            rule_id=rule.rule_id,
            rule_name=rule.name,
            validation_type=ValidationType.SCHEMA,
            source=rule.source,
            status=CheckStatus.FAILED if violations else CheckStatus.PASSED,
            message=f"{len(columns) - len(violations)}/{len(columns)} columns within null threshold",
            findings=findings,
            execution_time_ms=round(elapsed, 2),
        )
