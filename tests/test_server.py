import importlib
import sys

import pytest
from mcp.server.fastmcp import FastMCP


def test_import_writes_nothing_to_stdout(capsys: pytest.CaptureFixture[str]) -> None:
    sys.modules.pop("case_chronology.server", None)
    module = importlib.import_module("case_chronology.server")
    captured = capsys.readouterr()
    assert captured.out == ""
    assert isinstance(module.mcp, FastMCP)
    assert module.mcp.name == "case-chronology"
