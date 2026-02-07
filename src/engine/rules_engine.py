"""
Validation Rules Engine
========================
Loads validation rules from JSON configuration and dispatches
each rule to the appropriate validator for execution.
"""

import json
import os
from pathlib import Path
from typing import Dict, List, Optional

import pandas as pd

from src.models.validation_models import (
    CheckResult, CheckStatus, ValidationReport, ValidationRule, ValidationType,
)
from src.validators.schema_validator import SchemaValidator
from src.validators.integrity_validator import IntegrityValidator
from src.validators.freshness_validator import FreshnessValidator
from src.validators.reconciliation import ReconciliationValidator


class RulesEngine:
    """
    Loads validation rules from JSON config, resolves data sources,
    and executes each rule through the appropriate validator.
    """

    def __init__(self, config_path: str = "config/validation_rules.json", data_dir: str = "data"):
        self.config_path = config_path
        self.data_dir = Path(data_dir)
        self.rules: List[ValidationRule] = []
        self._dataframes: Dict[str, pd.DataFrame] = {}

        # Validators
        self.schema_validator = SchemaValidator()
        self.integrity_validator = IntegrityValidator()
        self.freshness_validator = FreshnessValidator()
        self.reconciliation_validator = ReconciliationValidator()

    def load_rules(self) -> List[ValidationRule]:
        """Load and parse validation rules from JSON configuration."""
        with open(self.config_path, "r", encoding="utf-8") as f:
            config = json.load(f)

        self.rules = [
            ValidationRule.from_dict(r)
            for r in config.get("rules", [])
            if r.get("enabled", True)
        ]
        return self.rules

    def load_data_source(self, source_name: str) -> pd.DataFrame:
        """Load a data source file into a DataFrame (cached)."""
        if source_name in self._dataframes:
            return self._dataframes[source_name]

        path = self.data_dir / source_name
        if not path.exists():
            raise FileNotFoundError(f"Data source not found: {path}")

        if path.suffix == ".csv":
            df = pd.read_csv(path)
        elif path.suffix == ".json":
            df = pd.read_json(path)
        else:
            raise ValueError(f"Unsupported file format: {path.suffix}")

        self._dataframes[source_name] = df
        return df

    def run_all(self, filter_type: Optional[str] = None) -> ValidationReport:
        """Execute all loaded rules and return a ValidationReport."""
        if not self.rules:
            self.load_rules()

        rules = self.rules
        if filter_type:
            vtype = ValidationType(filter_type)
            rules = [r for r in rules if r.validation_type == vtype]

        report = ValidationReport()
        for rule in rules:
            result = self._execute_rule(rule)
            report.results.append(result)

        return report

    def _execute_rule(self, rule: ValidationRule) -> CheckResult:
        """Dispatch a rule to its appropriate validator."""
        try:
            if rule.validation_type == ValidationType.SCHEMA:
                return self._run_schema_check(rule)
            elif rule.validation_type == ValidationType.INTEGRITY:
                return self._run_integrity_check(rule)
            elif rule.validation_type == ValidationType.FRESHNESS:
                return self._run_freshness_check(rule)
            elif rule.validation_type == ValidationType.RECONCILIATION:
                return self._run_reconciliation_check(rule)
            else:
                return CheckResult(
                    rule_id=rule.rule_id,
                    rule_name=rule.name,
                    validation_type=rule.validation_type,
                    source=rule.source,
                    status=CheckStatus.SKIPPED,
                    message=f"Unknown validation type: {rule.validation_type}",
                )
        except Exception as e:
            return CheckResult(
                rule_id=rule.rule_id,
                rule_name=rule.name,
                validation_type=rule.validation_type,
                source=rule.source,
                status=CheckStatus.FAILED,
                message=f"Error executing rule: {str(e)}",
            )

    def _run_schema_check(self, rule: ValidationRule) -> CheckResult:
        """Execute a schema validation rule."""
        df = self.load_data_source(rule.source)
        check_map = {
            "required_columns": self.schema_validator.validate_required_columns,
            "data_types": self.schema_validator.validate_data_types,
            "format_pattern": self.schema_validator.validate_format_pattern,
            "not_null": self.schema_validator.validate_not_null,
        }
        handler = check_map.get(rule.check)
        if handler:
            return handler(df, rule)
        return CheckResult(
            rule_id=rule.rule_id, rule_name=rule.name,
            validation_type=ValidationType.SCHEMA, source=rule.source,
            status=CheckStatus.SKIPPED, message=f"Unknown schema check: {rule.check}",
        )

    def _run_integrity_check(self, rule: ValidationRule) -> CheckResult:
        """Execute an integrity validation rule."""
        check_map = {
            "referential_integrity": self._ref_integrity,
            "duplicates": self._duplicates,
            "value_range": self._value_range,
            "unique": self._unique,
        }
        handler = check_map.get(rule.check)
        if handler:
            return handler(rule)
        return CheckResult(
            rule_id=rule.rule_id, rule_name=rule.name,
            validation_type=ValidationType.INTEGRITY, source=rule.source,
            status=CheckStatus.SKIPPED, message=f"Unknown integrity check: {rule.check}",
        )

    def _ref_integrity(self, rule: ValidationRule) -> CheckResult:
        source_df = self.load_data_source(rule.source)
        target_source = rule.params.get("target_source", "")
        target_df = self.load_data_source(target_source)
        return self.integrity_validator.validate_referential_integrity(source_df, target_df, rule)

    def _duplicates(self, rule: ValidationRule) -> CheckResult:
        df = self.load_data_source(rule.source)
        return self.integrity_validator.validate_duplicates(df, rule)

    def _value_range(self, rule: ValidationRule) -> CheckResult:
        df = self.load_data_source(rule.source)
        return self.integrity_validator.validate_value_range(df, rule)

    def _unique(self, rule: ValidationRule) -> CheckResult:
        df = self.load_data_source(rule.source)
        return self.integrity_validator.validate_unique(df, rule)

    def _run_freshness_check(self, rule: ValidationRule) -> CheckResult:
        """Execute a freshness validation rule."""
        if rule.check == "file_freshness":
            file_path = str(self.data_dir / rule.source)
            return self.freshness_validator.validate_file_freshness(file_path, rule)
        elif rule.check == "record_freshness":
            df = self.load_data_source(rule.source)
            return self.freshness_validator.validate_record_freshness(df, rule)
        return CheckResult(
            rule_id=rule.rule_id, rule_name=rule.name,
            validation_type=ValidationType.FRESHNESS, source=rule.source,
            status=CheckStatus.SKIPPED, message=f"Unknown freshness check: {rule.check}",
        )

    def _run_reconciliation_check(self, rule: ValidationRule) -> CheckResult:
        """Execute a reconciliation validation rule."""
        source_df = self.load_data_source(rule.source)
        target_source = rule.params.get("target_source", "")
        target_df = self.load_data_source(target_source)

        if rule.check == "row_count":
            return self.reconciliation_validator.validate_row_count(source_df, target_df, rule)
        elif rule.check == "value_match":
            return self.reconciliation_validator.validate_value_match(source_df, target_df, rule)
        return CheckResult(
            rule_id=rule.rule_id, rule_name=rule.name,
            validation_type=ValidationType.RECONCILIATION, source=rule.source,
            status=CheckStatus.SKIPPED, message=f"Unknown reconciliation check: {rule.check}",
        )
