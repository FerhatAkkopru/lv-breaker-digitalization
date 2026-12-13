"""The customer's report of an order, in the file format a person asks for.

Reading only: the report is made from the order as it is now, every time it is asked for, and is not kept.
A finished order gives the final list; an unfinished one gives a draft that says so (see domain/report.py).
"""

from collections.abc import Iterable
from dataclasses import dataclass

from app.core.domain.errors import UnknownReportFormat
from app.core.domain.history import Action, HistoryEntry
from app.core.domain.report import build_report
from app.core.ports.order_repository import OrderRepository
from app.core.ports.report_writer import ReportWriter
from app.core.use_cases.common import get_order


@dataclass(frozen=True)
class ReportFile:
    content: bytes
    file_name: str  # e.g. 1234567890_PL.pdf, or 1234567890_PL_DRAFT.pdf
    media_type: str
    draft: bool


class MakeReport:
    def __init__(self, orders: OrderRepository, writers: Iterable[ReportWriter]):
        self._orders = orders
        self._writers = {writer.extension: writer for writer in writers}

    @property
    def formats(self) -> list[str]:
        return sorted(self._writers)

    def execute(self, order_no: str, file_format: str, *, user: str) -> ReportFile:
        writer = self._writers.get(file_format)
        if writer is None:
            raise UnknownReportFormat(file_format, self.formats)
        report = build_report(get_order(self._orders, order_no))  # OrderNotFound for an unknown order
        content = writer.write(report)
        detail = writer.extension + (", draft" if report.draft else "")
        self._orders.add_history(order_no, [HistoryEntry(user, Action.REPORT_DOWNLOADED, detail=detail)])
        return ReportFile(content, f"{report.file_name}.{writer.extension}", writer.media_type, report.draft)
