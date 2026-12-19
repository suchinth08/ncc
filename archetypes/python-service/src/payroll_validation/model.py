"""Typed value objects for payroll ingestion."""
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from typing import List, Optional


@dataclass
class PayRecord:
    employee_id: str
    full_name: str
    pay_period: date
    gross_pay: Decimal
    total_deductions: Decimal
    net_pay: Decimal
    currency: str


@dataclass
class RejectedRow:
    row_number: int
    reason: str


@dataclass
class IngestResult:
    status: str                       # "ok" | "no_records" | "file_rejected"
    records: List[PayRecord] = field(default_factory=list)
    rejected: List[RejectedRow] = field(default_factory=list)
    error: Optional[str] = None
