"""
Unit Tests — Enterprise Data Integrity Monitoring
===================================================
"""

import os
import sys
import tempfile
import unittest
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).parent.parent))

from src.models.validation_models import (
    CheckStatus, Severity, ValidationType,
    ValidationRule, ValidationFinding, CheckResult, ValidationReport,
)
from src.validators.schema_validator import SchemaValidator
from src.validators.integrity_validator import IntegrityValidator
from src.validators.freshness_validator import FreshnessValidator
from src.validators.reconciliation import ReconciliationValidator
from src.engine.rules_engine import RulesEngine
from src.reports.integrity_report import IntegrityReportGenerator


def _make_rule(**kwargs) -> ValidationRule:
    """Helper to create a ValidationRule with defaults."""
    defaults = {
        "rule_id": "TEST-001",
        "name": "Test Rule",
        "validation_type": ValidationType.SCHEMA,
        "source": "test.csv",
        "check": "required_columns",
        "params": {},
        "severity": Severity.WARNING,
    }
    defaults.update(kwargs)
    return ValidationRule(**defaults)


class TestValidationModels(unittest.TestCase):

    def test_validation_report_summary(self):
        report = ValidationReport()
        report.results = [
            CheckResult(rule_id="R1", rule_name="Rule 1", validation_type=ValidationType.SCHEMA,
                        source="a.csv", status=CheckStatus.PASSED, message="OK"),
            CheckResult(rule_id="R2", rule_name="Rule 2", validation_type=ValidationType.INTEGRITY,
                        source="b.csv", status=CheckStatus.FAILED, message="Bad",
                        findings=[ValidationFinding(
                            rule_id="R2", source="b.csv", check="duplicates",
                            severity=Severity.CRITICAL, message="Duplicates found",
                        )]),
            CheckResult(rule_id="R3", rule_name="Rule 3", validation_type=ValidationType.FRESHNESS,
                        source="c.csv", status=CheckStatus.WARNING, message="Stale"),
        ]
        s = report.summary()
        self.assertEqual(s["total_checks"], 3)
        self.assertEqual(s["passed"], 1)
        self.assertEqual(s["failed"], 1)
        self.assertEqual(s["warnings"], 1)
        self.assertEqual(s["critical_findings"], 1)
        self.assertAlmostEqual(s["pass_rate"], 33.3, places=1)

    def test_rule_from_dict(self):
        data = {
            "rule_id": "SCH-001",
            "name": "Test Schema",
            "type": "schema",
            "source": "test.csv",
            "check": "required_columns",
            "params": {"columns": ["id", "name"]},
            "severity": "critical",
        }
        rule = ValidationRule.from_dict(data)
        self.assertEqual(rule.rule_id, "SCH-001")
        self.assertEqual(rule.validation_type, ValidationType.SCHEMA)
        self.assertEqual(rule.severity, Severity.CRITICAL)


class TestSchemaValidator(unittest.TestCase):

    def setUp(self):
        self.validator = SchemaValidator()
        self.df = pd.DataFrame({
            "id": [1, 2, 3],
            "name": ["Alice", "Bob", None],
            "email": ["alice@test.com", "bob@test.com", "invalid"],
            "salary": [5000.0, 6000.0, 7000.0],
        })

    def test_required_columns_pass(self):
        rule = _make_rule(check="required_columns", params={"columns": ["id", "name"]})
        result = self.validator.validate_required_columns(self.df, rule)
        self.assertEqual(result.status, CheckStatus.PASSED)

    def test_required_columns_fail(self):
        rule = _make_rule(check="required_columns", params={"columns": ["id", "missing_col"]})
        result = self.validator.validate_required_columns(self.df, rule)
        self.assertEqual(result.status, CheckStatus.FAILED)
        self.assertEqual(len(result.findings), 1)

    def test_not_null_fail(self):
        rule = _make_rule(check="not_null", params={"columns": ["name"], "null_threshold_pct": 0})
        result = self.validator.validate_not_null(self.df, rule)
        self.assertEqual(result.status, CheckStatus.FAILED)

    def test_format_pattern_pass(self):
        rule = _make_rule(
            check="format_pattern",
            params={"column": "email", "pattern": r"^.+@.+\..+$"},
        )
        # 2 valid + 1 invalid
        result = self.validator.validate_format_pattern(self.df, rule)
        # "invalid" doesn't match, so FAILED
        self.assertEqual(result.status, CheckStatus.FAILED)


class TestIntegrityValidator(unittest.TestCase):

    def setUp(self):
        self.validator = IntegrityValidator()

    def test_referential_integrity_pass(self):
        source = pd.DataFrame({"emp_id": [1, 2, 3]})
        target = pd.DataFrame({"emp_id": [1, 2, 3, 4]})
        rule = _make_rule(
            validation_type=ValidationType.INTEGRITY,
            check="referential_integrity",
            params={"source_column": "emp_id", "target_column": "emp_id"},
        )
        result = self.validator.validate_referential_integrity(source, target, rule)
        self.assertEqual(result.status, CheckStatus.PASSED)

    def test_referential_integrity_orphans(self):
        source = pd.DataFrame({"emp_id": [1, 2, 99]})
        target = pd.DataFrame({"emp_id": [1, 2, 3]})
        rule = _make_rule(
            validation_type=ValidationType.INTEGRITY,
            check="referential_integrity",
            params={"source_column": "emp_id", "target_column": "emp_id"},
        )
        result = self.validator.validate_referential_integrity(source, target, rule)
        self.assertEqual(result.status, CheckStatus.FAILED)
        self.assertEqual(result.findings[0].affected_records, 1)

    def test_duplicates_detected(self):
        df = pd.DataFrame({"id": [1, 2, 2, 3], "name": ["A", "B", "B", "C"]})
        rule = _make_rule(
            validation_type=ValidationType.INTEGRITY,
            check="duplicates",
            params={"key_columns": ["id"]},
        )
        result = self.validator.validate_duplicates(df, rule)
        self.assertEqual(result.status, CheckStatus.FAILED)

    def test_value_range(self):
        df = pd.DataFrame({"salary": [5000, 6000, 99999, 2000]})
        rule = _make_rule(
            validation_type=ValidationType.INTEGRITY,
            check="value_range",
            params={"column": "salary", "min_value": 3000, "max_value": 50000},
        )
        result = self.validator.validate_value_range(df, rule)
        self.assertEqual(result.status, CheckStatus.FAILED)
        self.assertEqual(result.findings[0].affected_records, 2)

    def test_unique_pass(self):
        df = pd.DataFrame({"emp_id": ["E1", "E2", "E3"]})
        rule = _make_rule(
            validation_type=ValidationType.INTEGRITY,
            check="unique",
            params={"column": "emp_id"},
        )
        result = self.validator.validate_unique(df, rule)
        self.assertEqual(result.status, CheckStatus.PASSED)


class TestFreshnessValidator(unittest.TestCase):

    def setUp(self):
        self.validator = FreshnessValidator()

    def test_file_freshness_pass(self):
        # Use a file just created — should be fresh
        with tempfile.NamedTemporaryFile(suffix=".csv", delete=False) as f:
            f.write(b"id,name\n1,test\n")
            tmp_path = f.name
        try:
            rule = _make_rule(
                validation_type=ValidationType.FRESHNESS,
                check="file_freshness",
                params={"max_age_hours": 24},
            )
            result = self.validator.validate_file_freshness(tmp_path, rule)
            self.assertEqual(result.status, CheckStatus.PASSED)
        finally:
            os.unlink(tmp_path)

    def test_file_freshness_missing(self):
        rule = _make_rule(
            validation_type=ValidationType.FRESHNESS,
            check="file_freshness",
            params={"max_age_hours": 24},
        )
        result = self.validator.validate_file_freshness("/nonexistent/file.csv", rule)
        self.assertEqual(result.status, CheckStatus.SKIPPED)


class TestReconciliationValidator(unittest.TestCase):

    def setUp(self):
        self.validator = ReconciliationValidator()

    def test_row_count_match(self):
        src = pd.DataFrame({"id": range(100)})
        tgt = pd.DataFrame({"id": range(100)})
        rule = _make_rule(
            validation_type=ValidationType.RECONCILIATION,
            check="row_count",
            params={"variance_threshold_pct": 1},
        )
        result = self.validator.validate_row_count(src, tgt, rule)
        self.assertEqual(result.status, CheckStatus.PASSED)

    def test_row_count_variance(self):
        src = pd.DataFrame({"id": range(100)})
        tgt = pd.DataFrame({"id": range(90)})
        rule = _make_rule(
            validation_type=ValidationType.RECONCILIATION,
            check="row_count",
            params={"variance_threshold_pct": 5},
        )
        result = self.validator.validate_row_count(src, tgt, rule)
        self.assertEqual(result.status, CheckStatus.WARNING)

    def test_value_match(self):
        src = pd.DataFrame({"amount": [100, 200, 300]})
        tgt = pd.DataFrame({"amount": [100, 200, 300]})
        rule = _make_rule(
            validation_type=ValidationType.RECONCILIATION,
            check="value_match",
            params={"source_column": "amount", "aggregation": "sum", "variance_threshold_pct": 0},
        )
        result = self.validator.validate_value_match(src, tgt, rule)
        self.assertEqual(result.status, CheckStatus.PASSED)


class TestRulesEngine(unittest.TestCase):

    def test_load_rules(self):
        config_path = os.path.join(os.path.dirname(__file__), "..", "config", "validation_rules.json")
        if not os.path.exists(config_path):
            self.skipTest("Config not found")
        engine = RulesEngine(config_path=config_path)
        rules = engine.load_rules()
        self.assertGreater(len(rules), 0)

    def test_full_run(self):
        config_path = os.path.join(os.path.dirname(__file__), "..", "config", "validation_rules.json")
        data_dir = os.path.join(os.path.dirname(__file__), "..", "data")
        if not os.path.exists(config_path) or not os.path.exists(data_dir):
            self.skipTest("Config or data not found")
        engine = RulesEngine(config_path=config_path, data_dir=data_dir)
        report = engine.run_all()
        self.assertGreater(report.total_checks, 0)
        self.assertIsInstance(report.pass_rate, float)


class TestReportGenerator(unittest.TestCase):

    def test_generate_markdown(self):
        report = ValidationReport()
        report.results = [
            CheckResult(rule_id="R1", rule_name="Test", validation_type=ValidationType.SCHEMA,
                        source="a.csv", status=CheckStatus.PASSED, message="OK"),
        ]
        gen = IntegrityReportGenerator(output_dir=tempfile.mkdtemp())
        md = gen.generate_markdown(report)
        self.assertIn("Data Integrity Validation Report", md)
        self.assertIn("PASSED", md.upper() if "passed" in md.lower() else md)

    def test_generate_html(self):
        report = ValidationReport()
        report.results = [
            CheckResult(rule_id="R1", rule_name="Test", validation_type=ValidationType.SCHEMA,
                        source="a.csv", status=CheckStatus.FAILED, message="Bad",
                        findings=[ValidationFinding(
                            rule_id="R1", source="a.csv", check="test",
                            severity=Severity.CRITICAL, message="Error",
                        )]),
        ]
        gen = IntegrityReportGenerator(output_dir=tempfile.mkdtemp())
        html = gen.generate_html(report)
        self.assertIn("<!DOCTYPE html>", html)
        self.assertIn("Findings Detail", html)


if __name__ == "__main__":
    unittest.main()
