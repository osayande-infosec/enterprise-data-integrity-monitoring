"""
Cross-System Reconciliation
=============================
Compares record counts and aggregated values between source
and target systems to detect discrepancies.
"""

import time
from typing import Dict, Optional

import pandas as pd

from src.models.validation_models import (
    CheckResult, CheckStatus, Severity, ValidationFinding,
    ValidationRule, ValidationType,
)


class ReconciliationValidator:
    """Validates data consistency between source and target systems."""

    def validate_row_count(
        self,
        source_df: pd.DataFrame,
        target_df: pd.DataFrame,
        rule: ValidationRule,
    ) -> CheckResult:
        """Compare record counts between source and target datasets."""
        start = time.time()
        variance_threshold_pct = rule.params.get("variance_threshold_pct", 0)
        source_filter = rule.params.get("source_filter", {})
        target_filter = rule.params.get("target_filter", {})
        findings = []

        src = self._apply_filter(source_df, source_filter)
        tgt = self._apply_filter(target_df, target_filter)

        src_count = len(src)
        tgt_count = len(tgt)
        diff = abs(src_count - tgt_count)
        variance_pct = round((diff / max(src_count, 1)) * 100, 2)
        exceeds = variance_pct > variance_threshold_pct

        if exceeds:
            findings.append(ValidationFinding(
                rule_id=rule.rule_id,
                source=rule.source,
                check="row_count",
                severity=rule.severity,
                message=f"Row count variance {variance_pct}% exceeds threshold {variance_threshold_pct}%",
                details={
                    "source_count": src_count,
                    "target_count": tgt_count,
                    "difference": diff,
                    "variance_pct": variance_pct,
                },
            ))

        elapsed = (time.time() - start) * 1000
        return CheckResult(
            rule_id=rule.rule_id,
            rule_name=rule.name,
            validation_type=ValidationType.RECONCILIATION,
            source=rule.source,
            status=CheckStatus.WARNING if exceeds else CheckStatus.PASSED,
            message=f"Source={src_count}, Target={tgt_count} ({variance_pct}% variance)",
            findings=findings,
            execution_time_ms=round(elapsed, 2),
        )

    def validate_value_match(
        self,
        source_df: pd.DataFrame,
        target_df: pd.DataFrame,
        rule: ValidationRule,
    ) -> CheckResult:
        """Compare aggregated values (sum, count) between datasets."""
        start = time.time()
        source_column = rule.params.get("source_column", "")
        target_column = rule.params.get("target_column", source_column)
        aggregation = rule.params.get("aggregation", "sum")
        variance_threshold_pct = rule.params.get("variance_threshold_pct", 0)
        findings = []

        if source_column not in source_df.columns or target_column not in target_df.columns:
            return CheckResult(
                rule_id=rule.rule_id,
                rule_name=rule.name,
                validation_type=ValidationType.RECONCILIATION,
                source=rule.source,
                status=CheckStatus.SKIPPED,
                message=f"Column not found: {source_column} or {target_column}",
            )

        src_val = self._aggregate(source_df[source_column], aggregation)
        tgt_val = self._aggregate(target_df[target_column], aggregation)
        diff = abs(src_val - tgt_val)
        variance_pct = round((diff / max(abs(src_val), 1)) * 100, 2)
        exceeds = variance_pct > variance_threshold_pct

        if exceeds:
            findings.append(ValidationFinding(
                rule_id=rule.rule_id,
                source=rule.source,
                check="value_match",
                severity=rule.severity,
                message=f"{aggregation}({source_column}) variance {variance_pct}% exceeds threshold",
                details={
                    "source_value": round(src_val, 2),
                    "target_value": round(tgt_val, 2),
                    "aggregation": aggregation,
                    "variance_pct": variance_pct,
                },
            ))

        elapsed = (time.time() - start) * 1000
        return CheckResult(
            rule_id=rule.rule_id,
            rule_name=rule.name,
            validation_type=ValidationType.RECONCILIATION,
            source=rule.source,
            status=CheckStatus.WARNING if exceeds else CheckStatus.PASSED,
            message=f"{aggregation}({source_column}): Source={round(src_val,2)}, Target={round(tgt_val,2)}",
            findings=findings,
            execution_time_ms=round(elapsed, 2),
        )

    def _apply_filter(self, df: pd.DataFrame, filters: Dict) -> pd.DataFrame:
        """Apply column=value filters to a dataframe."""
        result = df
        for col, val in filters.items():
            if col in result.columns:
                result = result[result[col] == val]
        return result

    def _aggregate(self, series: pd.Series, method: str) -> float:
        """Apply an aggregation method to a series."""
        numeric = pd.to_numeric(series, errors="coerce").dropna()
        if method == "sum":
            return numeric.sum()
        elif method == "mean":
            return numeric.mean()
        elif method == "count":
            return float(len(numeric))
        elif method == "max":
            return numeric.max()
        elif method == "min":
            return numeric.min()
        return numeric.sum()
