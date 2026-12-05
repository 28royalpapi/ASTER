#!/usr/bin/env python3
"""Download real HABS measured drawing sheets from the Library of Congress.

This runs on a GitHub Actions runner (which can reach LOC/CDN). It downloads the
full-resolution TIFF exposed by each sheet's LOC resource JSON, checkpoints every
sheet, hashes files, deduplicates by source ID and SHA-256, and writes JSONL
provenance. It never counts a title sheet as a drawing, and never mislabels HABS
measured/as-built documentation as an original structural design package.

The pilot contains real architectural documentation for a historic house and
a Baroque star fort. Rights metadata is preserved per sheet. Any sheet whose
creator/employment status is not conclusively established remains provisional
for commercial model training rather than receiving an invented licence.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlencode, urlparse
from urllib.request import Request, urlopen

BASE = "https://www.loc.gov/pictures"
SEARCH_URL = BASE + "/search/?"
USER_AGENT = "ASTER-DrawingCorpus/1.0 (automated research download; Library of Congress HABS)"
MAX_BATCH_BYTES = 500 * 1024 * 1024

PROJECTS = {
    "ct0332": {
        "project_id": "HABS-CT0332",
        "title": "Mark Twain House",
        "building_class": "historic_detached_residential_house",
        "architectural_style": "Continental Picturesque; HABS also records Mississippi Steamboat style",
        "storeys_above_ground": 3,
        "basements": 1,
        "attic": True,
        "structural_system_observed": ["load-bearing brick masonry walls", "timber rafters", "timber floor joists", "timber ceiling joists"],
        "source_url": "https://www.loc.gov/item/ct0332/",
    },
    "fl0095": {
        "project_id": "HABS-FL0095",
        "title": "Castillo de San Marcos (Spanish Castle San Marcos / Fort Marion)",
        "building_class": "baroque_star_fort_castle_fortification",
        "architectural_style": "Baroque Star Fort",
        "storeys_above_ground": None,
        "basements": None,
        "attic": None,
        "structural_system_observed": ["coquina stone masonry", "bastioned star-fort geometry", "casemates", "moat and outworks"],
        "source_url": "https://www.loc.gov/item/fl0095/",
    },
    "va0315": {
        "project_id": "HABS-VA0315",
        "title": "Westover historic house and estate",
        "building_class": "historic_residential_manor",
        "architectural_style": "Georgian",
        "storeys_above_ground": 3,
        "basements": None,
        "attic": None,
        "structural_system_observed": ["Flemish-bond brick masonry", "segmental and gauged-brick arches", "framing details require sheet-level visual review"],
        "source_url": "https://www.loc.gov/pictures/item/va0315/",
    },
    "nj1029": {
        "project_id": "HABS-NJ1029",
        "title": "Roosevelt Stadium",
        "building_class": "stadium_baseball_grandstand_bleachers",
        "architectural_style": "WPA-era civic stadium",
        "storeys_above_ground": None,
        "basements": None,
        "attic": None,
        "structural_system_observed": ["Grandstand and bleacher construction; primary structural material requires sheet-level visual review"],
        "source_url": "https://www.loc.gov/pictures/item/nj1029/",
    },
}

def request_bytes(url: str, timeout: int = 90) -> bytes:
    """GET with bounded backoff for LOC's occasional 429/5xx responses."""
    for attempt in range(6):
        req = Request(url, headers={"User-Agent": USER_AGENT, "Accept": "*/*"})
        try:
            with urlopen(req, timeout=timeout) as response:
                if response.status != 200:
                    raise RuntimeError(f"HTTP {response.status} for {url}")
                return response.read()
        except Exception as exc:
            status = getattr(exc, "code", None)
            retryable = status in (429, 500, 502, 503, 504)
            if not retryable or attempt == 5:
                raise
            retry_after = getattr(exc, "headers", {}).get("Retry-After")
            try:
                delay = float(retry_after)
            except (TypeError, ValueError):
                delay = min(60.0, 3.0 * (2 ** attempt))
            print(f"LOC returned HTTP {status}; retry {attempt + 1}/5 after {delay:.1f}s", file=sys.stderr, flush=True)
            time.sleep(delay)
    raise RuntimeError(f"Download retries exhausted for {url}")

def get_json(url: str) -> dict:
    return json.loads(request_bytes(url).decode("utf-8"))

def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()

def classify_sheet(title: str) -> str:
    t = title.lower()
    rules = [
        (("basement",), "basement_plan"),
        (("first floor", "ground floor"), "ground_floor_plan"),
        (("second floor",), "second_floor_plan"),
        (("third floor",), "third_floor_plan"),
        (("attic",), "attic_plan"),
        (("roof",), "roof_plan"),
        (("floor plan",), "floor_plan"),
        (("elevation", "elevations"), "elevation"),
        (("section", "sections"), "section"),
        (("terreplein",), "fortification_terreplein_plan"),
        (("casement",), "fortification_casement_section"),
        (("detail", "details"), "architectural_or_masonry_detail"),
    ]
    for words, label in rules:
        if any(word in t for word in words):
            return label
    # Several HABS fortification sheets are numbered without descriptive titles.
    return "fortification_measured_plan_unlabelled_requires_visual_review" if "castillo" in t else "measured_plan_unlabelled_requires_visual_review"

def is_title_or_cover(title: str) -> bool:
    t = title.lower()
    return "title sheet" in t or "index sheet" in t or "cover sheet" in t

def load_existing(manifest: Path) -> tuple[set[str], set[str]]:
    source_ids, digests = set(), set()
    if manifest.exists():
        for line in manifest.read_text(encoding="utf-8").splitlines():
            try:
                row = json.loads(line)
                if row.get("source_item_id") and row.get("sha256") and row.get("local_path"):
                    source_ids.add(row["source_item_id"])
                if row.get("sha256"):
                    digests.add(row["sha256"])
            except json.JSONDecodeError:
                continue
    return source_ids, digests

def search_project(project_id: str) -> list[dict]:
    params = {
        "fo": "json",
        "q": f"Drawing: {project_id}",
        "fi": "number",
        "op": "PHRASE",
        "va": "exact",
        "co": "hh",
        "st": "gallery",
        "sg": "true",
        "c": "100",
    }
    payload = get_json(SEARCH_URL + urlencode(params))
    return payload.get("results", [])

def tiff_url_from_loc_full(full_url: str) -> str:
    """Map LOC's indexed medium JPEG URL to its paired archival TIFF URL.

    The pattern is verified against LOC's resource JSON: service/.../00001r.jpg
    maps to master/.../00001a.tif.
    """
    parsed = urlparse(full_url)
    path = parsed.path
    marker = "/storage-services/service/"
    if marker not in path or not path.endswith("r.jpg"):
        raise RuntimeError(f"Unrecognised LOC drawing image URL: {full_url}")
    path = path.replace(marker, "/master/", 1)
    path = path[:-5] + "a.tif"
    return "https://cdn.loc.gov" + path

def get_project_rights(project_key: str) -> str:
    record_url = f"https://www.loc.gov/pictures/collection/hh/item/{project_key.upper()}/?fo=json"
    record = get_json(record_url)
    rights = (record.get("item") or {}).get("rights_information") or ""
    if "No known restrictions on images made by the U.S. Government" not in rights:
        raise RuntimeError(f"Project-level HABS rights advisory does not permit unattended acquisition: {rights!r}")
    return rights

def download_sheet(project_key: str, project: dict, result: dict, rights: str, out_root: Path) -> dict:
    item_id = result["pk"]
    full_url = (result.get("image") or {}).get("full")
    if not full_url:
        raise RuntimeError("LOC search record exposes no full drawing image")
    image_url = tiff_url_from_loc_full(full_url)
    image_data = request_bytes(image_url, timeout=180)
    if len(image_data) < 10_000:
        raise RuntimeError(f"Downloaded file is implausibly small ({len(image_data)} bytes)")
    if image_data[:4] not in (b"II*\x00", b"MM\x00*"):
        raise RuntimeError(f"Expected LOC TIFF, received image header {image_data[:12]!r}")
    digest = sha256_bytes(image_data)
    safe_id = re.sub(r"[^a-zA-Z0-9._-]+", "_", item_id)
    destination = out_root / "architectural" / "habs" / project["project_id"] / f"{safe_id}.tif"
    destination.parent.mkdir(parents=True, exist_ok=True)
    temp = destination.with_suffix(destination.suffix + ".part")
    temp.write_bytes(image_data)
    temp.replace(destination)
    return {
        "source_item_id": item_id,
        "project_id": project["project_id"],
        "project_title": project["title"],
        "domain": "architectural",
        "building_class": project["building_class"],
        "architectural_style": project["architectural_style"],
        "storeys_above_ground": project["storeys_above_ground"],
        "basements": project["basements"],
        "attic": project["attic"],
        "observed_structural_system": project["structural_system_observed"],
        "sheet_title": result.get("title"),
        "sheet_type": classify_sheet(result.get("title", "")),
        "sheet_call_number": result.get("call_number"),
        "sheet_creator_as_catalogued": result.get("creator"),
        "creator_source_context": "Historic American Buildings Survey (HABS), National Park Service; per-sheet catalogued creator retained where supplied",
        "source_project_url": project["source_url"],
        "source_item_url": result.get("links", {}).get("item"),
        "source_resource_url": result.get("links", {}).get("resource"),
        "image_url": image_url,
        "rights_advisory": rights,
        "rights_status": "LOC_HABS_no_known_restrictions_for_US_government_made_images; copied-source caveat applies",
        "commercial_training_status": "provisional_pending_creator_and_source_material_check",
        "is_structural_design_sheet": False,
        "measured_as_built_documentation": True,
        "local_path": destination.as_posix(),
        "file_format": "tif",
        "bytes": len(image_data),
        "sha256": digest,
        "downloaded_at": datetime.now(timezone.utc).isoformat(),
        "validation": {"http_ok": True, "tiff_signature_ok": True, "sha256_recorded": True, "visual_review_required": True},
    }

def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, default=Path("data/drawings/acquired"))
    parser.add_argument("--project", action="append", choices=sorted(PROJECTS))
    parser.add_argument("--max-files", type=int, default=20)
    parser.add_argument("--max-bytes", type=int, default=MAX_BATCH_BYTES)
    args = parser.parse_args()
    projects = args.project or list(PROJECTS)
    manifest = args.output / "habs_manifest.jsonl"
    args.output.mkdir(parents=True, exist_ok=True)
    existing_ids, existing_hashes = load_existing(manifest)
    batch_count = 0
    batch_bytes = 0
    failures = []
    skipped_title = 0
    skipped_existing = 0

    with manifest.open("a", encoding="utf-8") as fp:
        for key in projects:
            project = PROJECTS[key]
            results = search_project(key)
            rights = get_project_rights(key)
            print(f"{key}: LOC returned {len(results)} drawing records", flush=True)
            for result in results:
                item_id = result.get("pk")
                title = result.get("title") or ""
                if not item_id or is_title_or_cover(title):
                    skipped_title += 1
                    continue
                if item_id in existing_ids:
                    skipped_existing += 1
                    continue
                if batch_count >= args.max_files or batch_bytes >= args.max_bytes:
                    print("Batch cap reached; manifest is checkpointed. Resume with another invocation.", flush=True)
                    print(json.dumps({"downloaded_this_batch": batch_count, "bytes_this_batch": batch_bytes, "skipped_title": skipped_title, "skipped_existing": skipped_existing, "failures": failures}, indent=2))
                    return 0
                try:
                    row = download_sheet(key, project, result, rights, args.output)
                    if row["sha256"] in existing_hashes:
                        Path(row["local_path"]).unlink(missing_ok=True)
                        skipped_existing += 1
                        continue
                    if batch_bytes + row["bytes"] > args.max_bytes:
                        Path(row["local_path"]).unlink(missing_ok=True)
                        print("Byte cap reached before this file; will resume on next invocation.", flush=True)
                        print(json.dumps({"downloaded_this_batch": batch_count, "bytes_this_batch": batch_bytes, "skipped_title": skipped_title, "skipped_existing": skipped_existing, "failures": failures}, indent=2))
                        return 0
                    fp.write(json.dumps(row, ensure_ascii=False) + "\n")
                    fp.flush()
                    existing_ids.add(item_id)
                    existing_hashes.add(row["sha256"])
                    batch_count += 1
                    batch_bytes += row["bytes"]
                    print(f"INGESTED {item_id}: {row['bytes']} bytes {row['sha256']}", flush=True)
                except Exception as exc:
                    failure = {"source_item_id": item_id, "title": title, "error": str(exc)}
                    failures.append(failure)
                    fp.write(json.dumps({"source_item_id": item_id, "project_id": project["project_id"], "status": "download_failed", **failure}, ensure_ascii=False) + "\n")
                    fp.flush()
                    print(f"FAILED {item_id}: {exc}", file=sys.stderr, flush=True)
                time.sleep(4.0)

    print(json.dumps({
        "downloaded_this_batch": batch_count,
        "bytes_this_batch": batch_bytes,
        "skipped_title_or_cover": skipped_title,
        "skipped_existing": skipped_existing,
        "failures": failures,
        "manifest": manifest.as_posix(),
    }, indent=2))
    # Failures are checkpointed, left retryable, and retried by the next batch invocation.
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
