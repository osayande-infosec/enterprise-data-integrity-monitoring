"""
Validation Data Models
=======================
Defines the structures for validation rules, findings, and results
used throughout the integrity monitoring framework.
"""

from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Any, Dict, List, Optional


class Severity(str, Enum):
    """Finding severity levels."""
    CRITICAL = "critical"
    WARNING = "warning"
    INFO = "info"


class CheckStatus(str, Enum):
    """Outcome of a single validation check."""
    PASSED = "passed"
    FAILED = "failed"
    WARNING = "warning"
    SKIPPED = "skipped"


class ValidationType(str, Enum):
    """Categories of validation checks."""
    SCHEMA = "schema"
    INTEGRITY = "integrity"
    FRESHNESS = "freshness"
    RECONCILIATION = "reconciliation"


# ─── Validation Rule ─────────────────────────────────────────────────────

@dataclass
class ValidationRule:
    """A configurable validation rule loaded from JSON."""
    rule_id: str
    name: str
    validation_type: ValidationType
    source: str
    check: str
    params: Dict[str, Any] = field(default_factory=dict)
    severity: Severity = Severity.WARNING
    enabled: bool = True
    description: str = ""

    @classmethod
    def from_dict(cls, data: Dict) -> "ValidationRule":
        return cls(
            rule_id=data["rule_id"],
            name=data.get("name", data["rule_id"]),
            validation_type=ValidationType(data["type"]),
            source=data["source"],
            check=data["check"],
            params=data.get("params", {}),
            severity=Severity(data.get("severity", "warning")),
            enabled=data.get("enabled", True),
            description=data.get("description", ""),
        )


# ─── Validation Finding ──────────────────────────────────────────────────

@dataclass
class ValidationFinding:
    """A single issue discovered during validation."""
    rule_id: str
    source: str
    check: str
    severity: Severity
    message: str
    details: Dict[str, Any] = field(default_factory=dict)
    affected_records: int = 0
    sample_values: List[Any] = field(default_factory=list)


# ─── Check Result ────────────────────────────────────────────────────────

@dataclass
class CheckResult:
    """Outcome of running a single validation rule."""
    rule_id: str
    rule_name: str
    validation_type: ValidationType
    source: str
    status: CheckStatus
    message: str
    findings: List[ValidationFinding] = field(default_factory=list)
    execution_time_ms: float = 0.0
    checked_at: str = ""

    def __post_init__(self):
        if not self.checked_at:
            self.checked_at = datetime.utcnow().isoformat()

    def to_dict(self) -> Dict:
        return {
            "rule_id": self.rule_id,
            "rule_name": self.rule_name,
            "type": self.validation_type.value,
            "source": self.source,
            "status": self.status.value,
            "message": self.message,
            "findings_count": len(self.findings),
            "execution_time_ms": self.execution_time_ms,
            "checked_at": self.checked_at,
        }


# ─── Validation Report ───────────────────────────────────────────────────

@dataclass
class ValidationReport:
    """Aggregated results from all validation checks."""
    report_id: str = ""
    generated_at: str = ""
    results: List[CheckResult] = field(default_factory=list)

    def __post_init__(self):
        if not self.generated_at:
            self.generated_at = datetime.utcnow().isoformat()
        if not self.report_id:
            self.report_id = f"VR-{datetime.utcnow().strftime('%Y%m%d-%H%M%S')}"

    @property
    def total_checks(self) -> int:
        return len(self.results)

    @property
    def passed(self) -> int:
        return sum(1 for r in self.results if r.status == CheckStatus.PASSED)

    @property
    def failed(self) -> int:
        return sum(1 for r in self.results if r.status == CheckStatus.FAILED)

    @property
    def warnings(self) -> int:
        return sum(1 for r in self.results if r.status == CheckStatus.WARNING)

    @property
    def skipped(self) -> int:
        return sum(1 for r in self.results if r.status == CheckStatus.SKIPPED)

    @property
    def pass_rate(self) -> float:
        evaluated = self.total_checks - self.skipped
        if evaluated == 0:
            return 100.0
        return round((self.passed / evaluated) * 100, 1)

    @property
    def all_findings(self) -> List[ValidationFinding]:
        findings = []
        for r in self.results:
            findings.extend(r.findings)
        return findings

    @property
    def critical_findings(self) -> List[ValidationFinding]:
        return [f for f in self.all_findings if f.severity == Severity.CRITICAL]

    def summary(self) -> Dict:
        return {
            "report_id": self.report_id,
            "generated_at": self.generated_at,
            "total_checks": self.total_checks,
            "passed": self.passed,
            "failed": self.failed,
            "warnings": self.warnings,
            "skipped": self.skipped,
            "pass_rate": self.pass_rate,
            "total_findings": len(self.all_findings),
            "critical_findings": len(self.critical_findings),
        }

    def get_by_type(self, vtype: ValidationType) -> List[CheckResult]:
        return [r for r in self.results if r.validation_type == vtype]
