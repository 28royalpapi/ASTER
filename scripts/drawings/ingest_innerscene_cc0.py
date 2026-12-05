#!/usr/bin/env python3
"""Acquire genuine CC0 building and structural CAD drawings from Innerscene.

The source has 2,097 catalogue entries overall. We crawl only the architecture and
construction-details categories, inspect each item's own rights statement, and
download original CAD files. This is a bounded, resumable batch; it never counts
catalogue entries as files. One downloaded file = one acquired drawing asset.
"""
from __future__ import annotations
import argparse, hashlib, json, re, sys, time
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urljoin, urlparse
import requests
from bs4 import BeautifulSoup

BASE = "https://www.innerscene.com"
CATEGORIES = [
    # Crawl the entire 2,097-item public-domain library and classify each item from its own title/description.
    # This prevents overlooking building/structural sheets placed under a non-obvious category.
    ("all", "/tools/library/drawings"),
]
ROOT = Path("data/drawings/acquired/innerscene_cc0")
MANIFEST = ROOT / "manifest.jsonl"
HEADERS = {"User-Agent": "ASTER-Open-Drawing-Intake/1.0 (https://github.com/28royalpapi/ASTER)"}
SESSION = requests.Session()
SESSION.headers.update(HEADERS)
TIMEOUT = (20, 120)

ARCH_RE = re.compile(r"\b(bungalow|duplex|house|home|residen|apartment|flat|villa|mansion|building|school|hospital|stadium|hall|hotel|office|factory|warehouse|church|mosque|temple|castle|fort|museum|library|pavilion|shelter|station|terminal|hangar|roof plan|floor plan|elevation|section|site plan|architectural|architecture|floorplan|grandstand|arena|theatre|theater|commercial)\b", re.I)
STRUCT_RE = re.compile(r"\b(structur|foundation|footing|pile|raft|column|beam|girder|slab|reinforc|rebar|truss|framing|steelwork|steel work|timber frame|connection detail|retaining wall|shear wall|staircase|stair|roof frame|portal frame|purlin|joist|lintel|foundation plan|structural plan|load.?bearing|bookstack framework)\b", re.I)
BAD_RE = re.compile(r"\b(trellis|pattern|logo|symbol|furniture|chair|table|door handle|window handle|bolt|nut|washer|gear|pcb|electronics|vehicle|car part|machine part|ornament|jewelry|jewellery|lamp|light fitting|switch|outlet|plumbing fixture)\b", re.I)

def get(url: str) -> requests.Response:
    last = None
    for attempt in range(5):
        try:
            r = SESSION.get(url, timeout=TIMEOUT)
            if r.status_code in (429, 500, 502, 503, 504):
                raise requests.HTTPError(f"HTTP {r.status_code}", response=r)
            r.raise_for_status()
            return r
        except Exception as exc:
            last = exc
            if attempt < 4: time.sleep(2 ** attempt)
    raise RuntimeError(f"GET {url}: {last}")

def parse_listing(category: str, path: str, max_pages: int = 100):
    seen = set()
    for page in range(1, max_pages + 1):
        url = BASE + path + ("&" if "?" in path else "?") + f"page={page}"
        soup = BeautifulSoup(get(url).text, "html.parser")
        cards = []
        for a in soup.select('a[href*="/tools/library/drawings/"]'):
            href = a.get("href", "")
            if not href or "/tag/" in href or href.rstrip("/").endswith("/drawings"): continue
            full = urljoin(BASE, href.split("?")[0])
            if full in seen: continue
            # Listing pages contain category chips and the item detail links; only accept slugs with an item hash.
            slug = full.rsplit("/", 1)[-1]
            if not re.search(r"-[a-f0-9]{8}$", slug): continue
            seen.add(full)
            cards.append(full)
        if not cards:
            break
        for item_url in cards:
            yield category, item_url
        time.sleep(0.15)

def inspect_item(category: str, item_url: str):
    soup = BeautifulSoup(get(item_url).text, "html.parser")
    title_node = soup.find("h1")
    title = title_node.get_text(" ", strip=True) if title_node else item_url.rsplit("/",1)[-1]
    text = soup.get_text(" ", strip=True)
    rights = "CC0" if re.search(r"Public domain \(CC0\)", text, re.I) else ("US_GOV_PUBLIC_DOMAIN" if "public domain as a work of the US federal government" in text else "not_explicitly_cc0")
    dl = soup.select_one('a[href*="/api/library/"][href$="/download"]')
    if not dl: return None
    download_url = urljoin(BASE, dl.get("href"))
    description = ""
    desc = soup.find("h2", string=re.compile("Description", re.I))
    if desc:
        p = desc.find_next("p")
        if p: description = p.get_text(" ", strip=True)
    blob = (title + " " + description).lower()
    arch = bool(ARCH_RE.search(blob))
    struct = bool(STRUCT_RE.search(blob))
    if BAD_RE.search(title.lower()): arch = False; struct = False
    if not arch and not struct: return None
    # Avoid counting only general site furniture, generic blocks, or non-building mechanical objects.
    discipline = "architectural" if arch and not struct else ("structural" if struct and not arch else "architectural_structural")
    # Extract filename and size from page text.
    file_match = re.search(r"File:\s*([^\s]+)", text)
    filename = file_match.group(1) if file_match else download_url.rstrip("/").split("/")[-2]
    ext = Path(filename).suffix.lower()
    if ext not in {".dxf", ".dwg", ".pdf", ".svg", ".dwt", ".ifc", ".step", ".stp"}: return None
    return {
        "source": "Innerscene Free Parts Library",
        "category": category, "title": title, "description": description,
        "discipline": discipline, "source_item_url": item_url,
        "download_url": download_url, "filename": filename,
        "file_format": ext.lstrip("."), "rights_status": rights,
        "source_text_rights_note": "Item page must explicitly state Public domain (CC0); this script skips other statuses.",
    }

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--max-files", type=int, default=200)
    args = ap.parse_args()
    ROOT.mkdir(parents=True, exist_ok=True)
    done = set()
    if MANIFEST.exists():
        for line in MANIFEST.read_text(encoding="utf-8").splitlines():
            try:
                row=json.loads(line)
                if row.get("sha256") and Path(row.get("local_path","")).is_file(): done.add(row["source_item_url"])
            except Exception: pass

    candidates=[]
    seen=set()
    for category,path in CATEGORIES:
        for cat,url in parse_listing(category,path):
            if url not in seen:
                seen.add(url); candidates.append((cat,url))
    print(f"CATALOGUE_ITEM_URLS_DISCOVERED={len(candidates)}", flush=True)

    acquired=0; failures=[]
    with MANIFEST.open("a",encoding="utf-8") as mf:
        for category,url in candidates:
            if url in done: continue
            if acquired >= args.max_files: break
            try:
                item=inspect_item(category,url)
                if not item or item["rights_status"] != "CC0":
                    continue
                response=get(item["download_url"])
                data=response.content
                if not data: raise ValueError("empty file")
                if len(data)>100*1024*1024: raise ValueError(f"file exceeds 100MB: {len(data)}")
                digest=hashlib.sha256(data).hexdigest()
                safe=re.sub(r"[^A-Za-z0-9._-]+","_",item["filename"])
                out=ROOT/item["discipline"]/safe
                out.parent.mkdir(parents=True,exist_ok=True)
                if out.exists() and hashlib.sha256(out.read_bytes()).hexdigest()!=digest:
                    out=out.with_name(f"{out.stem}_{digest[:8]}{out.suffix}")
                out.write_bytes(data)
                row={**item,"local_path":out.as_posix(),"bytes":len(data),"sha256":digest,
                     "status":"downloaded_verified","downloaded_at":datetime.now(timezone.utc).isoformat(),
                     "validation":{"http_ok":True,"nonempty":True,"sha256_recorded":True,"item_page_cc0_verified":True}}
                mf.write(json.dumps(row,ensure_ascii=False)+"\n"); mf.flush()
                acquired+=1
                print(f"ACQUIRED {item['discipline']} {item['title']} {len(data)} bytes {digest}",flush=True)
            except Exception as exc:
                failures.append({"url":url,"error":str(exc)})
                mf.write(json.dumps({"source_item_url":url,"category":category,"status":"download_failed","error":str(exc)})+"\n")
                mf.flush()
                print(f"FAILED {url}: {exc}",file=sys.stderr,flush=True)
    print(json.dumps({"new_files":acquired,"previously_verified":len(done),"discovered_items":len(candidates),"failures":len(failures),"manifest":str(MANIFEST)},indent=2))
    return 1 if failures else 0

if __name__=="__main__":
    raise SystemExit(main())

# Acquisition run trigger: source category crawl and resumable verified file ingestion.
