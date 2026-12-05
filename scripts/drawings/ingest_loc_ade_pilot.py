#!/usr/bin/env python3
"""Acquire two digitised Library of Congress drawings from one documented building project.

The two sheets are catalogued under ADE-UNIT 2043 (Thomas Jefferson Building):
- Architectural brickwork/approaches foundation plans and sections (LCCN 2010647122)
- Structural ironwork/bookstack framework plans, elevations, sections and details (LCCN 2022639118)

No known restrictions on publication is the LOC rights advisory for these item records.
This script preserves that source wording and does not treat it as a blanket AI-training licence.
"""
from __future__ import annotations

import hashlib
import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import requests

PROJECT_ID = "LOC-ADE-UNIT2043-THOMAS-JEFFERSON-BUILDING"
OUT = Path("data/drawings/acquired/paired_project_candidates") / PROJECT_ID
MANIFEST = OUT / "manifest.jsonl"
MAX_BATCH_BYTES = 500 * 1024 * 1024

SHEETS = [
    {
        "lccn": "2010647122",
        "catalogue_url": "https://www.loc.gov/item/2010647122/",
        "digital_id": "ppmsca.24938",
        "image_url": "https://cdn.loc.gov/master/pnp/ppmsca/24000/24938a.tif",
        "filename": "architectural_2010647122_brickwork_approaches_foundation_south.tif",
        "discipline": "architectural",
        "sheet_type": "masonry_brickwork_foundation_plans_and_sections",
        "title": "Brick work — approaches, foundation, south half; plans and sections",
        "created": "November 1894; retraced January 1895",
        "creator": ["Smithmeyer & Pelz", "Bernard R. Green"],
        "call_number": "ADE - UNIT 2043, no. 608",
        "rights_advisory": "No known restrictions on publication",
    },
    {
        "lccn": "2022639118",
        "catalogue_url": "https://www.loc.gov/item/2022639118/",
        "digital_id": "ppmsca.67016",
        "image_url": "https://cdn.loc.gov/master/pnp/ppmsca/67000/67016a.tif",
        "filename": "structural_2022639118_ironwork_bookstack_framework_plans_elevations_sections.tif",
        "discipline": "structural",
        "sheet_type": "ironwork_bookstack_framework_plans_elevations_sections_details",
        "title": "Iron work — north and south stacks; general drawing, framework and decks of bookstacks",
        "created": "1890s (LOC catalogue range: 1890–1900)",
        "creator": ["Smithmeyer & Pelz", "Bernard R. Green"],
        "call_number": "ADE - UNIT 2043",
        "rights_advisory": "No known restrictions on publication",
    },
]

HEADERS = {"User-Agent": "ASTER-Research-Drawing-Intake/1.0 contact: https://github.com/28royalpapi/ASTER"}

def is_tiff(header: bytes) -> bool:
    return header.startswith((b"II*\x00", b"MM\x00*", b"II+\x00", b"MM\x00+"))

def download(sheet: dict) -> dict:
    OUT.mkdir(parents=True, exist_ok=True)
    destination = OUT / sheet["filename"]
    if destination.is_file() and destination.stat().st_size > 0:
        with destination.open("rb") as handle:
            if is_tiff(handle.read(8)):
                digest = hashlib.sha256(destination.read_bytes()).hexdigest()
                return build_row(sheet, destination, destination.stat().st_size, digest, "already_present_verified")

    last_error = None
    for attempt in range(5):
        temporary = destination.with_suffix(destination.suffix + ".part")
        digest = hashlib.sha256()
        total = 0
        try:
            with requests.get(sheet["image_url"], headers=HEADERS, timeout=(30, 240), stream=True) as response:
                response.raise_for_status()
                first = b""
                with temporary.open("wb") as out:
                    for chunk in response.iter_content(chunk_size=1024 * 1024):
                        if not chunk:
                            continue
                        if not first:
                            first = chunk[:8]
                            if not is_tiff(first):
                                raise ValueError(f"Expected TIFF signature, received {first!r} ({response.headers.get('Content-Type')})")
                        total += len(chunk)
                        if total > MAX_BATCH_BYTES:
                            raise ValueError("Single source file exceeds 500 MB safety cap")
                        digest.update(chunk)
                        out.write(chunk)
                if total == 0:
                    raise ValueError("Empty response")
            temporary.replace(destination)
            return build_row(sheet, destination, total, digest.hexdigest(), "downloaded_verified")
        except Exception as exc:
            last_error = str(exc)
            temporary.unlink(missing_ok=True)
            if attempt < 4:
                time.sleep(2 ** attempt)
    raise RuntimeError(f"{sheet['lccn']} failed after retries: {last_error}")

def build_row(sheet: dict, path: Path, size: int, digest: str, status: str) -> dict:
    return {
        **sheet,
        "project_id": PROJECT_ID,
        "project_name": "Library of Congress Thomas Jefferson Building, Washington, D.C., USA",
        "project_pair_candidate": True,
        "pair_validation": "same LOC ADE unit and building; visual/title-block and revision alignment review still required",
        "rights_status": "LOC states 'No known restrictions on publication'; this is not represented as an explicit ML licence. Check underlying rights and public-domain status before accepted training use.",
        "local_path": path.as_posix(),
        "file_format": "tif",
        "bytes": size,
        "sha256": digest,
        "status": status,
        "downloaded_at": datetime.now(timezone.utc).isoformat(),
        "validation": {"http_ok": True, "tiff_signature_ok": True, "sha256_recorded": True, "visual_review_required": True},
    }

def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    seen = set()
    if MANIFEST.exists():
        for line in MANIFEST.read_text(encoding="utf-8").splitlines():
            try:
                row = json.loads(line)
                if row.get("sha256") and row.get("local_path") and Path(row["local_path"]).is_file():
                    seen.add(row["lccn"])
            except Exception:
                continue

    failures = []
    written = 0
    with MANIFEST.open("a", encoding="utf-8") as manifest:
        for sheet in SHEETS:
            if sheet["lccn"] in seen:
                continue
            try:
                row = download(sheet)
                manifest.write(json.dumps(row, ensure_ascii=False) + "\n")
                manifest.flush()
                written += 1
                print(f"INGESTED {row['lccn']} {row['discipline']} {row['bytes']} bytes sha256={row['sha256']}", flush=True)
            except Exception as exc:
                failures.append({"lccn": sheet["lccn"], "error": str(exc)})
                manifest.write(json.dumps({"lccn": sheet["lccn"], "project_id": PROJECT_ID, "status": "download_failed", "error": str(exc)}, ensure_ascii=False) + "\n")
                manifest.flush()
                print(f"FAILED {sheet['lccn']}: {exc}", file=sys.stderr, flush=True)

    good = []
    for line in MANIFEST.read_text(encoding="utf-8").splitlines():
        try:
            row = json.loads(line)
            if row.get("sha256") and row.get("local_path") and Path(row["local_path"]).is_file():
                good.append(row)
        except Exception:
            pass

    disciplines = {row["discipline"] for row in good}
    print(json.dumps({
        "new_downloads": written,
        "verified_source_files_present": len(good),
        "disciplines_present": sorted(disciplines),
        "same_project_pair_candidate": {"project_id": PROJECT_ID, "both_disciplines_present": {"architectural", "structural"}.issubset(disciplines)},
        "failures": failures,
        "manifest": MANIFEST.as_posix(),
    }, indent=2))
    return 1 if failures or not {"architectural", "structural"}.issubset(disciplines) else 0

if __name__ == "__main__":
    raise SystemExit(main())
