#!/usr/bin/env python3
"""Acquire HABS measured-drawing sheet files from the Library of Congress.

This is an acquisition utility, not a synthetic-data generator. It downloads only
HABS drawing resources that the LOC record exposes as online images, records the
item-level rights advisory, hashes every file, and writes an append-only manifest.
It deliberately does not classify these as original design/construction drawings:
HABS sheets are measured/as-built documentation.

Usage:
  python scripts/drawings/ingest_habs.py --output data/private_drawings/habs
  python scripts/drawings/ingest_habs.py --output /data/aster/habs --project fl0095
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import time
from pathlib import Path
from urllib.parse import urlparse

import requests

API = "https://www.loc.gov/item/{item_id}/?fo=json"
PROJECTS = {
    "ct0332": {
        "project_id": "HABS-CT0332",
        "title": "Mark Twain House",
        "building_class": "historic_detached_residential_house",
        "storeys_above_ground": 3,
        "storey_evidence": "HABS sheet index names first, second and third floor plans",
        "structure_class": ["historic_masonry_and_timber_residential"],
        "source_url": "https://www.loc.gov/item/ct0332/",
    },
    "fl0095": {
        "project_id": "HABS-FL0095",
        "title": "Castillo de San Marcos",
        "building_class": "star_fort_castle_fortification",
        "storeys_above_ground": None,
        "storey_evidence": "Not applicable: fortification complex; do not force a conventional storey count",
        "structure_class": ["coquina_masonry_fortification", "bastioned_star_fort"],
        "source_url": "https://www.loc.gov/item/fl0095/",
    },
}

SESSION = requests.Session()
SESSION.headers.update({"User-Agent": "ASTER-DrawingCorpus/1.0 (research and preservation contact via LOC)"})

def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()

def safe_name(url: str, fallback: str) -> str:
    name = Path(urlparse(url).path).name
    return name if name and "." in name else fallback

def get_json(item_id: str) -> dict:
    response = SESSION.get(API.format(item_id=item_id), timeout=60)
    response.raise_for_status()
    return response.json()

def extract_drawing_files(record: dict) -> list[dict]:
    """Extract LOC resource file URLs; keep only image files in measured-drawing group."""
    results = []
    resources = record.get("resources") or []
    for resource in resources:
        label = " ".join(str(resource.get(k, "")) for k in ("title", "label", "caption")).lower()
        # LOC records often distinguish sheets/drawings from photographs and data pages.
        if "sheet" not in label and "drawing" not in label:
            continue
        for file_info in resource.get("files") or []:
            url = file_info.get("url") or file_info.get("image_url")
            if not url:
                continue
            if not re.search(r"\.(tif|tiff|jpg|jpeg|png)(?:$|\?)", url, re.I):
                continue
            results.append({"url": url, "resource_label": label, "rights": file_info.get("rights")})
    # Some LOC item JSON records expose image URLs in image field instead.
    if not results:
        for image in record.get("image") or []:
            url = image if isinstance(image, str) else image.get("url")
            if url and re.search(r"\.(tif|tiff|jpg|jpeg|png)(?:$|\?)", url, re.I):
                results.append({"url": url, "resource_label": "LOC image; verify drawing sheet against item record"})
    unique = {}
    for item in results:
        unique[item["url"]] = item
    return list(unique.values())

def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--project", choices=sorted(PROJECTS), action="append")
    parser.add_argument("--delay", type=float, default=0.35)
    args = parser.parse_args()
    chosen = args.project or list(PROJECTS)
    args.output.mkdir(parents=True, exist_ok=True)
    manifest_path = args.output / "manifest.jsonl"
    known = set()
    if manifest_path.exists():
        for line in manifest_path.read_text().splitlines():
            try:
                known.add(json.loads(line)["source_url"])
            except (ValueError, KeyError):
                continue

    totals = {"downloaded": 0, "skipped_existing": 0, "failed": 0, "projects": 0}
    with manifest_path.open("a", encoding="utf-8") as manifest:
        for item_id in chosen:
            project = PROJECTS[item_id]
            record = get_json(item_id)
            rights = record.get("rights") or record.get("rights_advisory") or ""
            if not rights:
                rights = "LOC item rights field not parsed; manual rights review required"
            files = extract_drawing_files(record)
            totals["projects"] += 1
            project_dir = args.output / project["project_id"]
            project_dir.mkdir(parents=True, exist_ok=True)
            if not files:
                manifest.write(json.dumps({
                    **project, "loc_item_id": item_id, "source_url": project["source_url"],
                    "status": "no_drawing_file_urls_exposed_by_api",
                    "rights_advisory": rights, "accepted_for_training": False,
                }, ensure_ascii=False) + "\\n")
                manifest.flush()
                continue
            for index, asset in enumerate(files, 1):
                source_url = asset["url"]
                if source_url in known:
                    totals["skipped_existing"] += 1
                    continue
                try:
                    response = SESSION.get(source_url, timeout=120, stream=True)
                    response.raise_for_status()
                    filename = safe_name(source_url, f"sheet_{index:04d}.jpg")
                    destination = project_dir / filename
                    temp = destination.with_suffix(destination.suffix + ".part")
                    with temp.open("wb") as output:
                        for chunk in response.iter_content(1024 * 1024):
                            if chunk:
                                output.write(chunk)
                    if temp.stat().st_size < 10_000:
                        raise ValueError(f"asset unexpectedly small: {temp.stat().st_size} bytes")
                    temp.replace(destination)
                    entry = {
                        **project, "loc_item_id": item_id, "source_url": source_url,
                        "local_path": str(destination), "bytes": destination.stat().st_size,
                        "sha256": sha256(destination), "rights_advisory": rights,
                        "resource_rights": asset.get("rights"),
                        "source_label": asset.get("resource_label"),
                        "drawing_kind": "measured_as_built_documentation",
                        "accepted_for_training": False,
                        "acceptance_note": "Downloaded and checksummed; requires visual sheet verification and item-level commercial AI-training rights review before acceptance.",
                    }
                    manifest.write(json.dumps(entry, ensure_ascii=False) + "\\n")
                    manifest.flush()
                    known.add(source_url)
                    totals["downloaded"] += 1
                except Exception as exc:
                    totals["failed"] += 1
                    manifest.write(json.dumps({
                        **project, "loc_item_id": item_id, "source_url": source_url,
                        "status": "download_failed", "error": str(exc),
                        "accepted_for_training": False,
                    }, ensure_ascii=False) + "\\n")
                    manifest.flush()
                time.sleep(args.delay)
    print(json.dumps(totals, indent=2))

if __name__ == "__main__":
    main()
