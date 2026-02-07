# Enterprise Data Integrity Monitoring Scripts

Automated data validation and integrity monitoring framework for enterprise systems. Validates data consistency across operational sources, detects anomalies, and generates compliance-ready audit reports.

## Features

| Capability | Description |
|---|---|
| **Schema Validation** | Validates column names, data types, required fields, and format constraints |
| **Row Count Monitoring** | Compares record counts across source/target systems with configurable thresholds |
| **Data Freshness Checks** | Alerts when data sources haven't been updated within expected windows |
| **Referential Integrity** | Verifies foreign key relationships and cross-system ID consistency |
| **Duplicate Detection** | Identifies duplicate records using configurable key columns |
| **Null Analysis** | Monitors null/missing value percentages against acceptable thresholds |
| **Value Range Validation** | Ensures numeric and date values fall within expected ranges |
| **Cross-System Reconciliation** | Compares aggregated values between systems (e.g., totals match) |
| **Rules Engine** | JSON-configurable validation rules — no code changes needed to add checks |
| **Audit Reporting** | Pass/fail reports with detailed findings for compliance and operations |

## Architecture

```
enterprise-data-integrity-monitoring/
├── README.md
├── main.py                          # CLI entry point
├── requirements.txt
├── .gitignore
├── config/
│   └── validation_rules.json        # Configurable validation rules
├── data/
│   ├── source_employees.csv         # Sample HR system export
│   ├── source_payroll.csv           # Sample payroll system export
│   ├── source_access_log.csv        # Sample identity/access log
│   ├── target_directory.csv         # Sample AD/directory export
│   └── data_catalog.json            # Schema definitions per source
├── src/
│   ├── __init__.py
│   ├── models/
│   │   ├── __init__.py
│   │   └── validation_models.py     # Result, Rule, Finding dataclasses
│   ├── validators/
│   │   ├── __init__.py
│   │   ├── schema_validator.py      # Column, type, format checks
│   │   ├── integrity_validator.py   # FK, duplicates, nulls, ranges
│   │   ├── freshness_validator.py   # Staleness and update-window checks
│   │   └── reconciliation.py        # Cross-system count & value matching
│   ├── engine/
│   │   ├── __init__.py
│   │   └── rules_engine.py          # JSON rule loader and executor
│   └── reports/
│       ├── __init__.py
│       └── integrity_report.py      # Markdown + HTML audit reports
└── tests/
    └── test_integrity.py
```

## Quick Start

```bash
# Install dependencies
pip install -r requirements.txt

# Run all validation checks
python main.py

# Run specific validator
python main.py --check schema
python main.py --check integrity
python main.py --check freshness
python main.py --check reconciliation
```

## Sample Output

```
============================================================
  Enterprise Data Integrity Monitor
  Run: 2026-01-15 08:00:00
============================================================

[Schema Validation]
  ✅ source_employees.csv — 15/15 columns valid
  ⚠️  source_payroll.csv  — 1 type mismatch (salary: expected float, got str)
  ✅ source_access_log.csv — 8/8 columns valid

[Referential Integrity]
  ✅ Employee IDs: 100% match (employees → payroll)
  ⚠️  3 orphan records in access_log (employee_id not in directory)
  ✅ Department codes: 100% valid

[Data Freshness]
  ✅ source_employees.csv — Updated 2h ago (threshold: 24h)
  🔴 source_payroll.csv   — Updated 72h ago (threshold: 24h) — STALE

[Reconciliation]
  ✅ Employee count: Source=247, Target=247 (0.0% variance)
  ⚠️  Active users: Source=235, Target=231 (1.7% variance, threshold: 1%)

Overall: 8/10 checks passed | 2 warnings | 1 critical
```

## Validation Rules Configuration

Rules are defined in `config/validation_rules.json`:

```json
{
  "rules": [
    {
      "rule_id": "SCH-001",
      "type": "schema",
      "source": "source_employees.csv",
      "check": "required_columns",
      "params": {"columns": ["employee_id", "first_name", "last_name", "email", "department"]}
    }
  ]
}
```

## Technology Stack

- **Python 3.10+** — Core validation logic
- **pandas** — Data loading and analysis
- **JSON rules engine** — No-code rule configuration
- **CSV/JSON** — Multi-format data source support

## Use Cases

- **SOX Compliance** — Automated data accuracy verification for financial reporting
- **Identity & Access** — Validate user provisioning consistency across HR → AD → IAM
- **Operational Reporting** — Ensure dashboard data matches source systems
- **Data Migration** — Pre/post migration validation checks
