#!/usr/bin/env python3
"""One-shot orchestrator for G04 (also usable as a static-replay entry point).

Usage:
    python run.py --input-dir /input --work-dir /app/work --out-dir /app/output

If /app/work/edit_plan.json already exists (normally written by the agent after
visually inspecting /input/original.png), it is used directly.  Otherwise the
draft plan produced by input_parser.py is used as-is; the agent should always
review and refine it before the final run.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path


def run(cmd: list[str]) -> None:
    print("+", " ".join(cmd), flush=True)
    subprocess.run(cmd, check=True)


def main() -> int:
    here = Path(__file__).resolve().parent
    ap = argparse.ArgumentParser()
    ap.add_argument("--input-dir", default="/input")
    ap.add_argument("--work-dir", default="/app/work")
    ap.add_argument("--out-dir", default="/app/output")
    ap.add_argument("--plan", default="")
    args = ap.parse_args()

    work = Path(args.work_dir)
    out = Path(args.out_dir)
    work.mkdir(parents=True, exist_ok=True)
    out.mkdir(parents=True, exist_ok=True)

    run([sys.executable, str(here / "input_parser.py"),
         "--input-dir", args.input_dir,
         "--out", str(work / "input_digest.json"),
         "--draft-plan", str(work / "edit_plan.draft.json")])

    plan_path = Path(args.plan) if args.plan else (work / "edit_plan.json")
    if not plan_path.is_file():
        plan_path = work / "edit_plan.draft.json"
    digest = json.loads((work / "input_digest.json").read_text(encoding="utf-8"))
    case_id = digest.get("case_id") or ""
    font_rules = Path(args.input_dir) / "font_rules.json"
    original = Path(args.input_dir) / "original.png"
    if not original.is_file():
        print("ERROR: /input/original.png not found", file=sys.stderr)
        return 1
    figure = out / "figure.png"

    cmd = [sys.executable, str(here / "label_editor.py"),
           "--input", str(original), "--plan", str(plan_path),
           "--out", str(figure), "--report", str(work / "editor_report.json")]
    if font_rules.is_file():
        cmd += ["--font-rules", str(font_rules)]
    run(cmd)
    run([sys.executable, str(here / "make_labels_check.py"),
         "--case-id", str(case_id),
         "--digest", str(work / "input_digest.json"),
         "--plan", str(plan_path),
         "--report", str(work / "editor_report.json"),
         "--out-dir", str(out)])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
