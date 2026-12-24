#!/usr/bin/env python3
"""Reproducible self-test on synthetic G04-like figures (no binary files shipped).

Run: python selftest.py
Creates temporary figures in a temp directory, applies label_editor.py, and checks
exact output files, box-fit, and pixel preservation outside edited boxes.
"""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

HERE = Path(__file__).resolve().parent


def font(size: int, bold: bool = False):
    for p in (["C:/Windows/Fonts/arialbd.ttf", "C:/Windows/Fonts/arial.ttf"]
              if bold else ["C:/Windows/Fonts/arial.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"]):
        if Path(p).is_file():
            return ImageFont.truetype(p, size)
    return ImageFont.load_default()


def make_flowchart(path: Path) -> dict:
    img = Image.new("RGB", (1200, 700), "white")
    d = ImageDraw.Draw(img)
    # arrows / connections that must remain untouched
    d.line([(300, 180), (420, 180)], fill="#2563EB", width=4)
    d.polygon([(420, 180), (408, 173), (408, 187)], fill="#2563EB")
    d.line([(760, 180), (880, 180)], fill="#2563EB", width=4)
    d.polygon([(880, 180), (868, 173), (868, 187)], fill="#2563EB")
    # rounded boxes
    for box in [(60, 120, 300, 240), (420, 120, 760, 240), (880, 120, 1140, 240),
                (220, 380, 980, 540)]:
        d.rounded_rectangle(box, radius=12, fill="#EAF2FF", outline="#1E40AF", width=3)
    d.text((120, 165), "MAPs", font=font(30), fill="#111827")
    d.text((465, 165), "Kinetic Analysis", font=font(26), fill="#111827")
    d.text((920, 165), "threshold = 0.05", font=font(22), fill="#B91C1C")
    d.text((280, 430), "Compute activation energy from MAPs", font=font(28), fill="#111827")
    d.text((80, 600), "Figure 1. Reaction pathway.", font=font(22), fill="#374151")
    img.save(path)
    return {
        "short_box": [115, 155, 245, 205],
        "long_box": [240, 400, 960, 515],
        "delete_box": [910, 150, 1120, 205],
    }


def run_case(name: str, tmp: Path, boxes: dict, edits: list[dict], expected: dict) -> dict:
    src = tmp / f"{name}_in.png"
    # regenerate source deterministically
    boxes = make_flowchart(src)
    for ed in edits:
        ed["box"] = boxes[ed["box_key"]]
        del ed["box_key"]
    plan = {"case_id": name, "target_language": expected["language"], "edits": edits}
    plan_path = tmp / f"{name}_plan.json"
    out_path = tmp / f"{name}_out.png"
    rep_path = tmp / f"{name}_rep.json"
    plan_path.write_text(json.dumps(plan, ensure_ascii=False, indent=2), encoding="utf-8")
    res = subprocess.run(
        [sys.executable, str(HERE / "label_editor.py"), "--input", str(src),
         "--plan", str(plan_path), "--out", str(out_path), "--report", str(rep_path)],
        capture_output=True, text=True)
    if res.returncode != 0:
        raise RuntimeError(f"{name}: editor failed rc={res.returncode}: {res.stderr}")
    rep = json.loads(rep_path.read_text(encoding="utf-8"))
    assert rep["changed_pixels_outside_boxes"] == 0, f"{name}: non-target pixels changed"
    assert rep["all_fit"], f"{name}: text did not fit: {rep['edits']}"
    # verify output pixel-preservation independently
    a0 = np.asarray(Image.open(src).convert("RGB"))
    a1 = np.asarray(Image.open(out_path).convert("RGB"))
    allowed = np.zeros(a0.shape[:2], dtype=bool)
    for ed in edits:
        x1, y1, x2, y2 = ed["box"]
        allowed[y1:y2, x1:x2] = True
    assert not np.any((a0 != a1).any(axis=2) & ~allowed), f"{name}: outside-box diff"
    # run labels_check/result generation
    digest = {"case_id": name, "target_language": expected["language"],
              "output_contract": {"figure": {"value": "figure.png"},
                                  "labels_check": {"value": "labels_check.json"}}}
    (tmp / "digest.json").write_text(json.dumps(digest), encoding="utf-8")
    out_dir = tmp / f"{name}_out"
    r2 = subprocess.run(
        [sys.executable, str(HERE / "make_labels_check.py"), "--case-id", name,
         "--digest", str(tmp / "digest.json"), "--plan", str(plan_path),
         "--report", str(rep_path), "--out-dir", str(out_dir)],
        capture_output=True, text=True)
    assert r2.returncode == 0, r2.stderr
    lc = json.loads((out_dir / "labels_check.json").read_text(encoding="utf-8"))
    rs = json.loads((out_dir / "result.json").read_text(encoding="utf-8"))
    assert lc["all_verified"] and rs["all_verified"] and rs["case_id"] == name
    for ed, item in zip(edits, lc["labels"]):
        assert item["verified"] and item["status"] == "pass"
        if ed["action"] == "delete":
            assert item["rendered_text"] == ""
    return {"case": name, "edits": len(edits), "unchanged_ratio": rep["unchanged_ratio"],
            "outside_box_diff": rep["changed_pixels_outside_boxes"],
            "result": rs["status"], "lines": [e["lines"] for e in rep["edits"]]}


def main() -> int:
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        boxes = make_flowchart(tmp / "base.png")
        results = []
        # G04-R01-like: short in-place symbol correction + long sentence fix + deletion
        results.append(run_case("G04-R01-like", tmp, boxes, [
            {"id": "L1", "action": "replace", "box_key": "short_box",
             "old_text": "MAPs", "new_text": "MMPs", "font_size": 30},
            {"id": "L2", "action": "replace", "box_key": "long_box",
             "old_text": "Compute activation energy from MAPs",
             "new_text": "Compute activation energy from matrix metalloproteinases (MMPs) using experimental kinetics",
             "font_size": 28},
            {"id": "L3", "action": "delete", "box_key": "delete_box",
             "old_text": "threshold = 0.05"},
        ], {"language": "en"}))
        # G04-R02-like: bilingual long title replacement
        results.append(run_case("G04-R02-like", tmp, boxes, [
            {"id": "L1", "action": "bilingual", "box_key": "long_box",
             "old_text": "Compute activation energy from MAPs",
             "new_text_zh": "基于实验动力学计算基质金属蛋白酶（MMPs）的活化能",
             "new_text_en": "Compute activation energy of matrix metalloproteinases (MMPs) from experimental kinetics",
             "font_size": 26},
        ], {"language": "bilingual"}))
        # G04-R04-like: long Chinese-only title
        results.append(run_case("G04-R04-like", tmp, boxes, [
            {"id": "L1", "action": "replace", "box_key": "long_box",
             "old_text": "Compute activation energy from MAPs",
             "new_text": "结合实验动力学数据与过渡态理论计算基质金属蛋白酶催化反应的活化能垒",
             "font_size": 28},
        ], {"language": "zh"}))
        print(json.dumps(results, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
