"""The PDF report: one A4 page per report page, the same text as the Excel workbook. Values are made up."""

from io import BytesIO

from pypdf import PdfReader

from app.adapters.outbound.report.pdf_report_writer import PdfReportWriter
from app.core.domain.report import (
    DRAFT_MARK,
    NO_DEVICES_NOTE,
    WAITING_NOTE,
    DeviceBlock,
    PanelBlock,
    Report,
    ReportPage,
)

DEVICE = DeviceBlock(
    rating_lines=("QA1", "ABC01", "1000A", ""),
    mlfb_lines=("OE/123456789012", "3WA1234-5AB67-8CD9", "Z A12 B34", ""),
    id_confirmed=True,
)


def report(*pages: tuple[PanelBlock, ...], draft=False) -> Report:
    return Report(
        order_no="1234567890",
        customer="Demo Customer",
        cubicle_type="S8 SIVACON",
        controlled_by="ali, ayse",
        draft=draft,
        pages=tuple(ReportPage(n + 1, blocks) for n, blocks in enumerate(pages)),
    )


def read(data: bytes) -> PdfReader:
    return PdfReader(BytesIO(data))


def text_of(pdf: PdfReader, page: int = 0) -> str:
    return pdf.pages[page].extract_text()


def test_every_report_page_is_one_a4_page():
    pdf = read(PdfReportWriter().write(report((), (), ())))

    assert len(pdf.pages) == 3
    assert [round(float(v)) for v in pdf.pages[0].mediabox[2:]] == [595, 842]
    assert "Page: 3 /3" in text_of(pdf, 2)
    assert pdf.metadata.title == "1234567890_PL"


def test_the_header_and_a_breaker_are_printed():
    text = text_of(read(PdfReportWriter().write(report((PanelBlock("PANEL NO:4", device=DEVICE),)))))

    for value in ("1234567890", "Demo Customer", "S8 SIVACON", "ali, ayse", "PANEL", "NO:4",
                  "QA1", "ABC01", "1000A", "OE/123456789012", "3WA1234-5AB67-8CD9", "Z A12 B34"):
        assert value in text


def test_notes_keep_their_turkish_letters_and_a_draft_says_so():
    blocks = (PanelBlock("PANEL NO:1", note=NO_DEVICES_NOTE), PanelBlock("PANEL NO:2", note=WAITING_NOTE))
    text = text_of(read(PdfReportWriter().write(report(blocks, draft=True))))

    assert NO_DEVICES_NOTE in text  # İ survives: the embedded font has it
    assert WAITING_NOTE in text
    assert DRAFT_MARK in text


def test_a_final_report_has_no_draft_mark():
    assert DRAFT_MARK not in text_of(read(PdfReportWriter().write(report(()))))
