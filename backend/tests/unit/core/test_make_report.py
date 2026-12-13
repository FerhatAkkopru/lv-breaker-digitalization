"""Making the report file of an order with whichever writer is asked for. Values are made up."""

import pytest

from app.core.domain.errors import OrderNotFound, UnknownReportFormat
from app.core.domain.report import Report
from app.core.use_cases.make_report import MakeReport
from app.core.use_cases.manage_orders import AddPanel, CreateOrder, MarkPanelEmpty
from tests.unit.core.fakes import InMemoryOrderRepository

ORDER_NO = "1234567890"


class TextWriter:
    """Writes just enough of the report to see that it got the right one."""

    media_type = "text/plain"
    extension = "txt"

    def __init__(self):
        self.reports: list[Report] = []

    def write(self, report: Report) -> bytes:
        self.reports.append(report)
        return f"{report.order_no} draft={report.draft} pages={report.page_count}".encode()


@pytest.fixture
def orders():
    repo = InMemoryOrderRepository()
    CreateOrder(repo).execute(ORDER_NO, user="ali")
    AddPanel(repo).execute(ORDER_NO, 1, user="ali")
    return repo


def test_a_finished_order_gives_the_final_file(orders):
    MarkPanelEmpty(orders).execute(ORDER_NO, 1, user="ali")

    report = MakeReport(orders, [TextWriter()]).execute(ORDER_NO, "txt", user="ali")

    assert (report.content, report.file_name, report.media_type, report.draft) == (
        b"1234567890 draft=False pages=1", "1234567890_PL.txt", "text/plain", False
    )


def test_an_unfinished_order_gives_a_draft(orders):
    report = MakeReport(orders, [TextWriter()]).execute(ORDER_NO, "txt", user="ali")

    assert report.draft
    assert report.file_name == "1234567890_PL_DRAFT.txt"


def test_an_unknown_format_or_order_is_refused(orders):
    make = MakeReport(orders, [TextWriter()])
    with pytest.raises(UnknownReportFormat) as refused:
        make.execute(ORDER_NO, "docx", user="ali")
    assert refused.value.available == ["txt"]
    with pytest.raises(OrderNotFound):
        make.execute("1234567899", "txt", user="ali")



def test_a_download_is_noted_in_the_history(orders):
    MakeReport(orders, [TextWriter()]).execute(ORDER_NO, "txt", user="ayse")

    (latest, *_) = orders.history(ORDER_NO, None, 10)
    assert (latest.user, latest.action.value, latest.detail) == ("ayse", "report_downloaded", "txt, draft")
