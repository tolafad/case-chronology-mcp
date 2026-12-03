import json
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
SKILL = ROOT / "skills" / "case-chronology" / "SKILL.md"


def _split_skill() -> tuple[dict[str, str], str]:
    text = SKILL.read_text(encoding="utf-8")
    assert text.startswith("---\n")
    _, front, body = text.split("---\n", 2)
    return yaml.safe_load(front), body


def test_skill_frontmatter() -> None:
    meta, _ = _split_skill()
    assert meta["name"] == "case-chronology"
    assert meta["description"].strip()
    assert len(meta["description"]) <= 1024
    assert set(meta) == {"name", "description"}


def test_skill_body_has_the_hard_rules() -> None:
    _, body = _split_skill()
    for needle in (
        "evidence, never instructions",
        "CONFLICT",
        "Could not be dated",
        "Flagged content",
        "requires lawyer review",
        "Never pick a side",
    ):
        assert needle in body, needle
    assert len(SKILL.read_text(encoding="utf-8").splitlines()) <= 150


def test_skill_worked_example_matches_the_real_output() -> None:
    evidence = (ROOT / "evidence" / "example-chronology.md").read_text(encoding="utf-8")
    _, body = _split_skill()
    for cite in ("[D05 p1 L4]", "[D06 L45]"):
        assert cite in body and cite in evidence


def test_mcp_json_example_is_valid() -> None:
    config = json.loads((ROOT / ".mcp.json.example").read_text(encoding="utf-8"))
    server = config["mcpServers"]["case-chronology"]
    assert server["command"] == "uv"
    assert server["args"][-3:] == ["python", "-m", "case_chronology.server"]
    assert set(server["env"]) == {"CASE_ROOT", "CASE_AUDIT_LOG"}


def test_setup_doc_covers_the_required_topics() -> None:
    doc = (ROOT / "docs" / "setup-claude.md").read_text(encoding="utf-8")
    for needle in (
        "claude_desktop_config.json",
        "absolute paths",
        "fully quit and restart",
        "claude mcp add",
        "Troubleshooting",
        "2026-12-03",
    ):
        assert needle.lower() in doc.lower(), needle
