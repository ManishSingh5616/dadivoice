# -*- coding: utf-8 -*-
"""Regenerate frontend/demo.json from the real analyzer (so the demo is what the pipeline produces)."""
import json, os, sys
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [os.path.join(ROOT, "backend", "src"), os.path.join(ROOT, "backend", "tests")]
from analyzer import analyze          # noqa: E402
from sample_data import make_transcribe  # noqa: E402

r = analyze(make_transcribe())
r.update(recipeId="demo", title="Dadi's gajar halwa (sample)", status="READY", answers={}, frames={}, demo=True)
with open(os.path.join(ROOT, "frontend", "demo.json"), "w", encoding="utf-8") as f:
    json.dump(r, f, ensure_ascii=False, indent=1)
print("wrote frontend/demo.json:", r["stats"])
