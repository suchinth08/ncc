"""PV-1 — ingest and schema-validate a payroll batch (CSV).

Scope: structural/schema validation only. Business rules (net = gross - deductions,
tax bands, variance) belong to PV-2+. Stdlib only; synthetic data only.
"""
import csv
import io
from datetime import datetime
from decimal import Decimal, InvalidOperation

from .model import IngestResult, PayRecord, RejectedRow

REQUIRED = [
    "employee_id", "full_name", "pay_period",
    "gross_pay", "total_deductions", "net_pay", "currency",
]


def ingest_csv(text, max_rows=10000):
    """Parse CSV text into an IngestResult. Never raises on bad input."""
    try:
        reader = csv.DictReader(io.StringIO(text))
        header = reader.fieldnames
    except Exception as exc:                                   # AC-04
        return IngestResult(status="file_rejected", error=f"unreadable file: {exc}")

    missing = [c for c in REQUIRED if not header or c not in header]
    if missing:                                                # AC-04
        return IngestResult(status="file_rejected",
                            error=f"missing required columns: {missing}")

    rows = list(reader)
    if len(rows) > max_rows:                                   # AC-04
        return IngestResult(status="file_rejected",
                            error=f"too many rows: {len(rows)} > {max_rows}")
    if not rows:                                               # AC-03
        return IngestResult(status="no_records")

    records, rejected = [], []
    for offset, row in enumerate(rows, start=2):               # row 1 is the header
        record, reason = _parse_row(row)
        if record is not None:                                 # AC-01
            records.append(record)
        else:                                                  # AC-02
            rejected.append(RejectedRow(row_number=offset, reason=reason))
    return IngestResult(status="ok", records=records, rejected=rejected)


def _parse_row(row):
    for col in REQUIRED:
        if not (row.get(col) or "").strip():
            return None, f"missing required field: {col}"
    try:
        pay_period = datetime.strptime(row["pay_period"].strip(), "%Y-%m-%d").date()
    except ValueError:
        return None, f"invalid pay_period (want YYYY-MM-DD): {row['pay_period']!r}"
    try:
        gross = Decimal(row["gross_pay"].strip())
        deductions = Decimal(row["total_deductions"].strip())
        net = Decimal(row["net_pay"].strip())
    except (InvalidOperation, ValueError):
        return None, "non-numeric pay value"
    currency = row["currency"].strip().upper()
    if len(currency) != 3 or not currency.isalpha():
        return None, f"invalid currency code: {currency!r}"
    return PayRecord(
        employee_id=row["employee_id"].strip(),
        full_name=row["full_name"].strip(),
        pay_period=pay_period,
        gross_pay=gross,
        total_deductions=deductions,
        net_pay=net,
        currency=currency,
    ), None
