"""Load ASTER's version-controlled, evidence-aware printer catalogue."""
from __future__ import annotations

import json
from pathlib import Path

from .models import PrinterProfile


def load_printer_profiles(path: str | Path) -> dict[str, PrinterProfile]:
    """Load profiles keyed by profile_id; reject duplicate IDs and malformed data."""
    source = Path(path)
    try:
        raw_profiles = json.loads(source.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"Cannot load printer catalogue at {source}: {exc}") from exc

    if not isinstance(raw_profiles, list):
        raise ValueError("Printer catalogue root must be a JSON array")

    profiles: dict[str, PrinterProfile] = {}
    for raw in raw_profiles:
        if not isinstance(raw, dict):
            raise ValueError("Each printer profile must be a JSON object")
        profile = PrinterProfile.from_dict(raw)
        if profile.profile_id in profiles:
            raise ValueError(f"Duplicate printer profile id: {profile.profile_id}")
        profiles[profile.profile_id] = profile
    return profiles
