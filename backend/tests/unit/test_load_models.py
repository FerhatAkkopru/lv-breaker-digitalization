"""Loading the panel label OCR models when the API starts, in the background."""

import logging

from app.main import _load_models


class Reader:
    def __init__(self, fails: bool = False):
        self.fails = fails
        self.warmed = False

    def warm_up(self, single_lines: bool = False) -> None:
        if self.fails:
            raise RuntimeError("no models")
        self.warmed = single_lines  # panel labels also need a line read alone


def test_the_models_are_loaded(caplog):
    reader = Reader()

    with caplog.at_level(logging.INFO, logger="app.main"):
        _load_models(reader)

    assert reader.warmed
    assert "OCR models for panel labels ready" in caplog.text


def test_models_that_cannot_load_are_logged_and_the_api_keeps_running(caplog):
    _load_models(Reader(fails=True))  # does not raise: the thread would die silently otherwise

    assert "could not be loaded" in caplog.text
