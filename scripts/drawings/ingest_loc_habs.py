#!/usr/bin/env python3
"""Acquire rights-screened HABS measured drawings from the Library of Congress.

Only HABS collection records explicitly describing drawings are considered.
Original TIFF resources are retained, checksummed and indexed with provenance.
Photographs, non-digitised records, restricted records and records without a
retrievable drawing master are skipped. HABS measured drawings are existing-
building documentation, not automatically issued construction design sheets.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urljoin

import requests

API = "https://www.loc.gov/pictures"
ROOT = Path("data/drawings/acquired/habs_loc")
MANIFEST = ROOT / "manifest.jsonl"
SUMMARY = ROOT / "run_summary.json"
CURRICULUM_INDEX = Path("data/curriculum/aster_habs_drawing_examples_v1.json")
SESSION = requests.Session()
SESSION.headers.update({"User-Agent": "ASTER-Research-Drawing-Intake/1.0 (public-domain HABS measured drawings)"})
TIMEOUT = (20, 120)


def get_json(url: str) -> dict:
    response = SESSION.get(url, timeout=TIMEOUT)
    response.raise_for_status()
    return response.json()


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def safe_name(value: str) -> str:
    return re.sub(r"[^A-Za-z0-9._-]+", "_", value).strip("._")[:160] or "habs_drawing"


def item_url(result: dict) -> str | None:
    links = result.get("links") or {}
    value = links.get("item") or result.get("id")
    return urljoin("https://www.loc.gov", value) if value else None


def resource_urls(payload: dict) -> list[str]:
    found: list[str] = []
    def walk(value):
        if isinstance(value, dict):
            for key, child in value.items():
                if key.lower() in {"larger", "largest", "full", "download"} and isinstance(child, str):
                    if child.startswith("http") and re.search(r"\.tiff?(?:$|\?)", child, re.I):
                        found.append(child)
                walk(child)
        elif isinstance(value, list):
            for child in value:
                walk(child)
    walk(payload.get("resources", []))
    # Some item responses expose a resource endpoint instead of embedded files.
    for resource in payload.get("resources", []) or []:
        if isinstance(resource, dict):
            for key in ("url", "id", "link"):
                candidate = resource.get(key)
                if isinstance(candidate, str) and candidate.startswith("http") and "/resource/" in candidate:
                    try:
                        detail = get_json(candidate + ("&" if "?" in candidate else "?") + "fo=json")
                        walk(detail.get("resource", {}))
                    except Exception:
                        pass
    return list(dict.fromkeys(found))


def classify(text: str) -> tuple[str, str]:
    t = text.lower()
    if re.search(r"\b(bridge|dam|power house|industrial|mill|factory|steel works|railroad|shipyard|plant)\b", t):
        return "engineering_or_industrial", "engineering_structure"
    if re.search(r"\b(school|hospital|church|courthouse|library|museum|station|theatre|theater|public building)\b", t):
        return "institutional_or_public", "building"
    if re.search(r"\b(house|residence|dwelling|cottage|mansion|duplex|bungalow)\b", t):
        return "residential", "building"
    return "building_type_unspecified", "building_or_structure"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--max-files", type=int, default=40)
    parser.add_argument("--max-bytes", type=int, default=500 * 1024 * 1024)
    parser.add_argument("--max-pages", type=int, default=8)
    args = parser.parse_args()
    ROOT.mkdir(parents=True, exist_ok=True)
    seen = set()
    if MANIFEST.exists():
        for line in MANIFEST.read_text(encoding="utf-8").splitlines():
            try:
                row = json.loads(line)
                if row.get("sha256") and Path(row.get("local_path", "")).is_file():
                    seen.add(row.get("item_url"))
            except Exception:
                continue
    acquired = 0
    total_bytes = 0
    skipped = 0
    errors = []
    query_terms = ["measured drawing", "floor plan drawing", "structural drawing", "industrial building drawing"]
    with MANIFEST.open("a", encoding="utf-8") as manifest:
        for query in query_terms:
            for page in range(1, args.max_pages + 1):
                if acquired >= args.max_files or total_bytes >= args.max_bytes:
                    break
                search_url = f"{API}/search/?q={requests.utils.quote(query)}&co=hh&c=100&sp={page}&fo=json"
                try:
                    results = get_json(search_url).get("results", [])
                except Exception as exc:
                    errors.append({"query": query, "page": page, "error": str(exc)})
                    break
                if not results:
                    break
                for result in results:
                    if acquired >= args.max_files or total_bytes >= args.max_bytes:
                        break
                    url = item_url(result)
                    if not url or url in seen:
                        continue
                    title = str(result.get("title", ""))
                    if not re.search(r"\b(drawing|plan|elevation|section|detail|framing)\b", title, re.I):
                        skipped += 1
                        continue
                    try:
                        payload = get_json(url.rstrip("/") + "/?fo=json")
                        item = payload.get("item", {})
                        text = " ".join(str(item.get(k, "")) for k in ("title", "summary", "medium", "notes", "created_published"))
                        if not re.search(r"\b(drawing|plan|elevation|section|detail|framing)\b", text, re.I):
                            skipped += 1
                            continue
                        if item.get("restriction") or item.get("rights") and "public domain" not in str(item.get("rights")).lower():
                            skipped += 1
                            continue
                        urls = resource_urls(payload)
                        if not urls:
                            skipped += 1
                            continue
                        # Prefer the archival TIFF master over reduced service images.
                        source = sorted(urls, key=lambda x: (0 if re.search(r"master", x, re.I) else 1, len(x)))[0]
                        response = SESSION.get(source, timeout=TIMEOUT)
                        response.raise_for_status()
                        data = response.content
                        if not data or not (data[:4] in (b"II*\x00", b"MM\x00*")):
                            skipped += 1
                            continue
                        if total_bytes + len(data) > args.max_bytes:
                            break
                        digest = sha256(data)
                        building_type, structure_type = classify(text)
                        control = str(item.get("control_number") or url.rstrip("/").rsplit("/", 1)[-1])
                        filename = safe_name(control + "_" + title) + ".tif"
                        path = ROOT / building_type / filename
                        path.parent.mkdir(parents=True, exist_ok=True)
                        if path.exists() and sha256(path.read_bytes()) != digest:
                            path = path.with_name(path.stem + "_" + digest[:8] + path.suffix)
                        path.write_bytes(data)
                        row = {
                            "source": "Library of Congress HABS collection",
                            "item_url": url,
                            "resource_url": source,
                            "title": title,
                            "control_number": control,
                            "collection": "hh",
                            "source_class": "real_measured_existing_building_documentation",
                            "rights_status": "HABS_program_public_domain_subject_to_item_level_restriction_check",
                            "rights_basis": "NPS states HABS/HAER/HALS program-created materials are public domain; item restriction field checked.",
                            "building_type": building_type,
                            "structure_type": structure_type,
                            "local_path": path.as_posix(),
                            "bytes": len(data),
                            "sha256": digest,
                            "retrieved_at": datetime.now(timezone.utc).isoformat(),
                            "status": "downloaded_tiff_checksum_verified",
                            "engineering_use": "drawing_reading_and_existing_building_reference_only",
                            "human_review_status": "pending",
                        }
                        manifest.write(json.dumps(row, ensure_ascii=False) + "\n")
                        manifest.flush()
                        seen.add(url)
                        acquired += 1
                        total_bytes += len(data)
                        print(f"ACQUIRED {title} | {building_type} | {len(data)} bytes | {digest}", flush=True)
                    except Exception as exc:
                        errors.append({"item_url": url, "error": str(exc)})
                        print(f"SKIP {url}: {exc}", flush=True)
                time.sleep(0.25)
    rows = []
    if MANIFEST.exists():
        for line in MANIFEST.read_text(encoding="utf-8").splitlines():
            try:
                row = json.loads(line)
                if row.get("sha256") and Path(row.get("local_path", "")).is_file():
                    rows.append(row)
            except Exception:
                pass
    summary = {
        "run_at": datetime.now(timezone.utc).isoformat(),
        "new_files": acquired,
        "new_bytes": total_bytes,
        "total_verified_tiff_files": len(rows),
        "skipped_records": skipped,
        "errors": errors,
        "by_building_type": {k: sum(1 for r in rows if r["building_type"] == k) for k in sorted({r["building_type"] for r in rows})},
        "manifest": MANIFEST.as_posix(),
        "note": "These are measured/as-built HABS records, not automatically issued design drawings. TIFFs are source masters; no reduced preview is counted as a separate sheet."
    }
    CURRICULUM_INDEX.parent.mkdir(parents=True, exist_ok=True)
    curriculum_rows = []
    for row in rows:
        curriculum_rows.append({
            "asset_id": row["sha256"][:16],
            "title": row["title"],
            "source_url": row["item_url"],
            "original_path": row["local_path"],
            "sha256": row["sha256"],
            "discipline": "architectural_or_engineering_measured_drawing",
            "building_type": row["building_type"],
            "sheet_type": "measured_existing_building_drawing",
            "source_class": row["source_class"],
            "rights_status": row["rights_status"],
            "human_review_status": "pending",
            "training_use": "drawing_reading_reference_after_human_review",
            "curriculum_courses": ["architectural-document-reading", "building-level-and-roof-recognition", "structural-document-reading", "existing-building-diagnosis-and-service-life"]
        })
    CURRICULUM_INDEX.write_text(json.dumps({
        "curriculum_index_id": "aster_habs_drawing_examples_v1",
        "schema_version": "1.0.0",
        "source": "Library of Congress HABS collection",
        "status": "source_files_acquired_human_review_pending",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "counts": {"verified_original_tiff_sheets": len(rows), "by_building_type": summary["by_building_type"]},
        "curriculum_records": curriculum_rows
    }, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    summary["curriculum_index"] = CURRICULUM_INDEX.as_posix()
    SUMMARY.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(summary, indent=2), flush=True)
    return 0 if rows else 1


if __name__ == "__main__":
    raise SystemExit(main())
