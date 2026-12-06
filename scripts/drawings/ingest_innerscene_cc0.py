#!/usr/bin/env python3
"""Acquire and index real CC0 building drawings from the Innerscene library.

Each accepted entry must pass an item-page CC0 check. The original CAD/PDF/SVG
file is retained, its site-provided visual preview is downloaded and validated,
and a curriculum index is generated from verified local files only.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
import time
from datetime import datetime, timezone
from io import BytesIO
from pathlib import Path
from urllib.parse import urljoin

import requests
from bs4 import BeautifulSoup
from PIL import Image

BASE = "https://www.innerscene.com"
CATALOGUE = "/tools/library/drawings"
ROOT = Path("data/drawings/acquired/innerscene_cc0")
MANIFEST = ROOT / "manifest.jsonl"
INDEX = Path("data/curriculum/aster_real_drawing_examples_v1.json")
RUN_SUMMARY = ROOT / "run_summary.json"
HEADERS = {"User-Agent": "ASTER-Open-Drawing-Intake/1.1 (https://github.com/28royalpapi/ASTER; CC0 source acquisition)"}
SESSION = requests.Session()
SESSION.headers.update(HEADERS)
TIMEOUT = (20, 120)

ARCH_SHEET_RE = re.compile(
    r"\b(architectur\w*|floor\s*plans?|site\s*plans?|roof\s*plans?|"
    r"elevations?|sections?|room\s*schedules?|house\s*plans?|"
    r"layout\s*plans?|building\s*plans?|plan\s*drawing)\b", re.I
)
STRUCT_RE = re.compile(
    r"\b(structur\w*|foundation\w*|footings?|piles?|columns?|beams?|"
    r"girders?|slabs?|reinforc\w*|rebar|trusses?|framing|steelwork|"
    r"connections?|retaining\s*walls?|shear\s*walls?|joists?|purlins?|"
    r"rafters?|load.?bearing|ring\s*beams?|post\s*bases?)\b", re.I
)
BAD_RE = re.compile(
    r"\b(trellis|pattern|logo|symbol|furniture|chair|table|door handle|"
    r"window handle|bolt|nut|washer|gear|pcb|electronics|vehicle|car part|"
    r"machine part|ornament|jewelry|jewellery|lamp|light fitting|switch|"
    r"outlet|plumbing fixture|bath tap|sink block)\b", re.I
)
MEP_RE = re.compile(
    r"\b(electrical circuit|lighting circuit|distribution diagram|"
    r"plumbing fixture|water supply diagram|sewerage diagram|hvac|"
    r"air.?conditioning|ductwork|wiring diagram)\b", re.I
)
ALLOWED_EXTS = {".dxf", ".dwg", ".pdf", ".svg", ".dwf", ".dwt", ".ifc"}


def get(url: str) -> requests.Response:
    last = None
    for attempt in range(5):
        try:
            response = SESSION.get(url, timeout=TIMEOUT)
            if response.status_code in (429, 500, 502, 503, 504):
                raise requests.HTTPError(f"HTTP {response.status_code}", response=response)
            response.raise_for_status()
            return response
        except Exception as exc:
            last = exc
            if attempt < 4:
                time.sleep(2 ** attempt)
    raise RuntimeError(f"GET {url}: {last}")


def parse_listing(max_pages: int = 120):
    seen: set[str] = set()
    for page in range(1, max_pages + 1):
        url = BASE + CATALOGUE + f"?page={page}"
        soup = BeautifulSoup(get(url).text, "html.parser")
        current = []
        for anchor in soup.select('a[href*="/tools/library/drawings/"]'):
            href = anchor.get("href", "")
            if not href or "/tag/" in href:
                continue
            full = urljoin(BASE, href.split("?")[0]).rstrip("/")
            if full == BASE + CATALOGUE or full in seen:
                continue
            slug = full.rsplit("/", 1)[-1]
            if not re.search(r"-[a-f0-9]{8}$", slug):
                continue
            seen.add(full)
            current.append(full)
        if not current:
            break
        for item_url in current:
            yield item_url
        time.sleep(0.08)


def page_details(item_url: str):
    soup = BeautifulSoup(get(item_url).text, "html.parser")
    h1 = soup.find("h1")
    title = h1.get_text(" ", strip=True) if h1 else item_url.rsplit("/", 1)[-1]
    page_text = soup.get_text(" ", strip=True)
    rights_ok = bool(re.search(r"Public domain\s*\(CC0\)", page_text, re.I))
    description = ""
    desc_heading = soup.find(["h2", "h3"], string=re.compile("Description", re.I))
    if desc_heading:
        desc_p = desc_heading.find_next("p")
        if desc_p:
            description = desc_p.get_text(" ", strip=True)
    download = soup.select_one('a[href*="/api/library/"][href$="/download"]')
    if not download:
        return None
    slug = item_url.rsplit("/", 1)[-1]
    filename_match = re.search(r"File:\s*([^\s]+)", page_text)
    filename = filename_match.group(1) if filename_match else slug.rsplit("-", 1)[0]
    extension = Path(filename).suffix.lower()
    if extension not in ALLOWED_EXTS:
        return None

    evidence = (title + " " + description).strip()
    if BAD_RE.search(evidence) or MEP_RE.search(evidence):
        return None
    structural = bool(STRUCT_RE.search(evidence))
    architectural = bool(ARCH_SHEET_RE.search(evidence))
    # A plan/section that expressly describes columns, supports, slabs or a
    # structural system is useful in the combined drawing-reading pathway.
    if structural and architectural:
        discipline = "architectural_structural"
    elif structural:
        discipline = "structural"
    elif architectural:
        discipline = "architectural"
    else:
        return None

    low = evidence.lower()
    if re.search(r"\b(bungalow|single[ -]?storey|single[ -]?story|one[ -]?storey|one[ -]?story)\b", low):
        building_type = "bungalow_or_single_storey"
        storeys = 1
    elif re.search(r"\b(two[ -]?storey|two[ -]?story|2[ -]?storey|2[ -]?story|double[ -]?storey)\b", low):
        building_type = "two_storey"
        storeys = 2
    elif re.search(r"\b(three[ -]?storey|three[ -]?story|3[ -]?storey|3[ -]?story)\b", low):
        building_type = "three_storey"
        storeys = 3
    elif re.search(r"\b(four[ -]?storey|four[ -]?story|4[ -]?storey|4[ -]?story)\b", low):
        building_type = "four_storey"
        storeys = 4
    elif re.search(r"\b(factory|warehouse|industrial|hangar|workshop|plant building)\b", low):
        building_type = "industrial"
        storeys = None
    elif re.search(r"\b(office|showroom|hotel|shop|retail|commercial)\b", low):
        building_type = "commercial"
        storeys = None
    elif re.search(r"\b(school|hospital|stadium|arena|church|mosque|museum|library|multipurpose hall|theatre|theater)\b", low):
        building_type = "institutional_or_public"
        storeys = None
    elif re.search(r"\b(pavilion|cabin|camp|shelter|gazebo|bridge)\b", low):
        building_type = "special_structure"
        storeys = None
    else:
        building_type = "building_type_unspecified"
        storeys = None

    view_type = "mixed_plan_section_detail"
    if re.search(r"\b(foundation|footing|pile|column|beam|slab|reinforcement|truss|structural plan)\b", low):
        view_type = "structural_plan_or_detail"
    elif re.search(r"\belevation\b", low):
        view_type = "elevation"
    elif re.search(r"\bsection\b", low):
        view_type = "section"
    elif re.search(r"\bplan\b", low):
        view_type = "floor_or_site_plan"

    return {
        "source": "Innerscene Drawing Library",
        "title": title,
        "description": description,
        "source_item_url": item_url,
        "download_url": urljoin(BASE, download.get("href")),
        "preview_url": f"{BASE}/api/library/{slug}/preview",
        "filename": filename,
        "file_format": extension.lstrip("."),
        "discipline": discipline,
        "building_type": building_type,
        "storey_count_evidence": storeys,
        "view_type": view_type,
        "rights_status": "CC0" if rights_ok else "not_explicitly_cc0",
        "rights_evidence": "Item page explicitly states Public domain (CC0)." if rights_ok else "No explicit CC0 statement found on item page.",
        "source_note": "The source identifies these as original library models/drawings; they must not be represented as approved construction designs.",
        "source_item_slug": slug,
    }


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def safe_name(value: str) -> str:
    return re.sub(r"[^A-Za-z0-9._-]+", "_", value).strip("._")[:180] or "drawing"


def preview_png(url: str, out_path: Path):
    response = get(url)
    if not response.headers.get("Content-Type", "").lower().startswith("image/"):
        raise ValueError(f"preview endpoint did not return an image: {response.headers.get('Content-Type')}")
    with Image.open(BytesIO(response.content)) as image:
        image.verify()
    with Image.open(BytesIO(response.content)) as image:
        if image.width < 100 or image.height < 100:
            raise ValueError(f"preview too small: {image.width}x{image.height}")
        out_path.parent.mkdir(parents=True, exist_ok=True)
        image.convert("RGB").save(out_path, format="PNG", optimize=True)
        return image.width, image.height, out_path.stat().st_size


def load_existing():
    completed = set()
    rows = []
    if MANIFEST.exists():
        for line in MANIFEST.read_text(encoding="utf-8").splitlines():
            try:
                row = json.loads(line)
                rows.append(row)
                path = Path(row.get("local_path", ""))
                if row.get("sha256") and path.is_file():
                    completed.add(row.get("source_item_url"))
            except Exception:
                continue
    return completed, rows


def curriculum_courses(discipline: str, building_type: str):
    courses = ["architectural-document-reading"]
    if discipline in {"architectural", "architectural_structural"}:
        courses += ["building-level-and-roof-recognition", "architectural-elements-and-spatial-geometry"]
    if discipline in {"structural", "architectural_structural"}:
        courses += ["structural-document-reading", "structural-design-reasoning"]
    if discipline == "architectural_structural":
        courses += ["architectural-structural-coordination"]
    if building_type == "industrial":
        courses.append("industrial-and-large-span-building-systems")
    return list(dict.fromkeys(courses))


def write_curriculum_index(rows):
    verified = []
    for row in rows:
        if row.get("status") not in {"downloaded_verified", "previously_verified"}:
            continue
        original = Path(row.get("local_path", ""))
        preview = Path(row.get("local_preview_path", ""))
        if not (original.is_file() and row.get("sha256")):
            continue
        verified.append({
            "asset_id": row.get("source_item_slug"),
            "title": row.get("title"),
            "discipline": row.get("discipline"),
            "building_type": row.get("building_type"),
            "storey_count_evidence": row.get("storey_count_evidence"),
            "view_type": row.get("view_type"),
            "original_path": original.as_posix(),
            "preview_image_path": preview.as_posix() if preview.is_file() else None,
            "source_url": row.get("source_item_url"),
            "file_format": row.get("file_format"),
            "sha256": row.get("sha256"),
            "preview_validated": preview.is_file(),
            "rights_status": row.get("rights_status"),
            "training_use": "CC0 item-page dedication; verify current item page and source ownership before downstream publication",
            "curriculum_courses": curriculum_courses(row.get("discipline", ""), row.get("building_type", "")),
            "human_review_status": "pending",
            "engineering_use_status": "reference_and_learning_only_not_approved_for_construction",
        })
    counts = {}
    building_counts = {}
    preview_count = 0
    for row in verified:
        counts[row["discipline"]] = counts.get(row["discipline"], 0) + 1
        building_counts[row["building_type"]] = building_counts.get(row["building_type"], 0) + 1
        preview_count += bool(row["preview_validated"])
    INDEX.parent.mkdir(parents=True, exist_ok=True)
    INDEX.write_text(json.dumps({
        "curriculum_index_id": "aster_real_drawing_examples_v1",
        "schema_version": "1.0.0",
        "status": "real_source_files_ingested_human_review_pending",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "source": "Innerscene Drawing Library item pages individually screened for explicit CC0",
        "provenance_policy": "Original source drawing and corresponding source preview are linked. One library item is not automatically a complete building drawing set.",
        "counts": {
            "verified_original_drawing_files": len(verified),
            "verified_visual_previews": preview_count,
            "by_discipline": counts,
            "by_building_type": building_counts,
        },
        "curriculum_records": verified,
    }, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return len(verified), preview_count, counts, building_counts


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--max-files", type=int, default=120)
    parser.add_argument("--max-bytes", type=int, default=500 * 1024 * 1024)
    args = parser.parse_args()
    ROOT.mkdir(parents=True, exist_ok=True)
    completed, old_rows = load_existing()
    candidates = list(parse_listing())
    print(f"CATALOGUE_ITEM_URLS_DISCOVERED={len(candidates)}", flush=True)
    acquired = 0
    acquired_bytes = 0
    failures = []
    new_rows = []
    with MANIFEST.open("a", encoding="utf-8") as manifest:
        for item_url in candidates:
            if item_url in completed:
                continue
            if acquired >= args.max_files or acquired_bytes >= args.max_bytes:
                break
            try:
                item = page_details(item_url)
                if not item or item["rights_status"] != "CC0":
                    continue
                response = get(item["download_url"])
                data = response.content
                if not data:
                    raise ValueError("empty source file")
                if len(data) > 100 * 1024 * 1024:
                    raise ValueError(f"source file too large: {len(data)}")
                if acquired_bytes + len(data) > args.max_bytes:
                    break
                digest = sha256_bytes(data)
                safe = safe_name(item["filename"])
                original = ROOT / item["discipline"] / item["building_type"] / safe
                if original.exists() and sha256_bytes(original.read_bytes()) != digest:
                    original = original.with_name(f"{original.stem}_{digest[:8]}{original.suffix}")
                original.parent.mkdir(parents=True, exist_ok=True)
                original.write_bytes(data)

                preview_path = ROOT / "previews" / item["discipline"] / item["building_type"] / f"{item['source_item_slug']}.png"
                preview_info = None
                preview_error = None
                try:
                    width, height, preview_bytes = preview_png(item["preview_url"], preview_path)
                    preview_info = {"width": width, "height": height, "bytes": preview_bytes}
                except Exception as exc:
                    preview_error = str(exc)

                row = {
                    **item,
                    "local_path": original.as_posix(),
                    "local_preview_path": preview_path.as_posix() if preview_info else None,
                    "bytes": len(data),
                    "sha256": digest,
                    "status": "downloaded_verified",
                    "downloaded_at": datetime.now(timezone.utc).isoformat(),
                    "preview_validation": preview_info,
                    "preview_error": preview_error,
                    "validation": {
                        "http_ok": True,
                        "nonempty": True,
                        "sha256_recorded": True,
                        "item_page_cc0_verified": True,
                        "visual_preview_validated": bool(preview_info),
                    },
                }
                manifest.write(json.dumps(row, ensure_ascii=False) + "\n")
                manifest.flush()
                new_rows.append(row)
                completed.add(item_url)
                acquired += 1
                acquired_bytes += len(data)
                print(f"ACQUIRED {item['discipline']} | {item['building_type']} | {item['title']} | {len(data)} bytes | preview={bool(preview_info)} | sha256={digest}", flush=True)
            except Exception as exc:
                failure = {"source_item_url": item_url, "status": "download_failed", "error": str(exc)}
                failures.append(failure)
                manifest.write(json.dumps(failure, ensure_ascii=False) + "\n")
                manifest.flush()
                print(f"FAILED {item_url}: {exc}", file=sys.stderr, flush=True)

    all_rows = old_rows + new_rows
    verified, previews, by_discipline, by_building = write_curriculum_index(all_rows)
    summary = {
        "run_at": datetime.now(timezone.utc).isoformat(),
        "catalogue_items_discovered": len(candidates),
        "new_files_this_run": acquired,
        "new_source_bytes_this_run": acquired_bytes,
        "previously_verified_items": len(completed) - acquired,
        "total_verified_original_files": verified,
        "total_verified_visual_previews": previews,
        "by_discipline": by_discipline,
        "by_building_type": by_building,
        "failed_items_this_run": len(failures),
        "manifest": MANIFEST.as_posix(),
        "curriculum_index": INDEX.as_posix(),
    }
    RUN_SUMMARY.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(summary, indent=2), flush=True)
    return 0 if verified > 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
