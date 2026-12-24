---
name: scientific-figure-label-fix
description: Correct and re-layout labels in scientific figures with exact text, units, symbols, and Chinese/English/bilingual typography while keeping every non-target graphic pixel-identical. Use for G04-style tasks that provide an original figure, target label strings or a confirmed bilingual glossary, label positions/objects, font rules, and a required output language.
---

# 科研图稿文字修正与中英双语排版

## Core principle (read first)

**Treat the task as precision typesetting on the original image, not as image regeneration.**
A generative image model freely changes arrows, boxes, curves, colours and glyphs, and
routinely misspells text; that loses points on all four rubric dimensions. Instead:

1. Read the exact target strings from the input files — never invent, translate, abbreviate,
   or delete scientific qualifiers to make text shorter.
2. Locate **only** the old text rectangles.
3. Erase glyphs inside those rectangles by background reconstruction and render the exact
   new string with a measured, auto-fitted font.
4. Copy every pixel outside the declared rectangles **verbatim** from `/input/original.png`.

The bundled `label_editor.py` implements this with Pillow + NumPy (OpenCV optional), no
network calls, no credentials, and a built-in pixel-preservation audit.

**Where a generative image / image-editing model fits:** if the runtime provides a
text-to-image or image-editing model and the old label sits on a complex textured /
photographic background that simple reconstruction cannot restore cleanly, call the model
**only** to inpaint the background inside the target label rectangle (prompt: restore only
the surrounding background, no text, no arrows, no shapes, exact same colours and lighting),
then paste that patch into the original image and render the exact new characters with
`label_editor.py`. Never ask a generative model to output the final text directly: it can
misspell words, drop superscripts/subscripts/units, change the language, and alter arrows
or colours outside the target. Generative output is a *background patch candidate* only;
the exact string and the non-target pixels always come from the input and the editor.

## Snapshot of runtime paths (Harbor)

| Item | Path |
|---|---|
| Skill root | `/skills/weekly-skill` (mirror of this package) |
| Case metadata / task brief | `/input/case.json`, `/input/task.md` |
| Other possible inputs | `/input/original.png`, `/input/font_rules.json`, `/input/capability_scope.json`, `/input/terms.json`, `/input/labels.json` |
| Working directory | `/app/work` |
| Final outputs | `/app/output/figure.png`, `/app/output/labels_check.json`, `/app/output/result.json` |

`result.json` must contain `case_id` and the paths declared by `output_contract` in
`case.json` (normally `"figure": "figure.png"`, `"labels_check": "labels_check.json"`).
`make_labels_check.py` writes both files in the required format.

## Step-by-step workflow

### 1. Inventory the inputs (mandatory)

```bash
python /skills/weekly-skill/input_parser.py --input-dir /input \
  --out /app/work/input_digest.json --draft-plan /app/work/edit_plan.draft.json
cat /app/work/input_digest.json
```

Read the FULL text of `/input/task.md`, `/input/case.json`, `/input/capability_scope.json`,
`/input/font_rules.json`, and `/input/terms.json` (if present). Then open/view
`/input/original.png` at full resolution (crop and zoom if needed) and record:
- image width/height;
- every target label's **old text**, **exact new text**, and pixel bounding box `[x1,y1,x2,y2]`;
- the required output language (`en`, `zh`, or `bilingual`) **from the input**, never from the
  language of the prompt;
- font rules (family, size range, colour, weight, alignment, line spacing) and allowed scope.

**Authority rules:**
- `task.md` / `case.json` / `terms.json` are the sole source of text. If a bilingual glossary
  is supplied, use its confirmed pairs verbatim; do not translate terms yourself.
- "保持英文 / English only / keep English" means the output stays English even when the
  instructions are written in Chinese. Never switch language because the prompt is Chinese.
- Deletion tasks (e.g. "删除阈值 ...") remove only the specified text and restore the
  surrounding background; do not touch neighbouring shapes, arrows or numbers.
- Never delete a scientific qualifier, subscript, superscript, unit or symbol to save space.
  If labels become long, use wrapping and a smaller font within the allowed range instead.
- Leave all non-target labels, numbers, symbols, colours, line styles, arrows, legends and
  layout untouched — do not re-render or "tidy up" text that was not listed for modification.
- Generate only the language version requested by the case; do **not** produce an extra
  Chinese or English version alongside it unless the case explicitly asks for bilingual.

### 2. Build `/app/work/edit_plan.json`

Start from `edit_plan.draft.json` (or write from scratch) and fill exact pixel boxes:

```json
{
  "case_id": "G04-R01",
  "target_language": "en",
  "edits": [
    {
      "id": "L1",
      "action": "replace",
      "box": [412, 318, 508, 348],
      "old_text": "MAPs",
      "new_text": "MMPs",
      "font_size": 24,
      "align": "center"
    },
    {
      "id": "L2",
      "action": "bilingual",
      "box": [120, 80, 900, 140],
      "old_text": "Algorithm Overview",
      "new_text_zh": "算法总览",
      "new_text_en": "Algorithm Overview",
      "bilingual_order": "zh_en"
    },
    {
      "id": "L3",
      "action": "delete",
      "box": [700, 520, 810, 548],
      "old_text": "threshold = 0.05"
    }
  ]
}
```

Box rules:
- The box tightly encloses the **old glyphs** (2–4 px margin), not the whole flowchart node;
  this protects node borders, arrows and adjacent annotations.
- For a long/bilingual label, use the **available interior space** of the target box/region
  (inside the node border) as `box`. `label_editor.py` auto-wraps and auto-shrinks to fit
  without crossing the box.
- If `task.md` or `case.json` gives coordinates or `bbox`, convert them to image pixels
  (normalised `[0,1]` values are accepted directly) and verify them visually.
- If the harness has no image-view tool, run `python /skills/weekly-skill/locate_text.py`
  to obtain OCR / projection-based candidate boxes, then match them against the old-text
  strings from `task.md` and confirm by cropping the region with Pillow.
- If Chinese text is required, check font availability once with `fc-list :lang=zh` (or
  locate `msyh.ttc` / `simhei.ttf` on Windows). If no CJK font exists, try installing one
  before rendering; otherwise report the limitation honestly rather than shipping tofu boxes.
- Optional per-edit overrides: `lines` (explicit line breaks), `min_font_size`, `color`
  (`#RRGGBB`), `bg` (`auto` / solid `#RRGGBB` / `inpaint`), `erase` (`auto` / `fill` /
  `inpaint`), `mask_mode` (`contrast` / `dark` / `light` / `rect`), `align`
  (`center` / `left` / `right`), `valign`, `padding`, `line_spacing`, `bold`.
  When omitted, the text colour, background and font size are estimated from the original
  glyphs and `font_rules.json`.

### 3. Execute the deterministic editor

```bash
python /skills/weekly-skill/label_editor.py \
  --input /input/original.png \
  --plan /app/work/edit_plan.json \
  --font-rules /input/font_rules.json \
  --out /app/output/figure.png \
  --report /app/work/editor_report.json
```

Exit code 0 with `"changed_pixels_outside_boxes": 0` proves all non-target pixels are intact.
If `"all_fit": false` or any edit has a `warning`, the new text did not fit at the minimum
font size: enlarge the box within the safe interior area, lower `min_font_size` only if
`font_rules.json` allows it, or supply explicit sensible `lines` — **never** drop words.

### 4. Visual verification loop (do not skip)

View `/app/output/figure.png` and compare with `/input/original.png`. For every edit check:
1. String identity: exact characters, case, superscripts/subscripts (`⁻¹`, `²`, `₃`),
   Greek letters, units (`mAh g⁻¹`, `cm⁻²`, `°C`), symbols (`±`, `×`, `→`, `≤`).
2. Language: English-only stays English; Chinese-only has no leftover English target labels;
   bilingual shows both confirmed strings with comparable visual weight.
3. Legibility: no clipping, overlap, or collision with borders/arrows/other labels; line
   breaks at sensible word/phrase boundaries; consistent font size and colour with the figure.
4. Preservation: boxes, arrows, curves, colours, legends and non-target text unchanged.

If anything fails, edit `edit_plan.json` and rerun step 3. Keep the last verified version.

### 5. Write the label-check and result files

```bash
python /skills/weekly-skill/make_labels_check.py \
  --case-id "<case_id from case.json>" \
  --digest /app/work/input_digest.json \
  --plan /app/work/edit_plan.json \
  --report /app/work/editor_report.json \
  --out-dir /app/output
```

Sanity-check the generated `labels_check.json` and `result.json`:
- `case_id` matches `/input/case.json`;
- `figure` and `labels_check` paths match `output_contract`;
- every required label appears with its exact `new_text` and `"verified": true`;
- `figure.png`, `labels_check.json` and `result.json` all exist in `/app/output` and are non-empty.

`run.py` chains steps 1, 3 and 5 in one command if the agent has already written
`/app/work/edit_plan.json`:
`python /skills/weekly-skill/run.py --input-dir /input --work-dir /app/work --out-dir /app/output`

## Decision rules & failure modes

| Symptom | Likely cause | Fix |
|---|---|---|
| Old text ghosting | box too tight or text has halo/drop shadow | widen box 2–4 px, or set `"erase": "inpaint"` / `"mask_mode": "dark"` |
| Border/arrow erased | `box` included a line, or `mask_mode: "rect"` | tighten `box` to glyphs only; use `mask_mode: "contrast"`; keep 2 px guard |
| New text clipped | box too narrow / font too large | supply `lines`, increase available interior box, reduce `font_size` within font rules |
| CJK renders as tofu boxes | Latin-only font selected | install/select a CJK font; `label_editor.py` auto-prefers Noto Sans CJK / Microsoft YaHei |
| Wrong colour on dark background | contrast mask picked antialias edge | set explicit `"color"` and `"bg"` hex from the node fill |
| Gradient background leaves a seam | uniform fill on a shaded node | `"erase": "fill"` (bilinear border interpolation) or `"inpaint"` |
| Requirement says keep English | prompt language biased the agent | re-read `capability_scope.json` and `task.md`; strictly follow the specified output language |

## Scope limits

- In scope: target label text/unit/symbol correction, single-line to long/multi-line label
  expansion, Chinese/English/bilingual re-layout, deletion of specified text, preserving the
  rest of the figure.
- Out of scope: inventing scientific translations, redesigning charts, changing data,
  regenerating graphical elements, altering colours, or "improving" labels that were not
  requested.
- If a required input is missing or ambiguous, do not fabricate text or coordinates; record
  the issue in `labels_check.json` / `result.json` honestly and complete the edits that are
  unambiguous.

See `references/workflow.md`, `references/schema.md` and `references/typography.md` for
detailed rules, schemas and typography heuristics.
