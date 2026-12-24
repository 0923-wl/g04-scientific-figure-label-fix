#!/usr/bin/env python3
"""Parse /input/* into a structured digest and a draft label edit plan.

The agent must always visually verify (and usually refine) the draft plan against
/input/original.png before executing label_editor.py.  This parser never guesses
scientific terminology or translates anything on its own: it only extracts text
and coordinates that are explicitly present in the input files.
"""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path
from typing import Any

ARROW_RE = re.compile(
    r"(?P<old>[A-Za-z0-9\u4e00-\u9fff][^\n，。；;,，→\=\"']{0,80}?)\s*"
    r"(?:→|->|=>|➜|⟶|改为|替换为|修正为|更正为|改成|换成|更新为|应改为|应为)\s*"
    r"(?P<new>[^\n，。；;,，→\=\"']{1,120})"
)
DELETE_RE = re.compile(r"(?:删除|去掉|移除|剔除)\s*[「『【\[\"']?([^\n，。；;\"'」』】\]]{1,100})")
BOX_RE = re.compile(
    r"(?:bbox|box|坐标|位置)\s*[:：=]?\s*"
    r"[\[\(（]\s*(-?\d+(?:\.\d+)?)\s*[,，\s]\s*(-?\d+(?:\.\d+)?)\s*[,，\s]\s*"
    r"(-?\d+(?:\.\d+)?)\s*[,，\s]\s*(-?\d+(?:\.\d+)?)\s*[\]\)）]"
)
CHINESE_RE = re.compile(r"[\u4e00-\u9fff]")


def load_json(path: Path) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8-sig"))
    except Exception:
        return None


def detect_language(text: str, scope: dict | None = None) -> str:
    blob = " ".join([text, json.dumps(scope or {}, ensure_ascii=False)]).lower()
    # Explicit scope / task statement wins over generic Chinese prompt wording
    for key in ("target_language", "output_language", "language", "lang"):
        if isinstance(scope, dict) and key in scope:
            v = str(scope[key]).lower()
            if "bilingual" in v or "双语" in v or "中英" in v:
                return "bilingual"
            if v in ("zh", "zh-cn", "chinese", "中文", "cn"):
                return "zh"
            if v in ("en", "english", "英文", "英语"):
                return "en"
    if any(k in blob for k in ("中英双语", "双语", "bilingual", "中英对照", "中文和英文", "中英文版本")):
        return "bilingual"
    if any(k in blob for k in ("保持英文", "仅英文", "英文版本", "english only", "keep english")):
        return "en"
    if any(k in blob for k in ("转为中文", "改成中文", "中文版", "翻译为中文", "chinese only")):
        return "zh"
    return "unknown"


def extract_replacements(text: str) -> list[dict]:
    out: list[dict] = []
    seen = set()
    for m in ARROW_RE.finditer(text):
        old = m.group("old").strip(" \t「」『』【】[]()（）\"'“”")
        new = m.group("new").strip(" \t「」『』【】[]()（）\"'“”")
        if not old or not new or old == new or len(old) > 90 or len(new) > 120:
            continue
        key = (old, new)
        if key not in seen:
            seen.add(key)
            out.append({"old_text": old, "new_text": new, "action": "replace"})
    for m in DELETE_RE.finditer(text):
        old = m.group(1).strip()
        if old and (old, "") not in seen:
            seen.add((old, ""))
            out.append({"old_text": old, "new_text": "", "action": "delete"})
    return out


def extract_boxes(text: str) -> list[list[float]]:
    return [[float(v) for v in m.groups()] for m in BOX_RE.finditer(text)]


def collect_edit_hints(obj: Any, path: str = "", out: list[dict] | None = None) -> list[dict]:
    """Recursively collect explicit label edit objects from JSON inputs."""
    if out is None:
        out = []
    if isinstance(obj, dict):
        if any(k in obj for k in ("old_text", "original_text", "source", "from")) and any(
                k in obj for k in ("new_text", "replacement", "target", "to")):
            old = obj.get("old_text") or obj.get("original_text") or obj.get("source") or obj.get("from")
            new = obj.get("new_text") or obj.get("replacement") or obj.get("target") or obj.get("to")
            item = {
                "id": obj.get("id") or obj.get("label_id"),
                "old_text": old,
                "new_text": new,
                "box": obj.get("box") or obj.get("bbox") or obj.get("rect") or obj.get("position"),
                "action": obj.get("action") or ("delete" if new in ("", None) else "replace"),
            }
            for extra in ("lines", "new_text_zh", "new_text_en", "font_size", "color", "align", "bg", "erase"):
                if extra in obj:
                    item[extra] = obj[extra]
            out.append(item)
        for k, v in obj.items():
            collect_edit_hints(v, f"{path}.{k}", out)
    elif isinstance(obj, list):
        for i, v in enumerate(obj):
            collect_edit_hints(v, f"{path}[{i}]", out)
    return out


def find_input(in_dir: Path, name: str) -> Path:
    direct = in_dir / name
    if direct.is_file():
        return direct
    for cand in sorted(in_dir.rglob(name)):
        if cand.is_file():
            return cand
    return direct


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--input-dir", default="/input")
    ap.add_argument("--out", default="/app/work/input_digest.json")
    ap.add_argument("--draft-plan", default="/app/work/edit_plan.draft.json")
    args = ap.parse_args()

    in_dir = Path(args.input_dir)
    case = load_json(find_input(in_dir, "case.json")) or {}
    scope = load_json(find_input(in_dir, "capability_scope.json")) or {}
    font_rules = load_json(find_input(in_dir, "font_rules.json")) or {}
    terms = load_json(find_input(in_dir, "terms.json")) or {}
    task_path = find_input(in_dir, "task.md")
    task_md = task_path.read_text(encoding="utf-8-sig") if task_path.is_file() else ""

    text_blob = task_md + "\n" + json.dumps(case.get("title", ""), ensure_ascii=False)
    language = detect_language(text_blob, scope)
    repl = extract_replacements(task_md)
    boxes = extract_boxes(task_md)
    hints = collect_edit_hints(case) + collect_edit_hints(scope)
    json_hints = collect_edit_hints(load_json(in_dir / "labels.json") or {})
    hints.extend(json_hints)

    digest = {
        "case_id": case.get("case_id"),
        "title": case.get("title"),
        "output_contract": case.get("output_contract"),
        "output_root": case.get("output_root", "/app/output"),
        "input_files": [f["path"] for f in case.get("input_files", [])],
        "target_language": language,
        "capability_scope": scope,
        "font_rules": font_rules,
        "terms": terms,
        "task_md": task_md,
        "replacements_from_task": repl,
        "boxes_from_task": boxes,
        "structural_edit_hints": hints,
    }
    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    Path(args.out).write_text(json.dumps(digest, ensure_ascii=False, indent=2), encoding="utf-8")

    draft_edits: list[dict] = []
    for i, h in enumerate(hints):
        ed = dict(h)
        ed.setdefault("id", f"L{i+1}")
        if ed.get("box") is None and i < len(boxes):
            ed["box"] = boxes[i]
        draft_edits.append(ed)
    for i, r in enumerate(repl):
        ed = dict(r)
        ed.setdefault("id", f"L{len(draft_edits)+1}")
        if len(draft_edits) < len(boxes):
            ed["box"] = boxes[len(draft_edits)]
        draft_edits.append(ed)
    draft = {
        "case_id": case.get("case_id"),
        "target_language": language,
        "edits": draft_edits,
        "_note": "DRAFT ONLY. Fill exact pixel boxes by visually inspecting /input/original.png before running label_editor.py.",
    }
    Path(args.draft_plan).write_text(json.dumps(draft, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({
        "case_id": case.get("case_id"),
        "target_language": language,
        "replacement_count": len(repl),
        "box_count": len(boxes),
        "hint_count": len(hints),
        "digest": args.out,
        "draft_plan": args.draft_plan,
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
