"""The documentation must point at real things and show current evidence (Ticket 12)."""

from pathlib import Path

import pytest
from check_docs import check, check_file
from check_docs import main as check_main
from sync_readme_examples import SyncError, sync_text
from sync_readme_examples import main as sync_main

from case_chronology.config import Settings

ROOT = Path(__file__).resolve().parent.parent


# ------------------------------------------------------------------ the real repository


def test_every_link_evidence_file_and_test_reference_in_the_docs_resolves() -> None:
    assert check(ROOT) == []
    assert check_main([]) == 0


def test_readme_and_runbook_examples_are_current() -> None:
    assert sync_main(["--check"]) == 0, "run scripts/sync_readme_examples.py"


def test_the_readme_and_runbook_show_every_generated_block() -> None:
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    runbook = (ROOT / "RUNBOOK.md").read_text(encoding="utf-8")
    for name in ("conflict", "person-rows", "diagram", "layers", "decisions"):
        assert f"<!-- sync:{name}:start -->" in readme
    assert "<!-- eval:start -->" in readme and "<!-- eval:end -->" in readme
    assert "<!-- sync:audit-sample:start -->" in runbook
    assert "```mermaid" in readme


def test_every_setting_is_documented_in_the_readme_and_the_runbook() -> None:
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    runbook = (ROOT / "RUNBOOK.md").read_text(encoding="utf-8")
    for field in Settings.model_fields:
        name = f"CASE_{field.upper()}"
        assert f"`{name}`" in readme, f"{name} missing from README"
        assert f"`{name}`" in runbook, f"{name} missing from RUNBOOK"


def test_status_table_has_every_ticket() -> None:
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    for number in ("01", "01b", "02", "03", "04", "05", "06", "07", "08", "09", "10", "11", "12"):
        assert any(r.startswith(f"| {number} |") for r in readme.splitlines()), number
    assert "| 12 | README, RUNBOOK, SECURITY, demo prep | Done" in readme


def test_the_demo_link_is_still_a_visible_todo() -> None:
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    assert "**Demo video:** TODO: link" in readme


# ------------------------------------------------------------------ check_docs on small trees


def tree(tmp_path: Path, files: dict[str, str]) -> Path:
    for rel, text in files.items():
        path = tmp_path / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return tmp_path


def test_check_reports_a_broken_link_and_accepts_good_ones(tmp_path: Path) -> None:
    root = tree(tmp_path, {
        "README.md": "[ok](docs/a.md) [dir](docs/) [web](https://x.invalid/y) [top](#top) "
                     "[bad](docs/missing.md) ![img](docs/nope.png) [frag](docs/a.md#section)",
        "docs/a.md": "[up](../README.md) [sib](b.md)",
        "docs/b.md": "text",
    })  # fmt: skip
    assert sorted(check(root)) == [
        "README.md: broken link docs/missing.md",
        "README.md: broken link docs/nope.png",
    ]


def test_check_ignores_links_inside_code_fences(tmp_path: Path) -> None:
    root = tree(tmp_path, {"README.md": "```\n[x](nowhere.md) `evidence/gone.png`\n```\n"})
    assert check(root) == []


def test_check_reports_missing_evidence_files(tmp_path: Path) -> None:
    root = tree(tmp_path, {
        "README.md": "See `evidence/real.md`, `evidence/gone.png` and `evidence/*-no-skill.pdf`.",
        "evidence/real.md": "x",
    })  # fmt: skip
    assert check(root) == ["README.md: missing evidence file evidence/gone.png"]


def test_check_verifies_test_references(tmp_path: Path) -> None:
    root = tree(tmp_path, {
        "SECURITY.md": "`tests/test_a.py::test_real` `tests/test_a.py::test_gone` "
                       "`tests/test_b.py::test_x` `tests/test_a.py::test_async`",
        "tests/test_a.py": "def test_real() -> None: ...\n\nasync def test_async() -> None: ...\n",
    })  # fmt: skip
    assert check(root) == [
        "SECURITY.md: tests/test_a.py has no test named test_gone",
        "SECURITY.md: missing test file tests/test_b.py",
    ]


def test_check_resolves_links_relative_to_the_file_that_holds_them(tmp_path: Path) -> None:
    root = tree(tmp_path, {"docs/a.md": "[x](b.md) [y](../README.md)", "README.md": "r"})
    assert check_file(root / "docs" / "a.md", root) == ["docs/a.md: broken link b.md"]


def test_check_main_exit_codes(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    tree(tmp_path, {"README.md": "[bad](nope.md)"})
    assert check_main(["--root", str(tmp_path)]) == 1
    assert "broken link nope.md" in capsys.readouterr().err
    (tmp_path / "README.md").write_text("fine", encoding="utf-8")
    assert check_main(["--root", str(tmp_path)]) == 0


# ------------------------------------------------------------------ sync on small trees


def test_sync_replaces_only_the_marked_block(tmp_path: Path) -> None:
    (tmp_path / "docs").mkdir()
    (tmp_path / "docs" / "decisions.md").write_text(
        "| ADR | Date |\n|---|---|\n| [001](adr/001-x.md) | d |\n", encoding="utf-8"
    )
    text = "intro\n<!-- sync:decisions:start -->\nold\n<!-- sync:decisions:end -->\noutro\n"
    new = sync_text(text, tmp_path)
    assert new.startswith("intro\n<!-- sync:decisions:start -->\n| ADR | Date |")
    assert "](docs/adr/001-x.md)" in new and "old" not in new and new.endswith("outro\n")
    assert sync_text(new, tmp_path) == new  # idempotent


def test_sync_rejects_an_unknown_block(tmp_path: Path) -> None:
    with pytest.raises(SyncError, match="unknown sync block"):
        sync_text("<!-- sync:nope:start -->\nx\n<!-- sync:nope:end -->", tmp_path)


def test_sync_check_flags_a_stale_file_and_write_fixes_it(tmp_path: Path) -> None:
    (tmp_path / "docs").mkdir()
    (tmp_path / "docs" / "decisions.md").write_text(
        "| a |\n|---|\n| [001](adr/x.md) |\n", encoding="utf-8"
    )
    readme = tmp_path / "README.md"
    readme.write_text("<!-- sync:decisions:start -->\nold\n<!-- sync:decisions:end -->\n", "utf-8")
    assert sync_main(["--check", "--root", str(tmp_path)]) == 1
    assert "old" in readme.read_text(encoding="utf-8")  # --check changes nothing
    assert sync_main(["--root", str(tmp_path)]) == 0
    assert sync_main(["--check", "--root", str(tmp_path)]) == 0


def test_sync_reports_a_missing_source_instead_of_writing_an_empty_block(tmp_path: Path) -> None:
    readme = tmp_path / "README.md"
    text = "<!-- sync:conflict:start -->\nkeep\n<!-- sync:conflict:end -->\n"
    readme.write_text(text, encoding="utf-8")
    assert sync_main(["--root", str(tmp_path)]) == 2
    assert readme.read_text(encoding="utf-8") == text
