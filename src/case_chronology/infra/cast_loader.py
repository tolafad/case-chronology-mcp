"""Load cast.yaml (known people and organisations). It is configuration, not a case document."""

import logging
from pathlib import Path
from typing import Any

import yaml
from pydantic import ValidationError

from case_chronology.domain.errors import CaseError
from case_chronology.domain.models import Cast, CastMember

log = logging.getLogger(__name__)


def load_cast(root: Path) -> Cast:
    """Read <root>/cast.yaml. Missing file -> empty Cast; invalid file -> CaseError INTERNAL."""
    path = root / "cast.yaml"
    if not path.is_file():
        return Cast()
    try:
        # safe_load never builds arbitrary Python objects (yaml.load would be unsafe).
        data: Any = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
        members = [CastMember(**{**p, "kind": "person"}) for p in data.get("people", [])] + [
            CastMember(**{**o, "kind": "organisation"}) for o in data.get("organisations", [])
        ]
        return Cast(members=members)
    except (OSError, yaml.YAMLError, ValidationError, TypeError, AttributeError) as exc:
        log.error("cast.yaml invalid: %s", exc)  # details to stderr only
        raise CaseError("INTERNAL", "cast list could not be loaded") from exc
