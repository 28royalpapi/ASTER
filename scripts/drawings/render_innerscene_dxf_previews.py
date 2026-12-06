#!/usr/bin/env python3
"""Render ASTER's acquired CC0 DXF files into validated PNG curriculum previews.

The original DXF files are never modified. PNGs are local teaching derivatives
linked to each original source item and checksum in the manifest/index.
"""
from __future__ import annotations

import json
import sys
import traceback
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

import ezdxf
from ezdxf import recover
from ezdxf.addons.drawing import matplotlib as ezdxf_matplotlib
from PIL import Image, ImageDraw, ImageFont

ROOT = Path("data/drawings/acquired/innerscene_cc0")
MANIFEST = ROOT / "manifest.jsonl"
INDEX = Path("data/curriculum/aster_real_drawing_examples_v1.json")
SUMMARY = ROOT / "acquisition_summary.json"
CONTACT = ROOT / "previews/contact_sheets/innerscene_all_drawings.jpg"
DPI = 300


def read_manifest() -> list[dict]:
    if not MANIFEST.exists():
        raise FileNotFoundError(MANIFEST)
    rows = []
    for line_no, line in enumerate(MANIFEST.read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip():
            continue
        try:
            rows.append(json.loads(line))
        except json.JSONDecodeError as exc:
            raise ValueError(f"Invalid manifest JSON at line {line_no}: {exc}") from exc
    return rows


def render_one(row: dict) -> dict:
    source = Path(row["local_path"])
    if not source.is_file():
        raise FileNotFoundError(f"DXF source missing: {source}")
    target = Path(row["local_preview_path"])
    target.parent.mkdir(parents=True, exist_ok=True)

    document, auditor = recover.readfile(source)
    if auditor.has_errors:
        errors = "; ".join(str(e) for e in auditor.errors[:5])
        raise ValueError(f"ezdxf audit errors: {errors}")

    modelspace = document.modelspace()
    if len(modelspace) == 0:
        raise ValueError("Modelspace contains no entities; refusing to emit an empty preview")

    ezdxf_matplotlib.qsave(
        modelspace,
        target,
        bg="#FFFFFF",
        fg="#111111",
        dpi=DPI,
    )
    with Image.open(target) as image:
        image.verify()
    with Image.open(target) as image:
        width, height = image.size
        if width < 200 or height < 200:
            raise ValueError(f"Rendered preview is too small: {width}x{height}")
        if image.format != "PNG":
            raise ValueError(f"Expected PNG derivative, got {image.format}")
    if target.stat().st_size < 1024:
        raise ValueError(f"Rendered file is suspiciously small: {target.stat().st_size} bytes")

    row["preview_status"] = "rendered_verified"
    row["preview_metadata"] = {
        "width_px": width,
        "height_px": height,
        "bytes": target.stat().st_size,
        "dpi": DPI,
        "renderer": f"ezdxf {ezdxf.__version__} drawing add-on / Matplotlib",
        "source_geometry": "original DXF modelspace",
        "rendered_at": datetime.now(timezone.utc).isoformat(),
    }
    row.setdefault("validation", {})["visual_preview_validated"] = True
    return {
        "asset_id": row.get("source_item_slug"),
        "title": row.get("title"),
        "discipline": row.get("discipline"),
        "building_type": row.get("building_type"),
        "view_type": row.get("view_type"),
        "source_path": source.as_posix(),
        "preview_path": target.as_posix(),
        "width_px": width,
        "height_px": height,
        "bytes": target.stat().st_size,
        "sha256": row.get("sha256"),
        "status": "rendered_verified",
    }


def build_contact_sheet(successes: list[dict]) -> None:
    if not successes:
        return
    thumb_w, thumb_h = 420, 300
    label_h = 58
    columns = 3
    rows = (len(successes) + columns - 1) // columns
    sheet = Image.new("RGB", (columns * thumb_w, rows * (thumb_h + label_h)), "white")
    draw = ImageDraw.Draw(sheet)
    try:
        font = ImageFont.truetype("DejaVuSans.ttf", 15)
        small = ImageFont.truetype("DejaVuSans.ttf", 12)
    except OSError:
        font, small = ImageFont.load_default(), ImageFont.load_default()

    for index, item in enumerate(successes):
        x = (index % columns) * thumb_w
        y = (index // columns) * (thumb_h + label_h)
        with Image.open(item["preview_path"]) as image:
            image = image.convert("RGB")
            image.thumbnail((thumb_w - 16, thumb_h - 16))
            sheet.paste(image, (x + (thumb_w - image.width) // 2, y + (thumb_h - image.height) // 2))
        draw.text((x + 8, y + thumb_h + 3), (item.get("title") or item["asset_id"])[:58], fill="#111111", font=font)
        label = f"{item.get('discipline')} | {item.get('building_type')} | {item.get('view_type')}"
        draw.text((x + 8, y + thumb_h + 29), label[:76], fill="#444444", font=small)
    CONTACT.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(CONTACT, format="JPEG", quality=88, optimize=True)


def main() -> int:
    manifest_rows = read_manifest()
    successes = []
    failures = []
    for row in manifest_rows:
        try:
            result = render_one(row)
            successes.append(result)
            print(f"RENDERED {row.get('source_item_slug')} {result['width_px']}x{result['height_px']} {result['bytes']} bytes", flush=True)
        except Exception as exc:
            row["preview_status"] = "render_failed"
            row["preview_error"] = f"{type(exc).__name__}: {exc}"
            row.setdefault("validation", {})["visual_preview_validated"] = False
            failures.append({"asset_id": row.get("source_item_slug"), "path": row.get("local_path"), "error": row["preview_error"]})
            print(f"RENDER_FAILED {row.get('source_item_slug')}: {row['preview_error']}", file=sys.stderr, flush=True)

    MANIFEST.write_text("\n".join(json.dumps(row, ensure_ascii=False) for row in manifest_rows) + "\n", encoding="utf-8")
    if INDEX.exists():
        index = json.loads(INDEX.read_text(encoding="utf-8"))
    else:
        index = {"curriculum_index_id": "aster_real_drawing_examples_v1", "schema_version": "1.0.0", "curriculum_records": []}

    records_by_id = {r.get("asset_id"): r for r in index.get("curriculum_records", [])}
    for row in manifest_rows:
        record = records_by_id.get(row.get("source_item_slug"))
        if record is None:
            record = {
                "asset_id": row.get("source_item_slug"),
                "title": row.get("title"),
                "discipline": row.get("discipline"),
                "building_type": row.get("building_type"),
                "view_type": row.get("view_type"),
                "project_group": row.get("project_group"),
                "original_path": row.get("local_path"),
                "source_url": row.get("source_item_url"),
                "file_format": "dxf",
                "sha256": row.get("sha256"),
                "rights_status": row.get("rights_status"),
                "curriculum_courses": [],
                "human_review_status": "pending",
                "engineering_use_status": "reference_and_learning_only_not_approved_for_construction",
            }
            index.setdefault("curriculum_records", []).append(record)
        record["preview_image_path"] = row.get("local_preview_path")
        record["preview_validated"] = row.get("preview_status") == "rendered_verified"
        record["preview_status"] = row.get("preview_status")
        if row.get("preview_error"):
            record["preview_error"] = row["preview_error"]

    discipline_counts = Counter(row.get("discipline") for row in manifest_rows)
    building_counts = Counter(row.get("building_type") for row in manifest_rows)
    verified_originals = sum(
        bool(row.get("sha256")) and Path(row.get("local_path", "")).is_file()
        for row in manifest_rows
    )
    verified_previews = len(successes)
    index["generated_at"] = datetime.now(timezone.utc).isoformat()
    index["status"] = "real_cc0_dxf_sources_with_rendered_previews_human_review_pending"
    index["counts"] = {
        "verified_original_drawing_files": verified_originals,
        "verified_visual_previews": verified_previews,
        "preview_render_failures": len(failures),
        "by_discipline": dict(discipline_counts),
        "by_building_type": dict(building_counts),
    }
    INDEX.parent.mkdir(parents=True, exist_ok=True)
    INDEX.write_text(json.dumps(index, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    build_contact_sheet(successes)
    summary = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "source": "Innerscene Drawing Library, item DXF includes CC0 1.0 dedication",
        "verified_original_drawing_files": verified_originals,
        "verified_visual_previews": verified_previews,
        "preview_render_failures": len(failures),
        "source_bytes": sum(row.get("bytes", 0) for row in manifest_rows),
        "by_discipline": dict(discipline_counts),
        "by_building_type": dict(building_counts),
        "drawing_files": successes,
        "render_failures": failures,
        "manifest": MANIFEST.as_posix(),
        "curriculum_index": INDEX.as_posix(),
        "contact_sheet": CONTACT.as_posix() if CONTACT.exists() else None,
        "caveat": "These are CC0 sample/reference drawings, not evidence of approved designs or construction fitness. Human content review is still pending.",
    }
    SUMMARY.write_text(json.dumps(summary, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps({k: summary[k] for k in ("verified_original_drawing_files", "verified_visual_previews", "preview_render_failures", "source_bytes", "by_discipline", "by_building_type")}, indent=2), flush=True)
    return 0 if verified_previews else 1


if __name__ == "__main__":
    raise SystemExit(main())
