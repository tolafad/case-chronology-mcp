"""The port works: the same server tools, pointed at a mocked Microsoft Graph holding the sample
case, give the same chronology as the local folder does."""

import dataclasses
from pathlib import Path

import pytest
import respx
from pydantic import SecretStr

from case_chronology import server
from case_chronology.config import Settings
from case_chronology.infra.graph_source import GRAPH_BASE, GraphDocumentSource, MsalTokenProvider
from test_server import call  # reuse the in-memory MCP client helper

CASE = Path(__file__).resolve().parent.parent / "sample_case"
DRIVE, FOLDER = "b!drive", "01FOLDER"
ITEMS = f"{GRAPH_BASE}/drives/{DRIVE}/items"


pytestmark = pytest.mark.usefixtures("no_real_network")


def graph_settings(tmp_path: Path) -> Settings:
    return Settings(  # type: ignore[call-arg]
        root=CASE, audit_log=tmp_path / "audit.jsonl", source="graph",
        graph_tenant_id="t", graph_client_id="c", graph_client_secret=SecretStr("s"),
        graph_drive_id=DRIVE, graph_folder_item_id=FOLDER,
    )  # fmt: skip


def mock_sample_case(mock: respx.MockRouter) -> None:
    files = sorted(p for p in CASE.iterdir() if p.suffix in {".txt", ".md", ".pdf"})
    entries = []
    for n, path in enumerate(files):
        item = {"id": f"item{n}", "name": path.name, "size": path.stat().st_size,
                "eTag": f"e{n}", "file": {}, "parentReference": {"id": FOLDER}}  # fmt: skip
        entries.append(item)
        mock.get(url__regex=rf"{ITEMS}/item{n}\?.*").respond(json=item)
        mock.get(f"{ITEMS}/item{n}/content").respond(200, content=path.read_bytes())
    mock.get(url__regex=rf"{ITEMS}/{FOLDER}/children.*").respond(json={"value": entries})


def test_graph_source_gives_the_same_chronology_as_the_local_folder(
    tmp_path: Path, respx_mock: respx.MockRouter, monkeypatch: pytest.MonkeyPatch
) -> None:
    for key in [k for k in __import__("os").environ if k.startswith("CASE_")]:
        monkeypatch.delenv(key)
    local = server.configure(Settings(root=CASE, audit_log=tmp_path / "local.jsonl"))  # type: ignore[call-arg]
    _, expected = call("build_chronology", format="both")
    _, expected_docs = call("list_documents")

    mock_sample_case(respx_mock)
    cfg = graph_settings(tmp_path)
    source = GraphDocumentSource(cfg, lambda: "token", sleep=lambda _s: None)
    server._context = dataclasses.replace(local, source=source, settings=cfg)
    _, actual = call("build_chronology", format="both")
    _, actual_docs = call("list_documents")

    assert actual == expected
    assert actual_docs == expected_docs
    assert actual["stats"]["conflicts"] == 2  # the sample case's two traps survive the new source


def test_configure_picks_the_graph_adapter_from_the_setting(
    tmp_path: Path, respx_mock: respx.MockRouter, monkeypatch: pytest.MonkeyPatch
) -> None:
    mock_sample_case(respx_mock)

    class StubProvider(MsalTokenProvider):
        def __init__(self, settings: Settings) -> None:
            pass

        def __call__(self) -> str:
            return "token"

    monkeypatch.setattr(server, "MsalTokenProvider", StubProvider)
    ctx = server.configure(graph_settings(tmp_path))
    assert isinstance(ctx.source, GraphDocumentSource)
    assert len(ctx.source.list_ids()) == 14
