#!/usr/bin/env python3
"""Optional helper: propose candidate text boxes in /input/original.png.

Uses tesseract OCR when available; otherwise falls back to connected-component /
row-projection analysis of high-contrast pixels.  Output is a list of candidate
boxes for the agent to review — never an automatic edit plan.
"""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import tempfile
from pathlib import Path

import numpy as np
from PIL import Image


def ocr_boxes(path: Path) -> list[dict] | None:
    exe = shutil.which("tesseract")
    if not exe:
        return None
    try:
        import pytesseract  # type: ignore
        data = pytesseract.image_to_data(Image.open(path), output_type=pytesseract.Output.DICT)
        out = []
        for i, txt in enumerate(data.get("text", [])):
            t = str(txt).strip()
            if not t or str(data.get("conf", ["-1"])[i]) in ("-1", "-2"):
                continue
            x, y, w, h = (int(data[k][i]) for k in ("left", "top", "width", "height"))
            if w > 2 and h > 2:
                out.append({"text": t, "box": [x, y, x + w, y + h]})
        return out
    except Exception:
        # Fall back to tesseract TSV CLI
        try:
            r = subprocess.run([exe, str(path), "stdout", "tsv"], capture_output=True, text=True)
            out = []
            for line in r.stdout.splitlines()[1:]:
                cols = line.split("\t")
                if len(cols) < 12 or not cols[11].strip():
                    continue
                x, y, w, h = (int(cols[6]), int(cols[7]), int(cols[8]), int(cols[9]))
                if w > 2 and h > 2:
                    out.append({"text": cols[11].strip(), "box": [x, y, x + w, y + h]})
            return out
        except Exception:
            return None


def projection_boxes(path: Path, min_h: int = 10, min_w: int = 8) -> list[dict]:
    img = Image.open(path).convert("RGB")
    a = np.asarray(img)
    lum = 0.299 * a[:, :, 0] + 0.587 * a[:, :, 1] + 0.114 * a[:, :, 2]
    # Ink = strong deviation from locally dominant light background
    ink = lum < 150
    row = ink.sum(axis=1)
    bands = []
    start = None
    for y, v in enumerate(row):
        if v >= 3 and start is None:
            start = y
        elif v < 3 and start is not None:
            if y - start >= min_h:
                bands.append((start, y))
            start = None
    if start is not None and len(row) - start >= min_h:
        bands.append((start, len(row)))
    out = []
    for y1, y2 in bands:
        seg = ink[y1:y2]
        col = seg.sum(axis=0)
        xstart = None
        for x, v in enumerate(col):
            if v >= 2 and xstart is None:
                xstart = x
            elif v < 2 and xstart is not None:
                if x - xstart >= min_w:
                    out.append({"text": "", "box": [xstart, y1, x, y2]})
                xstart = None
        if xstart is not None and len(col) - xstart >= min_w:
            out.append({"text": "", "box": [xstart, y1, len(col), y2]})
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--image", default="/input/original.png")
    ap.add_argument("--out", default="/app/work/candidate_boxes.json")
    args = ap.parse_args()
    boxes = ocr_boxes(Path(args.image))
    method = "tesseract" if boxes is not None else "projection"
    if boxes is None:
        boxes = projection_boxes(Path(args.image))
    payload = {"method": method, "count": len(boxes), "candidates": boxes}
    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    Path(args.out).write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({"method": method, "count": len(boxes), "out": args.out}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
