import pytest

from case_chronology.domain.errors import CaseError, ErrorCode


@pytest.mark.parametrize(
    "code", ["DOC_NOT_FOUND", "INVALID_INPUT", "WRITE_DISABLED", "FILE_TOO_LARGE", "INTERNAL"]
)
def test_case_error_carries_code_and_message(code: ErrorCode) -> None:
    err = CaseError(code, "safe message")
    assert err.code == code
    assert err.message == "safe message"
    assert str(err) == f"{code}: safe message"


def test_case_error_is_an_exception() -> None:
    with pytest.raises(CaseError):
        raise CaseError("INTERNAL", "boom")
