"""Port: draws the customer's report in one file format (Excel, PDF, ...)."""

from typing import Protocol

from app.core.domain.report import Report


class ReportWriter(Protocol):
    media_type: str  # e.g. application/pdf
    extension: str  # e.g. pdf, without the dot

    def write(self, report: Report) -> bytes:
        """Draw the report as laid out by build_report(); decide nothing about what goes where."""
        ...
