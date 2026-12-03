import logging

import pytest

from case_chronology.infra.logging_setup import configure_logging


def test_logs_go_to_stderr_not_stdout(capsys: pytest.CaptureFixture[str]) -> None:
    configure_logging("INFO")
    configure_logging("INFO")  # idempotent: no duplicate handlers
    logging.getLogger("case_chronology.x").info("hello")
    captured = capsys.readouterr()
    assert captured.out == ""
    assert captured.err.count("hello") == 1
