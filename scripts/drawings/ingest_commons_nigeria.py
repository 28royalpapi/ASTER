#!/usr/bin/env python3
"""Acquire real Nigerian architectural and structural drawing sheets from Wikimedia Commons.

Source: CCA "Find & Tell Elsewhere" digitisation of Nigerian architect
Michael Olutusen Onafowokan's building archive:
https://commons.wikimedia.org/wiki/Category:Buildings_by_Michael_Olutusen_Onafowokan

Only files with a permissive Commons licence (CC BY, CC BY-SA, CC0, or
public domain) are acquired. The licence/creator/source page is captured for
every file. NC, ND, unknown and non-free items are skipped.

The script downloads original source images and keeps project-level group IDs.
It is intentionally append-only, checksum-deduplicated and resumable.
"""
from __future__ import annotations

import argparse
import hashlib
import html
import json
import re
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import quote
from urllib.request import Request, urlopen

API = "https://commons.wikimedia.org/w/api.php"
ROOT_CATEGORY = "Category:Buildings by Michael Olutusen Onafowokan"
OUT_ROOT = Path("data/drawings/acquired/commons_nigeria")
MANIFEST = OUT_ROOT / "commons_nigeria_manifest.jsonl"
USER_AGENT = "ASTER-RealDrawingCorpus/1.0 (https://github.com/28royalpapi/ASTER; research acquisition)"
MAX_BATCH_BYTES = 500 * 1024 * 1024

DRAWING_WORDS = re.compile(
    r"\b(plan|plans|floor|elevation|section|sections|drawing|drwg|layout|detail|"
    r"foundation|stair|stairway|slab|beam|column|roof|site|drain|plumbing|"
    r"structural|reinforcement|framing|schedule|wall|window|door|truss|steel|"
    r"septic|tank|terrace|external works|landscape|planting|railing|"
    r"cross section|bookstack|concrete|pile|footing|girder)\b",
    re.I,
)
STRUCTURAL_WORDS = re.compile(
    r"\b(structural|reinforced concrete|\brc\b|beam|column|slab|reinforcement|"
    r"foundation|footing|pile|girder|truss|steelwork|steel work|iron work|"
    r"framing|connection|bar bending|stairway slab|gallery slab|"
    r"retaining wall|lintel|rebar)\b",
    re.I,
)
NON_BUILDING_WORDS = re.compile(
    r"\b(portrait|photograph|photo|headshot|logo|map of nigeria|"
    r"business card|newspaper|curriculum vitae|cv)\b", re.I
)
EXCLUDED_LICENCE_WORDS = re.compile(r"\b(nc|non.?commercial|nd|no.?derivatives|all rights reserved)\b", re.I)


def api_json(params: dict) -> dict:
    query = "&".join(f"{quote(str(k))}={quote(str(v))}" for k, v in params.items())
    req = Request(API + "?" + query, headers={"User-Agent": USER_AGENT, "Accept": "application/json"})
    for attempt in range(5):
        try:
            with urlopen(req, timeout=90) as response:
                if response.status != 200:
                    raise RuntimeError(f"Commons API HTTP {response.status}")
                return json.loads(response.read().decode("utf-8"))
        except Exception as exc:
            if attempt == 4:
                raise
            delay = 2 ** attempt
            print(f"Commons API retry after {delay}s: {exc}", file=sys.stderr, flush=True)
            time.sleep(delay)
    raise RuntimeError("Commons API retries exhausted")


def ext_value(ext: dict, key: str) -> str:
    value = ext.get(key, {})
    if isinstance(value, dict):
        value = value.get("value", "")
    return html.unescape(re.sub(r"<[^>]+>", " ", str(value or ""))).strip()


def permitted_licence(ext: dict) -> tuple[bool, str, str]:
    short = ext_value(ext, "LicenseShortName")
    url = ext_value(ext, "LicenseUrl")
    text = (short + " " + url).lower()
    # The CCA Nigeria drawings are typically CC BY-SA 4.0; this also accepts
    # other CC BY/CC BY-SA versions, CC0 and public-domain material.
    if EXCLUDED_LICENCE_WORDS.search(short) or "creativecommons.org/licenses/by-nc" in text or "creativecommons.org/licenses/by-nd" in text:
        return False, short, url
    allowed = (
        "cc by" in short.lower()
        or "cc0" in short.lower()
        or "public domain" in short.lower()
        or "pd-us" in short.lower()
        or "pd-old" in short.lower()
        or "creativecommons.org/publicdomain/zero" in text
    )
    return allowed, short or "UNSPECIFIED", url


def normalise_project(title: str, description: str = "") -> tuple[str, str]:
    clean = title
    if clean.startswith("File:"):
        clean = clean[5:]
    clean = re.sub(r"\.(jpg|jpeg|png|tif|tiff|webp|pdf)$", "", clean, flags=re.I)
    # File naming in this archive consistently starts with the building name,
    # followed by country/date/author or sheet title. Keep project tokens and
    # remove the individual drawing-view tokens.
    clean = re.split(
        r"\s+(?:Designed\s+by|Details?\s+of|Elevation|Elevations|Floor\s+Plan|"
        r"Ground\s+Floor|First\s+Floor|Second\s+Floor|Roof\s+Plan|Site\s+Plan|"
        r"Sections?\b|Plan\s+of|Drawing\s+No\.?|Drwg\b)",
        clean,
        flags=re.I,
    )[0]
    clean = re.sub(r"\b(?:19|20)\d{2}\b", "", clean)
    clean = re.sub(r"\s+", " ", clean).strip(" -_,.")
    if len(clean.split()) < 2:
        clean = (description[:100] or title).strip()
    slug = re.sub(r"[^a-z0-9]+", "-", clean.lower()).strip("-")[:90] or "unclassified-project"
    return slug, clean


def classify_domain(title: str, description: str) -> tuple[str, str]:
    text = title + " " + description
    if NON_BUILDING_WORDS.search(text) or not DRAWING_WORDS.search(text):
        return "exclude", "not_a_building_drawing_sheet"
    if STRUCTURAL_WORDS.search(text):
        return "structural", "structural_plan_or_detail"
    # Electrical/mechanical/plumbing schedules are not counted as architectural
    # or structural drawings in this phase.
    if re.search(r"\b(electrical|lighting circuit|distribution diagram|plumbing|"
                 r"water supply|sewerage|mechanical|hvac|air.?conditioning)\b", text, re.I):
        return "exclude", "mep_or_other_discipline"
    return "architectural", "architectural_plan_elevation_section_or_detail"


def category_members(category: str, kind: str) -> list[dict]:
    items = []
    cont = {}
    while True:
        params = {
            "action": "query", "format": "json", "generator": "categorymembers",
            "gcmtitle": category, "gcmtype": kind, "gcmlimit": "500",
        }
        if kind == "file":
            params.update({
                "prop": "imageinfo", "iiprop": "url|size|mime|sha1|extmetadata",
                "iiextmetadatafilter": "LicenseShortName|LicenseUrl|Artist|Credit|ImageDescription|DateTimeOriginal|UsageTerms|AttributionRequired|Copyrighted",
            })
        params.update(cont)
        payload = api_json(params)
        pages = (payload.get("query") or {}).get("pages", [])
        # MediaWiki format=json returns a pageid-keyed object by default;
        # formatversion=2 returns a list. Accept both response shapes.
        if isinstance(pages, dict):
            items.extend(pages.values())
        elif isinstance(pages, list):
            items.extend(pages)
        cont = payload.get("continue") or {}
        if not cont:
            break
    return items


def discover_categories() -> list[tuple[str, int]]:
    queue = [(ROOT_CATEGORY, 0)]
    seen = set()
    result = []
    while queue:
        category, depth = queue.pop(0)
        if category in seen:
            continue
        seen.add(category)
        result.append((category, depth))
        if depth >= 3:
            continue
        try:
            children = category_members(category, "subcat")
            for child in children:
                name = child.get("title")
                if name and name not in seen:
                    queue.append((name, depth + 1))
        except Exception as exc:
            print(f"SUBCATEGORY_LIST_FAILED {category}: {exc}", file=sys.stderr, flush=True)
    return result


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def file_signature_ok(path: Path, mime: str) -> bool:
    with path.open("rb") as handle:
        head = handle.read(16)
    if mime in ("image/jpeg", "image/jpg"):
        return head.startswith(b"\xff\xd8\xff")
    if mime == "image/png":
        return head.startswith(b"\x89PNG\r\n\x1a\n")
    if mime in ("image/tiff", "image/tif"):
        return head.startswith((b"II*\x00", b"MM\x00*"))
    if mime == "image/webp":
        return head.startswith(b"RIFF") and head[8:12] == b"WEBP"
    return False


def safe_filename(title: str) -> str:
    name = title[5:] if title.startswith("File:") else title
    name = re.sub(r"[^A-Za-z0-9._-]+", "_", name)
    return name[:180]


def load_done() -> tuple[set[str], set[str]]:
    ids, hashes = set(), set()
    if not MANIFEST.exists():
        return ids, hashes
    for line in MANIFEST.read_text(encoding="utf-8").splitlines():
        try:
            row = json.loads(line)
            if row.get("source_file_title") and row.get("sha256") and Path(row.get("local_path", "")).is_file():
                ids.add(row["source_file_title"])
            if row.get("sha256"):
                hashes.add(row["sha256"])
        except Exception:
            continue
    return ids, hashes


def classify_building_type(title: str, description: str, category_paths: list[str]) -> tuple[str, int | None, str]:
    text = " ".join([title, description, *category_paths]).lower()
    rules = [
        (r"\b(bungalow|single[ -]?storey|single[ -]?story|one[ -]?storey|one[ -]?story)\b", "bungalow_or_single_storey", 1, "explicit_single_storey_or_bungalow_term"),
        (r"\b(two[ -]?storey|two[ -]?story|2[ -]?storey|2[ -]?story|double[ -]?storey|duplex)\b", "two_storey_or_duplex", 2, "explicit_two_storey_or_duplex_term"),
        (r"\b(three[ -]?storey|three[ -]?story|3[ -]?storey|3[ -]?story)\b", "three_storey", 3, "explicit_three_storey_term"),
        (r"\b(four[ -]?storey|four[ -]?story|4[ -]?storey|4[ -]?story)\b", "four_storey", 4, "explicit_four_storey_term"),
        (r"\b(factory|factories|warehouse|industrial|workshop|manufacturing|production plant|hangar)\b", "industrial", None, "explicit_industrial_term"),
        (r"\b(office|bank|shop|retail|showroom|hotel|market|commercial|mall)\b", "commercial", None, "explicit_commercial_term"),
        (r"\b(school|college|university|hospital|clinic|stadium|arena|church|mosque|museum|library|civic|government|public building)\b", "institutional_or_public", None, "explicit_institutional_term"),
        (r"\b(bridge|culvert|tower|silo|tank|reservoir|pavilion|terminal|station|hangar)\b", "special_structure_or_infrastructure", None, "explicit_special_structure_term"),
        (r"\b(house|residence|residential|home|villa|apartment|flat|hostel|dormitory|terrace)\b", "residential_storey_count_unknown", None, "residential_term_storey_count_not_established"),
    ]
    for pattern, label, storeys, evidence in rules:
        if re.search(pattern, text, re.I):
            return label, storeys, evidence
    return "building_type_unclassified", None, "insufficient_title_or_description_evidence"


def classify_view_type(title: str, description: str) -> str:
    text = title + " " + description
    patterns = [
        (r"\b(site plan|site layout|block plan)\b", "site_plan"),
        (r"\b(foundation|footing|pile cap|raft)\b", "foundation_plan_or_detail"),
        (r"\b(column|beam|slab|reinforcement|rebar|truss|framing|structural)\b", "structural_plan_or_detail"),
        (r"\b(elevation)\b", "elevation"),
        (r"\b(section|cross.section)\b", "section"),
        (r"\b(roof plan|roofing plan)\b", "roof_plan"),
        (r"\b(floor plan|ground floor|first floor|second floor|third floor)\b", "floor_plan"),
        (r"\b(detail|schedule)\b", "detail_or_schedule"),
    ]
    for pattern, label in patterns:
        if re.search(pattern, text, re.I):
            return label
    return "drawing_view_unspecified"


def curriculum_courses(domain: str, building_type: str) -> list[str]:
    courses = ["architectural-document-reading"]
    if domain == "architectural":
        courses += ["building-level-and-roof-recognition", "architectural-elements-and-spatial-geometry"]
    elif domain == "structural":
        courses += ["structural-document-reading", "structural-design-reasoning"]
    else:
        courses += ["building-level-and-roof-recognition", "architectural-elements-and-spatial-geometry",
                    "structural-document-reading", "architectural-structural-coordination", "structural-design-reasoning"]
    if building_type == "industrial":
        courses.append("industrial-and-large-span-building-systems")
    if building_type == "special_structure_or_infrastructure":
        courses.append("special-structures-and-shells")
    return list(dict.fromkeys(courses))


def write_curriculum_index(rows: list[dict]) -> dict:
    verified = []
    for row in rows:
        local = Path(row.get("local_path", ""))
        if not row.get("sha256") or not local.is_file():
            continue
        verified.append({
            "asset_id": row.get("sha256"),
            "source_file_title": row.get("source_file_title"),
            "project_id": row.get("project_id"),
            "project_name": row.get("project_name"),
            "discipline": row.get("domain"),
            "sheet_class": row.get("sheet_class"),
            "building_type": row.get("building_type"),
            "storey_count_evidence": row.get("storey_count_evidence"),
            "building_type_evidence": row.get("building_type_evidence"),
            "view_type": row.get("view_type"),
            "original_image_path": local.as_posix(),
            "source_page": row.get("source_file_page"),
            "source_download_url": row.get("source_download_url"),
            "creator": row.get("creator"),
            "credit": row.get("credit"),
            "licence": row.get("licence"),
            "licence_url": row.get("licence_url"),
            "licence_obligations": row.get("licence_obligations"),
            "sha256": row.get("sha256"),
            "bytes": row.get("bytes"),
            "dimensions_px": {"width": row.get("width"), "height": row.get("height")},
            "curriculum_courses": curriculum_courses(row.get("domain", ""), row.get("building_type", "")),
            "human_review_status": "pending_visual_and_project_identity_review",
            "training_rights_review": "licence metadata captured; verify rights-holder/source terms and model-training derivative implications before production training",
            "engineering_use_status": "reference_and_learning_only_not_approved_for_construction",
        })
    from collections import Counter
    discipline_counts = Counter(row["discipline"] for row in verified)
    building_counts = Counter(row["building_type"] for row in verified)
    index_path = Path("data/curriculum/aster_commons_nigeria_examples_v1.json")
    index_path.parent.mkdir(parents=True, exist_ok=True)
    index_path.write_text(json.dumps({
        "curriculum_index_id": "aster_commons_nigeria_examples_v1",
        "schema_version": "1.0.0",
        "status": "real_source_images_ingested_human_review_pending",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "source": "Wikimedia Commons digitised archive associated with Nigerian architect Michael Olutusen Onafowokan",
        "provenance_policy": "Each row points to the original image, source file page, creator/credit and licence evidence. A project-level grouping is only a pairing candidate until manually reviewed.",
        "counts": {
            "verified_original_image_files": len(verified),
            "by_discipline": dict(discipline_counts),
            "by_building_type": dict(building_counts),
            "project_ids": len({row["project_id"] for row in verified}),
        },
        "curriculum_records": verified,
    }, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return {
        "index_path": index_path.as_posix(),
        "verified_curriculum_records": len(verified),
        "by_discipline": dict(discipline_counts),
        "by_building_type": dict(building_counts),
    }


def download_one(page: dict, category_paths: list[str], output_root: Path) -> dict | None:
    title = page.get("title", "")
    info = (page.get("imageinfo") or [{}])[0]
    ext = info.get("extmetadata") or {}
    permitted, licence, licence_url = permitted_licence(ext)
    if not permitted:
        return None
    mime = info.get("mime", "")
    if mime not in ("image/jpeg", "image/png", "image/tiff", "image/webp"):
        return None
    url = info.get("url")
    if not url:
        return None
    description = ext_value(ext, "ImageDescription")
    artist = ext_value(ext, "Artist")
    credit = ext_value(ext, "Credit")
    domain, sheet_class = classify_domain(title, description)
    if domain == "exclude":
        return None
    project_id, project_name = normalise_project(title, description)
    building_type, storey_count, building_type_evidence = classify_building_type(title, description, category_paths)
    view_type = classify_view_type(title, description)
    suffix = Path(url.split("?", 1)[0]).suffix.lower()
    if suffix not in (".jpg", ".jpeg", ".png", ".tif", ".tiff", ".webp"):
        suffix = {"image/jpeg": ".jpg", "image/png": ".png", "image/tiff": ".tif", "image/webp": ".webp"}.get(mime, ".bin")
    destination = output_root / project_id / domain / (safe_filename(title) + suffix)
    destination.parent.mkdir(parents=True, exist_ok=True)
    temporary = destination.with_suffix(destination.suffix + ".part")
    request = Request(url, headers={"User-Agent": USER_AGENT, "Accept": "image/*"})
    digest = hashlib.sha256()
    total = 0
    max_file = 60 * 1024 * 1024
    with urlopen(request, timeout=180) as response:
        if response.status != 200:
            raise RuntimeError(f"HTTP {response.status} while downloading {title}")
        with temporary.open("wb") as out:
            while True:
                chunk = response.read(1024 * 1024)
                if not chunk:
                    break
                total += len(chunk)
                if total > max_file:
                    raise RuntimeError(f"File exceeded 60 MB cap: {title}")
                digest.update(chunk)
                out.write(chunk)
    if total == 0 or not file_signature_ok(temporary, mime):
        temporary.unlink(missing_ok=True)
        raise RuntimeError(f"Empty or invalid image data for {title} ({mime})")
    temporary.replace(destination)
    return {
        "source_file_title": title,
        "project_id": project_id,
        "project_name": project_name,
        "country_region_hint": "Nigeria (archive includes Nigerian building projects; confirm per sheet)",
        "domain": domain,
        "sheet_class": sheet_class,
        "building_type": building_type,
        "storey_count_evidence": storey_count,
        "building_type_evidence": building_type_evidence,
        "view_type": view_type,
        "sheet_title": title[5:] if title.startswith("File:") else title,
        "description": description,
        "creator": artist,
        "credit": credit,
        "categories": category_paths,
        "source_file_page": info.get("descriptionurl"),
        "source_download_url": url,
        "licence": licence,
        "licence_url": licence_url,
        "licence_obligations": "Preserve attribution and follow the stated CC licence; share-alike applies to adaptations under CC BY-SA.",
        "width": info.get("width"),
        "height": info.get("height"),
        "mime": mime,
        "local_path": destination.as_posix(),
        "bytes": total,
        "sha1_source": info.get("sha1"),
        "sha256": digest.hexdigest(),
        "downloaded_at": datetime.now(timezone.utc).isoformat(),
        "status": "downloaded_original_verified",
        "validation": {"http_ok": True, "image_signature_ok": True, "sha256_recorded": True, "visual_review_required": True},
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--max-files", type=int, default=120)
    parser.add_argument("--max-bytes", type=int, default=MAX_BATCH_BYTES)
    parser.add_argument("--delay", type=float, default=0.25)
    args = parser.parse_args()

    OUT_ROOT.mkdir(parents=True, exist_ok=True)
    done_ids, done_hashes = load_done()
    categories = discover_categories()
    print("CATEGORIES " + json.dumps([name for name, _ in categories]), flush=True)
    candidates = []
    for category, depth in categories:
        try:
            pages = category_members(category, "file")
            for page in pages:
                page["_aster_category"] = category
                candidates.append(page)
        except Exception as exc:
            print(f"CATEGORY_FAILED {category}: {exc}", file=sys.stderr, flush=True)

    unique = {}
    for page in candidates:
        if page.get("title"):
            unique[page["title"]] = page
    print(f"DISCOVERED {len(unique)} unique Commons files across {len(categories)} categories", flush=True)

    new_count = 0
    new_bytes = 0
    skipped_done = skipped_licence_or_type = skipped_non_drawing = 0
    failures = []
    project_domains: dict[str, set[str]] = {}

    with MANIFEST.open("a", encoding="utf-8") as manifest:
        for title, page in sorted(unique.items()):
            if title in done_ids:
                skipped_done += 1
                continue
            if new_count >= args.max_files or new_bytes >= args.max_bytes:
                break
            info = (page.get("imageinfo") or [{}])[0]
            ext = info.get("extmetadata") or {}
            permitted, licence, licence_url = permitted_licence(ext)
            if not permitted or info.get("mime") not in ("image/jpeg", "image/png", "image/tiff", "image/webp"):
                skipped_licence_or_type += 1
                continue
            text = title + " " + ext_value(ext, "ImageDescription")
            domain, _ = classify_domain(title, ext_value(ext, "ImageDescription"))
            if domain == "exclude":
                skipped_non_drawing += 1
                continue
            size = info.get("size") or 0
            if new_bytes + size > args.max_bytes:
                continue
            try:
                row = download_one(page, [page.get("_aster_category", ROOT_CATEGORY)], OUT_ROOT)
                if not row:
                    skipped_licence_or_type += 1
                    continue
                if row["sha256"] in done_hashes:
                    Path(row["local_path"]).unlink(missing_ok=True)
                    skipped_done += 1
                    continue
                manifest.write(json.dumps(row, ensure_ascii=False) + "\n")
                manifest.flush()
                done_ids.add(title)
                done_hashes.add(row["sha256"])
                project_domains.setdefault(row["project_id"], set()).add(row["domain"])
                new_count += 1
                new_bytes += row["bytes"]
                print(f"INGESTED {row['domain']} {row['project_id']} {title} {row['bytes']} bytes {row['sha256']}", flush=True)
            except Exception as exc:
                failures.append({"source_file_title": title, "error": str(exc)})
                print(f"FAILED {title}: {exc}", file=sys.stderr, flush=True)
            time.sleep(max(0.0, args.delay))

    # Project domains are computed from all valid manifest rows, not this batch only.
    all_rows = []
    for line in MANIFEST.read_text(encoding="utf-8").splitlines():
        try:
            row = json.loads(line)
            if row.get("sha256") and Path(row.get("local_path", "")).is_file():
                all_rows.append(row)
        except Exception:
            continue
    by_project: dict[str, set[str]] = {}
    for row in all_rows:
        by_project.setdefault(row["project_id"], set()).add(row["domain"])
    candidate_pairs = sorted(project for project, domains in by_project.items() if {"architectural", "structural"}.issubset(domains))
    curriculum = write_curriculum_index(all_rows)
    summary = {
        "run_at": datetime.now(timezone.utc).isoformat(),
        "new_downloads": new_count,
        "new_bytes": new_bytes,
        "total_verified_downloads": len(all_rows),
        "verified_architectural_sheets": sum(r["domain"] == "architectural" for r in all_rows),
        "verified_structural_sheets": sum(r["domain"] == "structural" for r in all_rows),
        "verified_combined_discipline_sheets": sum(r["domain"] == "architectural_structural" for r in all_rows),
        "project_ids_with_both_architectural_and_structural_sheets": candidate_pairs,
        "paired_project_candidates": len(candidate_pairs),
        "discovered_unique_commons_files": len(unique),
        "skipped_already_acquired": skipped_done,
        "skipped_licence_or_file_type": skipped_licence_or_type,
        "skipped_non_drawing_or_other_discipline": skipped_non_drawing,
        "failures": failures,
        "manifest": MANIFEST.as_posix(),
        "curriculum": curriculum,
    }
    summary_path = OUT_ROOT / "commons_nigeria_summary.json"
    summary_path.write_text(json.dumps(summary, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps(summary, indent=2), flush=True)
    return 0 if new_count or not failures else 1


if __name__ == "__main__":
    raise SystemExit(main())
