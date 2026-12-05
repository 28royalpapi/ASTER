"""Acquire real HABS/HAER drawing sheets with strict source-rights gates.

The collector downloads only Commons files carrying the explicit PD-US-NPS
category and a public-domain usage label. It does not treat all publicly visible
drawings as reusable. Acquired sheets remain unannotated and are not training
ready; project/sheet grouping and labels are candidates until human review.
"""
from __future__ import annotations

import argparse
import hashlib
import html
import json
import mimetypes
import re
import time
from pathlib import Path
from typing import Any, Callable, Iterable, Mapping
from urllib.parse import quote, urlencode, urlparse
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

API = "https://commons.wikimedia.org/w/api.php"
DEFAULT_SEED_MANIFEST_PATH = (Path(__file__).resolve().parents[2] / "data" / "drawing_sources" / "firecrawl_discovered_real_drawing_sources_v1.json")
DEFAULT_CATEGORIES = (
    "Files from the Historic American Buildings Survey",
    "Files from the Historic American Engineering Record",
)
USER_AGENT = "ASTER-RealDrawingCorpus/0.1 (https://github.com/28royalpapi/ASTER; archival drawing research; contact via repository issues)"
RIGHTS_CATEGORY_ALLOWLIST = {"pd us nps", "pd us gov", "pd-usgov", "pd-us-nps"}
STOREY_RE = re.compile(r"\b(?P<count>\d{1,2}|one|two|three|four|five|six|seven|eight|nine|ten)[\s-]*(?:story|storey)\b", re.I)
STOREY_WORDS = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10}
SHEET_RE = re.compile(r"\bsheet\s*(\d+)\s*of\s*(\d+)\b", re.I)
GROUP_RE = re.compile(r"\b(?:HAER|HABS|HALS)\s+([A-Z]{2,3}(?:[-,][A-Z0-9,-]+)?)", re.I)


def _meta_value(metadata: Mapping[str, Any], key: str) -> str:
    item = metadata.get(key, {})
    value = item.get("value", "") if isinstance(item, Mapping) else ""
    return html.unescape(re.sub(r"<[^>]+>", " ", str(value))).strip()


def _normalise_category(value: str) -> str:
    return re.sub(r"[_\s]+", " ", value.replace("Category:", "").strip().lower())


def _is_rights_eligible(ext: Mapping[str, Any], categories: Iterable[str]) -> tuple[bool, str]:
    category_set = {_normalise_category(x) for x in categories}
    tag_found = bool(category_set.intersection(RIGHTS_CATEGORY_ALLOWLIST))
    license_name = _meta_value(ext, "LicenseShortName").lower()
    usage_terms = _meta_value(ext, "UsageTerms").lower()
    public_domain_label = "public domain" in license_name or "public domain" in usage_terms
    if tag_found and public_domain_label:
        return True, "Commons PD-US-NPS/PD-US-Gov category plus explicit public-domain usage label"
    if not tag_found:
        return False, "required PD-US-NPS or PD-US-Gov category not present"
    return False, "public-domain usage label missing from file metadata"


def classify_sheet(title: str, description: str = "") -> dict[str, Any]:
    """Return conservative, explicitly candidate-only labels from catalogue text."""
    text = f"{title} {description}".lower()
    if re.search(r"\b(?:roof plan|roof framing|roof layout|truss detail|rafter)\b", text):
        sheet_type = "roof_or_roof_framing"
    elif re.search(r"\b(?:foundation|framing plan|structural plan|structural detail|beam|column|truss|steel frame)\b", text):
        sheet_type = "structural_or_foundation"
    elif re.search(r"\b(?:floor plans?|ground floor plans?|upper floor plans?|mezzanine plans?|basement plans?)\b", text):
        sheet_type = "architectural_floor_plan_candidate"
    elif re.search(r"\b(?:sections?|cross sections?|longitudinal sections?)\b", text):
        sheet_type = "section"
    elif re.search(r"\b(?:elevations?)\b", text):
        sheet_type = "elevation"
    elif re.search(r"\b(?:detail|connection|reinforcement)\b", text):
        sheet_type = "detail"
    else:
        sheet_type = "unknown"

    if re.search(r"\b(?:mill|factory|industrial|steel plant|packing house|power house|grain elevator|foundry)\b", text):
        building_type = "industrial"
    elif re.search(r"\b(?:apartment|residence|residential|house|bungalow|dwelling)\b", text):
        building_type = "residential"
    elif re.search(r"\b(?:school|university|hospital|museum|library|courthouse|church|station|office)\b", text):
        building_type = "institutional_or_commercial"
    else:
        building_type = "unknown"

    count_match = STOREY_RE.search(text)
    storeys = (int(count_match.group("count")) if count_match and count_match.group("count").isdigit() else STOREY_WORDS.get(count_match.group("count").lower())) if count_match else None
    if re.search(r"\b(?:one|single)[\s-]*(?:story|storey)\b", text):
        storeys = 1
    if building_type == "residential" and storeys == 1:
        building_type = "single_storey_residential_candidate"

    sheet_match = SHEET_RE.search(text)
    group_match = GROUP_RE.search(text)
    project_title_match = re.search(r"[-—]\s*(.+?)\s+(?:HABS|HAER|HALS)\b", title, re.I)
    project_group = group_match.group(0).strip() if group_match else (project_title_match.group(1).strip() if project_title_match else None)
    return {
        "sheet_type_candidate": sheet_type,
        "building_type_candidate": building_type,
        "storey_count_candidate": storeys,
        "sheet_number_candidate": int(sheet_match.group(1)) if sheet_match else None,
        "sheet_count_candidate": int(sheet_match.group(2)) if sheet_match else None,
        "project_group_candidate": project_group,
        "classification_evidence": "candidate labels from catalogue title/description only; visual confirmation required",
    }


def _fetch_json(url: str, timeout: int = 45, retries: int = 5) -> dict[str, Any]:
    """Fetch Commons metadata with bounded backoff for rate limits and transient outages."""
    last_error: Exception | None = None
    for attempt in range(retries):
        request = Request(
            url,
            headers={
                "User-Agent": USER_AGENT,
                "Accept": "application/json",
                "Accept-Language": "en",
            },
        )
        try:
            with urlopen(request, timeout=timeout) as response:
                payload = json.loads(response.read().decode("utf-8"))
            api_error = payload.get("error", {}) if isinstance(payload, dict) else {}
            if api_error.get("code") == "maxlag":
                raise RuntimeError("Wikimedia API maxlag: " + str(api_error.get("info", "")))
            return payload
        except HTTPError as exc:
            if exc.code not in {429, 500, 502, 503, 504}:
                raise
            last_error = exc
            retry_header = exc.headers.get("Retry-After") if exc.headers else None
            try:
                wait_seconds = float(retry_header) if retry_header else min(2 ** (attempt + 1), 30)
            except ValueError:
                wait_seconds = min(2 ** (attempt + 1), 30)
        except (URLError, TimeoutError, RuntimeError) as exc:
            last_error = exc
            wait_seconds = min(2 ** (attempt + 1), 30)
        if attempt + 1 < retries:
            time.sleep(wait_seconds)
    raise RuntimeError(
        f"Wikimedia Commons API unavailable after {retries} attempts: {last_error}"
    )


def _download(url: str, destination: Path, max_bytes: int, timeout: int = 90,
              retries: int = 4) -> bytes:
    parsed = urlparse(url)
    if parsed.scheme != "https" or parsed.hostname != "upload.wikimedia.org":
        raise ValueError("Refusing asset URL outside HTTPS upload.wikimedia.org")
    last_error: Exception | None = None
    for attempt in range(retries):
        request = Request(url, headers={"User-Agent": USER_AGENT, "Accept": "image/*"})
        try:
            with urlopen(request, timeout=timeout) as response:
                content_type = response.headers.get("Content-Type", "").split(";")[0].lower()
                declared_length = response.headers.get("Content-Length")
                if declared_length and int(declared_length) > max_bytes:
                    raise ValueError("asset exceeds configured byte limit")
                data = response.read(max_bytes + 1)
            if len(data) > max_bytes:
                raise ValueError("asset exceeds configured byte limit")
            if not content_type.startswith("image/") or not data:
                raise ValueError(f"expected image response, received {content_type or 'unknown'}")
            destination.parent.mkdir(parents=True, exist_ok=True)
            destination.write_bytes(data)
            return data
        except HTTPError as exc:
            if exc.code not in {429, 500, 502, 503, 504}:
                raise
            last_error = exc
            retry_header = exc.headers.get("Retry-After") if exc.headers else None
            try:
                wait_seconds = float(retry_header) if retry_header else min(2 ** (attempt + 1), 16)
            except ValueError:
                wait_seconds = min(2 ** (attempt + 1), 16)
        except (URLError, TimeoutError) as exc:
            last_error = exc
            wait_seconds = min(2 ** (attempt + 1), 16)
        if attempt + 1 < retries:
            time.sleep(wait_seconds)
    raise RuntimeError(f"Image server unavailable after {retries} attempts: {last_error}")


def _page_record(page: Mapping[str, Any], collection: str, images_dir: Path,
                 max_bytes: int, width: int) -> tuple[dict[str, Any] | None, str]:
    imageinfo = page.get("imageinfo") or []
    if not imageinfo:
        return None, "no_imageinfo"
    info = imageinfo[0]
    ext = info.get("extmetadata") or {}
    cats = [str(c.get("title", "")) for c in page.get("categories", [])]
    allowed, rights_reason = _is_rights_eligible(ext, cats)
    if not allowed:
        return None, f"rights_blocked: {rights_reason}"

    title = str(page.get("title", ""))
    original_url = str(info.get("url", ""))
    thumb_url = str(info.get("thumburl") or original_url)
    if not original_url.startswith("https://upload.wikimedia.org/"):
        return None, "source_url_not_on_commons_upload_host"
    digest_name = hashlib.sha256(title.encode("utf-8")).hexdigest()[:20]
    guessed_type = str(info.get("thumbmime") or info.get("mime") or "image/jpeg")
    extension = mimetypes.guess_extension(guessed_type) or ".img"
    try:
        payload = _download(thumb_url, images_dir / f"{digest_name}{extension}", max_bytes)
    except Exception as exc:
        return None, f"download_failed: {type(exc).__name__}: {exc}"

    description = _meta_value(ext, "ImageDescription")
    labels = classify_sheet(title, description)
    source_page = "https://commons.wikimedia.org/wiki/" + quote(title.replace(" ", "_"), safe=":/(),;_-")
    record = {
        "schema": "aster.real_drawing_asset.v1",
        "asset_id": digest_name,
        "collection": collection,
        "source_title": title,
        "source_page_url": source_page,
        "original_image_url": original_url,
        "downloaded_image_url": thumb_url,
        "local_image_path": str((images_dir / f"{digest_name}{extension}").as_posix()),
        "image_sha256": hashlib.sha256(payload).hexdigest(),
        "image_bytes": len(payload),
        "source_image_width_px": info.get("width"),
        "source_image_height_px": info.get("height"),
        "downloaded_image_width_px": info.get("thumbwidth", info.get("width")),
        "downloaded_image_height_px": info.get("thumbheight", info.get("height")),
        "source_date": _meta_value(ext, "Date"),
        "author": _meta_value(ext, "Artist"),
        "credit": _meta_value(ext, "Credit"),
        "source_description": description[:4000],
        "license_short_name": _meta_value(ext, "LicenseShortName"),
        "license_url": _meta_value(ext, "LicenseUrl"),
        "usage_terms": _meta_value(ext, "UsageTerms"),
        "rights_basis": rights_reason,
        "rights_jurisdiction": "United States",
        "rights_review": "PD-US-NPS/PD-US-Gov evidence; confirm territorial treatment before worldwide commercial deployment",
        "training_use_gate": "rights_gate_passed_annotation_and_domain_review_pending",
        **labels,
        "visual_annotation_status": "not_annotated",
        "human_review_required": True,
        "not_for_structural_design_or_code_compliance": True,
        "is_real_historical_drawing": True,
    }
    return record, "downloaded"


def _seed_page_record(seed: Mapping[str, Any], collection: str,
                      images_dir: Path, max_bytes: int) -> tuple[dict[str, Any] | None, str]:
    """Download an individually reviewed Commons page from the curated source registry."""
    if seed.get("rights_status") != "verified_public_domain_us_nps":
        return None, "curated_seed_rights_status_not_eligible"
    source_page = str(seed.get("source_page_url", ""))
    original_url = str(seed.get("original_asset_url", ""))
    if not source_page.startswith("https://commons.wikimedia.org/wiki/"):
        return None, "curated_seed_source_page_invalid"
    if not original_url.startswith("https://upload.wikimedia.org/"):
        return None, "curated_seed_original_url_invalid"
    title = str(seed.get("downloaded_asset_title") or seed.get("title") or seed.get("id") or "unnamed drawing")
    asset_id = hashlib.sha256((source_page + original_url).encode("utf-8")).hexdigest()[:20]
    extension = Path(urlparse(original_url).path).suffix.lower() or ".img"
    destination = images_dir / f"{asset_id}{extension}"
    try:
        payload = _download(original_url, destination, max_bytes)
    except Exception as exc:
        return None, f"curated_seed_download_failed: {type(exc).__name__}: {exc}"
    description_parts = [
        str(seed.get("title", "")),
        str(seed.get("project_title", "")),
        str(seed.get("source_record", "")),
        str(seed.get("building_type_candidate", "")),
        str(seed.get("drawing_sheet_reviewed", "")),
    ]
    labels = classify_sheet(title, " ".join(x for x in description_parts if x))
    source_form = str(seed.get("building_type_candidate", "")).lower()
    if "bungalow" in source_form:
        labels["building_type_candidate"] = "residential"
        labels["building_form_candidate"] = "bungalow"
    elif "prairie" in source_form:
        labels["building_type_candidate"] = "residential"
        labels["building_form_candidate"] = "prairie_style_residential"
    else:
        labels["building_form_candidate"] = (
            "bungalow" if "bungalow" in " ".join(description_parts).lower()
            else "unknown"
        )
    labels["classification_evidence"] = (
        "candidate labels from Firecrawl-reviewed catalogue/source metadata only; "
        "visual page/region confirmation required"
    )
    date = str(seed.get("date", ""))
    author = str(seed.get("author") or seed.get("architect") or "")
    source_record = str(seed.get("source_record", ""))
    rights_evidence = str(seed.get("rights_evidence", "Individually scraped Commons file page; see source_page_url"))
    return {
        "schema": "aster.real_drawing_asset.v1",
        "asset_id": asset_id,
        "collection": collection,
        "project_family_id": str(seed.get("id", asset_id)),
        "source_title": title,
        "source_page_url": source_page,
        "original_image_url": original_url,
        "downloaded_image_url": original_url,
        "local_image_path": destination.as_posix(),
        "image_sha256": hashlib.sha256(payload).hexdigest(),
        "image_bytes": len(payload),
        "source_image_width_px": seed.get("source_image_width_px"),
        "source_image_height_px": seed.get("source_image_height_px"),
        "downloaded_image_width_px": seed.get("source_image_width_px"),
        "downloaded_image_height_px": seed.get("source_image_height_px"),
        "source_date": date,
        "author": author,
        "credit": "Historic American Buildings Survey / Historic American Engineering Record; see source record",
        "source_description": source_record,
        "license_short_name": "Public domain (U.S. federal government work)",
        "license_url": "https://commons.wikimedia.org/wiki/Commons:Licensing#Material_in_the_public_domain",
        "usage_terms": "Public domain in the United States as stated by the individual Commons file page",
        "rights_basis": "Individually scraped Commons file page: PD-US-NPS public-domain usage statement",
        "rights_evidence": rights_evidence,
        "rights_jurisdiction": "United States",
        "rights_review": "U.S. public-domain status checked on the individual file page; worldwide territorial clearance still required",
        "training_use_gate": "rights_gate_passed_annotation_and_domain_review_pending",
        **labels,
        "visual_annotation_status": "not_annotated",
        "human_review_required": True,
        "not_for_structural_design_or_code_compliance": True,
        "is_real_historical_drawing": True,
    }, "downloaded_curated_seed"


def _curated_seeds_from_manifest(path: str | Path) -> list[dict[str, Any]]:
    source = Path(path)
    raw = json.loads(source.read_text(encoding="utf-8"))
    seeds: list[dict[str, Any]] = []
    for item in raw.get("firecrawl_discoveries", []):
        if not isinstance(item, Mapping):
            continue
        seeds.append(dict(item))
        paired = item.get("paired_structural_sheet")
        if isinstance(paired, Mapping):
            nested = dict(paired)
            nested.setdefault("id", str(item.get("id", "project")) + "-paired-structural")
            nested.setdefault("rights_status", item.get("rights_status"))
            nested.setdefault("rights_evidence", paired.get("rights_evidence") or item.get("rights_evidence"))
            nested.setdefault("source_record", paired.get("source_record") or item.get("source_record"))
            nested.setdefault("project_title", item.get("title"))
            nested.setdefault("building_type_candidate", item.get("building_type_candidate"))
            nested.setdefault("date", paired.get("date") or item.get("date"))
            seeds.append(nested)
    return seeds


def collect(
    output_dir: str | Path,
    *,
    max_assets: int = 1000,
    max_candidates: int = 10000,
    max_bytes: int = 20_000_000,
    width: int = 3840,
    categories: Iterable[str] = DEFAULT_CATEGORIES,
    fetch_json: Callable[[str], dict[str, Any]] = _fetch_json,
    sleep_seconds: float = 0.25,
    seed_manifest_path: str | Path = DEFAULT_SEED_MANIFEST_PATH,
    seed_only: bool = False,
) -> dict[str, Any]:
    if max_assets < 1 or max_candidates < 1 or max_bytes < 1024 or width < 512:
        raise ValueError("invalid collection limits")
    root = Path(output_dir)
    images_dir = root / "images"
    root.mkdir(parents=True, exist_ok=True)
    manifest_path = root / "manifest.jsonl"
    records: list[dict[str, Any]] = []
    skipped: dict[str, int] = {}
    candidate_count = 0
    seed_candidates = 0
    seed_download_errors: list[str] = []
    catalogue_api_available = True

    try:
        curated_seeds = _curated_seeds_from_manifest(seed_manifest_path)
    except (OSError, json.JSONDecodeError, TypeError) as exc:
        curated_seeds = []
        seed_download_errors.append(f"seed_manifest_unavailable: {type(exc).__name__}: {exc}")
    for seed in curated_seeds:
        if len(records) >= max_assets:
            break
        if seed.get("rights_status") != "verified_public_domain_us_nps":
            skipped["curated_seed_quarantined_by_rights_status"] = skipped.get("curated_seed_quarantined_by_rights_status", 0) + 1
            continue
        seed_candidates += 1
        record, status = _seed_page_record(
            seed, "Firecrawl individually rights-reviewed HABS/HAER seed",
            images_dir, max_bytes
        )
        if record:
            if any(existing.get("image_sha256") == record.get("image_sha256") for existing in records):
                skipped["duplicate_image_content"] = skipped.get("duplicate_image_content", 0) + 1
            else:
                records.append(record)
        else:
            skipped[status] = skipped.get(status, 0) + 1
            seed_download_errors.append(f"{seed.get('id', 'unknown')}: {status}")
        if sleep_seconds:
            time.sleep(sleep_seconds)

    for category in (() if seed_only else categories):
        continuation: dict[str, str] = {}
        while candidate_count < max_candidates and len(records) < max_assets:
            params: dict[str, str] = {
                "action": "query", "format": "json", "maxlag": "5", "generator": "categorymembers",
                "gcmtitle": "Category:" + category, "gcmtype": "file", "gcmlimit": "500",
                "prop": "imageinfo|categories", "iiprop": "url|size|mime|extmetadata",
                "iiurlwidth": str(width), "cllimit": "max", "clshow": "hidden",
            }
            params.update(continuation)
            try:
                payload = fetch_json(API + "?" + urlencode(params))
            except Exception as exc:
                catalogue_api_available = False
                reason = f"catalogue_api_unavailable: {type(exc).__name__}: {exc}"
                skipped[reason] = skipped.get(reason, 0) + 1
                break
            pages = (payload.get("query") or {}).get("pages") or {}
            for page in sorted(pages.values(), key=lambda p: str(p.get("title", ""))):
                candidate_count += 1
                if candidate_count > max_candidates or len(records) >= max_assets:
                    break
                record, status = _page_record(page, category, images_dir, max_bytes, width)
                if record:
                    if any(existing.get("image_sha256") == record.get("image_sha256") for existing in records):
                        skipped["duplicate_image_content"] = skipped.get("duplicate_image_content", 0) + 1
                    else:
                        records.append(record)
                        if sleep_seconds:
                            time.sleep(sleep_seconds)
                else:
                    skipped[status] = skipped.get(status, 0) + 1
            cont = payload.get("continue") or {}
            if not cont or candidate_count >= max_candidates or len(records) >= max_assets:
                break
            continuation = {str(k): str(v) for k, v in cont.items()}
            if sleep_seconds:
                time.sleep(sleep_seconds)

    with manifest_path.open("w", encoding="utf-8") as handle:
        for record in records:
            handle.write(json.dumps(record, sort_keys=True, ensure_ascii=False) + "\n")
    report = audit_records(records)
    report.update({
        "candidates_examined": candidate_count,
        "curated_seed_candidates_examined": seed_candidates,
        "curated_seed_download_errors": seed_download_errors,
        "catalogue_api_available": catalogue_api_available,
        "bulk_scan_requested": not seed_only,
        "bulk_catalogue_scan_complete": (catalogue_api_available and candidate_count < max_candidates and len(records) < max_assets) if not seed_only else None,
        "skipped_by_reason": skipped,
        "downloaded_assets": len(records),
        "manifest_path": str(manifest_path),
        "image_directory": str(images_dir),
        "configured_target": max_assets,
        "training_started": False,
    })
    (root / "audit.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    return report


def audit_records(records: Iterable[Mapping[str, Any]]) -> dict[str, Any]:
    rows = list(records)
    ids = [str(r.get("asset_id", "")) for r in rows]
    errors: list[str] = []
    if any(not value for value in ids):
        errors.append("asset_id_missing")
    if not rows:
        errors.append("no_eligible_drawing_assets_acquired")
    if len(ids) != len(set(ids)):
        errors.append("duplicate_asset_ids")
    hashes = [str(r.get("image_sha256", "")) for r in rows if r.get("image_sha256")]
    if len(hashes) != len(set(hashes)):
        errors.append("duplicate_image_content_hashes")
    for row in rows:
        if not row.get("image_sha256") or not row.get("source_page_url", "").startswith("https://commons.wikimedia.org/wiki/"):
            errors.append(f"{row.get('asset_id', 'unknown')}: missing file checksum or source page")
        if "PD-US-NPS" not in str(row.get("rights_basis", "")) and "PD-US-Gov" not in str(row.get("rights_basis", "")):
            errors.append(f"{row.get('asset_id', 'unknown')}: rights gate not satisfied")
        if row.get("training_use_gate") != "rights_gate_passed_annotation_and_domain_review_pending":
            errors.append(f"{row.get('asset_id', 'unknown')}: unsafe training gate")
        if row.get("not_for_structural_design_or_code_compliance") is not True:
            errors.append(f"{row.get('asset_id', 'unknown')}: engineering safety flag missing")
    counts: dict[str, int] = {}
    for row in rows:
        key = str(row.get("sheet_type_candidate", "unknown"))
        counts[key] = counts.get(key, 0) + 1
    return {
        "schema": "aster.real_drawing_corpus_audit.v1",
        "asset_count": len(rows),
        "sheet_type_candidate_counts": counts,
        "unique_asset_ids": len(set(ids)),
        "errors": errors,
        "rights_gate_valid": not errors,
        "annotation_ready": False,
        "training_ready": False,
        "engineering_design_ready": False,
        "interpretation": "Real source images with rights evidence are not yet labelled, independently checked or approved as training data.",
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Collect real, rights-screened HABS/HAER drawing assets.")
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--max-assets", type=int, default=1000)
    parser.add_argument("--max-candidates", type=int, default=10000)
    parser.add_argument("--max-bytes", type=int, default=20_000_000)
    parser.add_argument("--width", type=int, default=3840)
    parser.add_argument("--seed-only", action="store_true", help="Download only individually verified curated seed files; skip the Commons category crawl.")
    args = parser.parse_args()
    report = collect(args.output_dir, max_assets=args.max_assets,
                     max_candidates=args.max_candidates, max_bytes=args.max_bytes,
                     width=args.width, seed_only=args.seed_only)
    print(json.dumps(report, indent=2))
    return 0 if report["rights_gate_valid"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
