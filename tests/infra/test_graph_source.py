"""GraphDocumentSource against a mocked Graph (respx patches httpx; no network at all)."""

import logging
from pathlib import Path
from typing import Any

import httpx
import pytest
import respx
from pydantic import SecretStr, ValidationError

from case_chronology.config import Settings
from case_chronology.domain.errors import CaseError
from case_chronology.infra.graph_source import (
    GRAPH_BASE,
    GraphDocumentSource,
    MsalTokenProvider,
)

CASE = Path(__file__).resolve().parents[2] / "sample_case"
DRIVE, FOLDER = "b!drive-1", "01FOLDER"
TOKEN = "tok-SECRET-abc123"  # a test value  # noqa: S105
SECRET = "client-SECRET-xyz789"  # a test value  # noqa: S105
ITEMS = f"{GRAPH_BASE}/drives/{DRIVE}/items"
DOWNLOAD_HOST = "https://contoso.download.example"


pytestmark = pytest.mark.usefixtures("no_real_network")


def settings(**over: Any) -> Settings:
    base: dict[str, Any] = {
        "root": CASE, "source": "graph", "graph_tenant_id": "contoso.onmicrosoft.com",
        "graph_client_id": "client-1", "graph_client_secret": SecretStr(SECRET),
        "graph_drive_id": DRIVE, "graph_folder_item_id": FOLDER,
    }  # fmt: skip
    return Settings(**{**base, **over})


def entry(item_id: str, name: str, *, size: int = 10, parent: str = FOLDER, **extra: Any) -> Any:
    return {"id": item_id, "name": name, "size": size, "eTag": f"etag-{item_id}-1",
            "file": {}, "parentReference": {"id": parent}, **extra}  # fmt: skip


def listing(mock: respx.MockRouter, *entries: Any, next_link: str | None = None) -> None:
    body: dict[str, Any] = {"value": list(entries)}
    if next_link:
        body["@odata.nextLink"] = next_link
    mock.get(url__regex=rf"{ITEMS}/{FOLDER}/children.*").respond(json=body)


def build(sleeps: list[float] | None = None) -> GraphDocumentSource:
    return GraphDocumentSource(
        settings(), lambda: TOKEN, sleep=(sleeps.append if sleeps is not None else lambda _s: None)
    )


# ------------------------------------------------------------------ listing


def test_listing_keeps_only_supported_files_with_valid_ids(respx_mock: respx.MockRouter) -> None:
    listing(
        respx_mock,
        entry("i1", "D01.txt"), entry("i2", "D02.PDF"), entry("i3", "notes.md"),
        entry("i4", "photo.png"), entry("i5", ".hidden.txt"), entry("i6", "bad name.txt"),
        {"id": "i7", "name": "subfolder", "folder": {}, "parentReference": {"id": FOLDER}},
        entry("i8", "gone.txt", deleted={}),
    )  # fmt: skip
    assert build().list_ids() == ["D01", "D02", "notes"]


def test_listing_follows_next_links_and_sends_the_token(respx_mock: respx.MockRouter) -> None:
    page2 = f"{ITEMS}/{FOLDER}/children?$skiptoken=abc"
    respx_mock.get(f"{ITEMS}/{FOLDER}/children?$skiptoken=abc").respond(
        json={"value": [entry("i2", "B.txt")]}
    )
    listing(respx_mock, entry("i1", "A.txt"), next_link=page2)
    assert build().list_ids() == ["A", "B"]
    assert all(c.request.headers["authorization"] == f"Bearer {TOKEN}" for c in respx_mock.calls)


def test_a_next_link_to_another_host_is_never_followed(respx_mock: respx.MockRouter) -> None:
    listing(respx_mock, entry("i1", "A.txt"), next_link="https://evil.example/steal")
    with pytest.raises(CaseError, match="document source unavailable"):
        build()
    assert not any("evil.example" in str(c.request.url) for c in respx_mock.calls)


def test_duplicate_stems_fail_at_startup(respx_mock: respx.MockRouter) -> None:
    listing(respx_mock, entry("i1", "D01.txt"), entry("i2", "D01.md"))
    with pytest.raises(CaseError, match="duplicate doc_id"):
        build()


def test_an_item_whose_parent_is_not_the_folder_is_not_indexed(
    respx_mock: respx.MockRouter,
) -> None:
    listing(respx_mock, entry("i1", "A.txt"), entry("i2", "B.txt", parent="OTHER"))
    assert build().list_ids() == ["A"]


# ------------------------------------------------------------------ reading


def serve(mock: respx.MockRouter, item_id: str, name: str, body: bytes, **meta: Any) -> None:
    mock.get(url__regex=rf"{ITEMS}/{item_id}\?.*").respond(json=entry(item_id, name, **meta))
    mock.get(f"{ITEMS}/{item_id}/content").respond(200, content=body)


def test_get_downloads_and_parses_like_the_local_store(respx_mock: respx.MockRouter) -> None:
    listing(respx_mock, entry("i1", "A.txt"))
    serve(respx_mock, "i1", "A.txt", b"Line one\r\nLine two", size=18)
    doc = build().get("A")
    assert (doc.doc_id, doc.file_type, doc.pages) == ("A", "txt", ["Line one\nLine two"])


def test_get_rejects_bad_ids_and_unknown_ids(respx_mock: respx.MockRouter) -> None:
    listing(respx_mock, entry("i1", "A.txt"))
    source = build()
    with pytest.raises(CaseError) as bad:
        source.get("../x")
    assert bad.value.code == "INVALID_INPUT"
    with pytest.raises(CaseError) as missing:
        source.get("nope")
    assert missing.value.code == "DOC_NOT_FOUND"


def test_an_item_moved_out_of_the_folder_is_refused_at_read_time(
    respx_mock: respx.MockRouter,
) -> None:
    listing(respx_mock, entry("i1", "A.txt"))
    source = build()
    serve(respx_mock, "i1", "A.txt", b"secret", parent="OTHER-FOLDER")
    with pytest.raises(CaseError) as err:
        source.get("A")
    assert err.value.code == "DOC_NOT_FOUND"
    assert not any(c.request.url.path.endswith("/content") for c in respx_mock.calls)


def test_a_renamed_item_is_refused(respx_mock: respx.MockRouter) -> None:
    listing(respx_mock, entry("i1", "A.txt"))
    source = build()
    serve(respx_mock, "i1", "Other.txt", b"x")
    with pytest.raises(CaseError) as err:
        source.get("A")
    assert err.value.code == "DOC_NOT_FOUND"


def test_oversize_is_refused_before_any_download(respx_mock: respx.MockRouter) -> None:
    listing(respx_mock, entry("i1", "A.txt"))
    source = build()
    serve(respx_mock, "i1", "A.txt", b"x", size=11 * 1024 * 1024)
    with pytest.raises(CaseError) as err:
        source.get("A")
    assert err.value.code == "FILE_TOO_LARGE"
    assert not any(c.request.url.path.endswith("/content") for c in respx_mock.calls)


def test_a_body_larger_than_the_metadata_claimed_is_refused(respx_mock: respx.MockRouter) -> None:
    listing(respx_mock, entry("i1", "A.txt"))
    source = build()
    serve(respx_mock, "i1", "A.txt", b"x" * (10 * 1024 * 1024 + 1), size=5)
    with pytest.raises(CaseError) as err:
        source.get("A")
    assert err.value.code == "FILE_TOO_LARGE"


def test_cache_is_keyed_by_etag(respx_mock: respx.MockRouter) -> None:
    listing(respx_mock, entry("i1", "A.txt"))
    source = build()
    serve(respx_mock, "i1", "A.txt", b"first")
    first = source.get("A")
    assert source.get("A") is first  # same eTag: no second download
    downloads = [c for c in respx_mock.calls if c.request.url.path.endswith("/content")]
    assert len(downloads) == 1
    respx_mock.get(url__regex=rf"{ITEMS}/i1\?.*").respond(
        json={**entry("i1", "A.txt"), "eTag": "etag-changed"}
    )
    respx_mock.get(f"{ITEMS}/i1/content").respond(200, content=b"second")
    assert source.get("A").pages == ["second"]  # the eTag changed: fetched again


def test_the_token_is_not_sent_to_the_download_host(respx_mock: respx.MockRouter) -> None:
    listing(respx_mock, entry("i1", "A.txt"))
    source = build()
    respx_mock.get(url__regex=rf"{ITEMS}/i1\?.*").respond(json=entry("i1", "A.txt"))
    respx_mock.get(f"{ITEMS}/i1/content").respond(302, headers={"location": f"{DOWNLOAD_HOST}/f"})
    respx_mock.get(f"{DOWNLOAD_HOST}/f").respond(200, content=b"hello")
    assert source.get("A").pages == ["hello"]
    last = respx_mock.calls.last.request
    assert last.url.host == "contoso.download.example"
    assert "authorization" not in last.headers


def test_a_non_https_redirect_is_refused(respx_mock: respx.MockRouter) -> None:
    listing(respx_mock, entry("i1", "A.txt"))
    source = build()
    respx_mock.get(url__regex=rf"{ITEMS}/i1\?.*").respond(json=entry("i1", "A.txt"))
    respx_mock.get(f"{ITEMS}/i1/content").respond(
        302, headers={"location": "http://plain.example/f"}
    )
    with pytest.raises(CaseError, match="document source unavailable"):
        source.get("A")


def test_a_corrupt_pdf_is_a_safe_internal_error(respx_mock: respx.MockRouter) -> None:
    listing(respx_mock, entry("i1", "A.pdf"))
    source = build()
    serve(respx_mock, "i1", "A.pdf", b"not a pdf")
    with pytest.raises(CaseError) as err:
        source.get("A")
    assert (err.value.code, err.value.message) == ("INTERNAL", "could not read document")


# ------------------------------------------------------------------ retries and failures


def test_429_then_success_honours_retry_after(respx_mock: respx.MockRouter) -> None:
    sleeps: list[float] = []
    route = respx_mock.get(url__regex=rf"{ITEMS}/{FOLDER}/children.*")
    route.side_effect = [
        httpx.Response(429, headers={"retry-after": "7"}),
        httpx.Response(200, json={"value": [entry("i1", "A.txt")]}),
    ]
    assert build(sleeps).list_ids() == ["A"]
    assert sleeps == [7.0]


def test_persistent_503_is_internal_after_three_attempts(respx_mock: respx.MockRouter) -> None:
    sleeps: list[float] = []
    route = respx_mock.get(url__regex=rf"{ITEMS}/{FOLDER}/children.*").respond(503)
    with pytest.raises(CaseError) as err:
        build(sleeps)
    assert (err.value.code, err.value.message) == ("INTERNAL", "document source unavailable")
    assert route.call_count == 3 and len(sleeps) == 2


def test_a_huge_retry_after_is_capped(respx_mock: respx.MockRouter) -> None:
    sleeps: list[float] = []
    route = respx_mock.get(url__regex=rf"{ITEMS}/{FOLDER}/children.*")
    route.side_effect = [
        httpx.Response(429, headers={"retry-after": "99999"}),
        httpx.Response(200, json={"value": []}),
    ]
    build(sleeps)
    assert sleeps == [30.0]


@pytest.mark.parametrize("status", [401, 403, 500])
def test_other_errors_are_unavailable_without_detail(
    respx_mock: respx.MockRouter, status: int
) -> None:
    respx_mock.get(url__regex=rf"{ITEMS}/{FOLDER}/children.*").respond(
        status, json={"error": {"message": "tenant details here"}}
    )
    with pytest.raises(CaseError) as err:
        build()
    assert err.value.message == "document source unavailable"
    assert "tenant" not in err.value.message


def test_a_network_error_is_unavailable(respx_mock: respx.MockRouter) -> None:
    respx_mock.get(url__regex=rf"{ITEMS}/{FOLDER}/children.*").mock(
        side_effect=httpx.ConnectError("boom contoso.sharepoint.com")
    )
    with pytest.raises(CaseError, match="document source unavailable"):
        build()


def test_secrets_and_content_never_reach_the_logs(
    respx_mock: respx.MockRouter, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.DEBUG)
    listing(respx_mock, entry("i1", "A.txt"))
    source = build()
    serve(respx_mock, "i1", "A.txt", b"CONFIDENTIAL-BODY")
    source.get("A")
    respx_mock.get(url__regex=rf"{ITEMS}/i1\?.*").respond(500)
    with pytest.raises(CaseError):
        build().get("A")
    for forbidden in (TOKEN, SECRET, "CONFIDENTIAL-BODY"):
        assert forbidden not in caplog.text


# ------------------------------------------------------------------ token provider


class FakeMsal:
    def __init__(self, result: dict[str, Any]) -> None:
        self.result, self.scopes = result, None

    def acquire_token_for_client(self, scopes: list[str]) -> dict[str, Any]:
        self.scopes = scopes
        return self.result


def test_token_provider_returns_the_access_token() -> None:
    app = FakeMsal({"access_token": "abc", "expires_in": 3600})
    provider = MsalTokenProvider(settings(), app=app)
    assert provider() == "abc"
    assert app.scopes == ["https://graph.microsoft.com/.default"]


def test_token_failure_logs_the_code_only(caplog: pytest.LogCaptureFixture) -> None:
    app = FakeMsal({"error": "invalid_client", "error_description": f"bad secret {SECRET}"})
    with pytest.raises(CaseError, match="document source unavailable"):
        MsalTokenProvider(settings(), app=app)()
    assert "invalid_client" in caplog.text and SECRET not in caplog.text


def test_msal_app_is_built_with_the_tenant_authority_and_secret(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import msal

    seen: dict[str, Any] = {}

    class Recorder:
        def __init__(self, client_id: str, **kw: Any) -> None:
            seen.update(client_id=client_id, **kw)

    monkeypatch.setattr(msal, "ConfidentialClientApplication", Recorder)
    MsalTokenProvider(settings())
    assert seen["authority"] == "https://login.microsoftonline.com/contoso.onmicrosoft.com"
    assert seen["client_credential"] == SECRET and seen["client_id"] == "client-1"


def test_msal_app_with_a_certificate(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    import msal

    pem = tmp_path / "key.pem"
    pem.write_text("-----BEGIN PRIVATE KEY-----\nAAAA\n-----END PRIVATE KEY-----\n", "ascii")
    seen: dict[str, Any] = {}
    monkeypatch.setattr(
        msal, "ConfidentialClientApplication", lambda cid, **kw: seen.update(kw) or object()
    )
    cfg = settings(
        graph_client_secret=None, graph_certificate_path=pem, graph_certificate_thumbprint="a" * 40
    )
    MsalTokenProvider(cfg)
    assert seen["client_credential"]["thumbprint"] == "a" * 40
    assert seen["client_credential"]["private_key"].startswith("-----BEGIN")
    missing = settings(
        graph_client_secret=None,
        graph_certificate_path=tmp_path / "missing.pem",
        graph_certificate_thumbprint="a" * 40,
    )
    with pytest.raises(CaseError) as err:
        MsalTokenProvider(missing)
    assert str(tmp_path) not in err.value.message


# ------------------------------------------------------------------ configuration


@pytest.mark.parametrize(
    "missing",
    ["graph_tenant_id", "graph_client_id", "graph_drive_id", "graph_folder_item_id"],
)
def test_missing_graph_settings_name_the_variable(missing: str) -> None:
    with pytest.raises(ValidationError, match=f"CASE_{missing.upper()} is required"):
        settings(**{missing: None})


def test_exactly_one_credential_is_required(tmp_path: Path) -> None:
    with pytest.raises(ValidationError, match="exactly one of"):
        settings(graph_client_secret=None)
    with pytest.raises(ValidationError, match="exactly one of"):
        settings(graph_certificate_path=tmp_path, graph_certificate_thumbprint="a" * 40)
    with pytest.raises(ValidationError, match="CASE_GRAPH_CERTIFICATE_THUMBPRINT"):
        settings(graph_client_secret=None, graph_certificate_path=tmp_path)


@pytest.mark.parametrize("field", ["graph_tenant_id", "graph_drive_id", "graph_folder_item_id"])
def test_ids_that_could_change_the_url_are_rejected(field: str) -> None:
    for bad in ("a/b", "a?b", "a b", "a#b", "../x"):
        with pytest.raises(ValidationError):
            settings(**{field: bad})


def test_the_secret_is_masked_in_the_settings_repr() -> None:
    assert SECRET not in repr(settings()) and SECRET not in str(settings().model_dump())


def test_local_is_the_default_and_needs_no_graph_settings(monkeypatch: pytest.MonkeyPatch) -> None:
    import os

    for key in [k for k in os.environ if k.startswith("CASE_")]:
        monkeypatch.delenv(key)
    assert Settings(root=CASE).source == "local"  # type: ignore[call-arg]
