"""PV-1 tests — one per acceptance criterion (test-first)."""
from datetime import date
from decimal import Decimal

from payroll_validation.ingest import ingest_csv

HEADER = "employee_id,full_name,pay_period,gross_pay,total_deductions,net_pay,currency"


def _csv(*rows):
    return "\n".join([HEADER, *rows]) + "\n"


def test_ac01_valid_file_parses():
    # AC: KAN-?.AC-01 — valid file -> N typed records
    text = _csv(
        "E001,Alex Doe,2026-01-31,5000.00,1500.00,3500.00,USD",
        "E002,Sam Roe,2026-01-31,6000.00,1800.00,4200.00,usd",
    )
    result = ingest_csv(text)
    assert result.status == "ok"
    assert len(result.records) == 2
    assert result.records[0].gross_pay == Decimal("5000.00")
    assert result.records[0].pay_period == date(2026, 1, 31)
    assert result.records[1].currency == "USD"            # normalized upper-case


def test_ac02_malformed_row_rejected_with_reason():
    # AC: KAN-?.AC-02 — malformed row rejected with row number + reason; valid unaffected
    text = _csv(
        "E001,Alex Doe,2026-01-31,5000.00,1500.00,3500.00,USD",
        "E002,Sam Roe,2026-01-31,NaNmoney,1800.00,4200.00,USD",
    )
    result = ingest_csv(text)
    assert result.status == "ok"
    assert len(result.records) == 1
    assert len(result.rejected) == 1
    assert result.rejected[0].row_number == 3
    assert "non-numeric" in result.rejected[0].reason


def test_ac03_header_only_is_no_records():
    # AC: KAN-?.AC-03 — header-only -> empty batch, clear status, no error
    result = ingest_csv(HEADER + "\n")
    assert result.status == "no_records"
    assert result.records == []


def test_ac04_garbage_file_rejected():
    # AC: KAN-?.AC-04 — non-payroll/garbage -> whole-file rejection, no partial state
    result = ingest_csv("this is not,a payroll,file\nblah,blah,blah")
    assert result.status == "file_rejected"
    assert result.records == []
    assert result.error


def test_ac04_oversized_file_rejected():
    # AC: KAN-?.AC-04 — over the row cap -> whole-file rejection
    rows = ["E{0:03d},N{0},2026-01-31,1000.00,0.00,1000.00,USD".format(i) for i in range(5)]
    result = ingest_csv(_csv(*rows), max_rows=3)
    assert result.status == "file_rejected"
    assert "too many rows" in result.error
