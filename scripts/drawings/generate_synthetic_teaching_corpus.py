#!/usr/bin/env python3
"""Run ASTER's parametric synthetic drawing-corpus generator.

The implementation is stored as a reproducible gzip/base64 source payload beside
this launcher. Decode and inspect it with:
  base64 -d generate_synthetic_teaching_corpus_source.py.gz.b64 | gzip -dc
"""
from __future__ import annotations
import base64
import gzip
from pathlib import Path

payload = Path(__file__).with_name("generate_synthetic_teaching_corpus_source.py.gz.b64")
if not payload.is_file():
    raise SystemExit(f"Missing generator source payload: {payload}")
try:
    source = gzip.decompress(base64.b64decode(payload.read_bytes(), validate=True))
except Exception as exc:
    raise SystemExit(f"Could not decode generator source payload: {exc}")
namespace = {"__name__": "__main__", "__file__": str(Path(__file__).resolve())}
exec(compile(source, str(payload), "exec"), namespace)
