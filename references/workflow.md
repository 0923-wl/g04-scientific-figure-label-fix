# Detailed SOP and judgment rules

## 0. Four scoring dimensions → concrete controls

| Rubric dimension | Failure mode | Control in this Skill |
|---|---|---|
| Text, numbers, units and symbols accurate | OCR/generative hallucination, lost superscripts, dropped qualifiers | Exact strings copied from input; deterministic PIL rendering; Unicode preserved; `labels_check.json` cross-check |
| Language version compliant | Chinese prompt triggers unauthorised translation of an English figure | `target_language` taken from `task.md` / `capability_scope.json`, never from prompt language; `terms.json` used verbatim |
| Layout clear and readable | crowding, clipping, overlap, unbalanced bilingual lines | Auto-wrap + auto-shrink within measured box; explicit `lines`; visual inspection loop |
| Non-target graphics unchanged | whole-image regeneration, over-wide erase masks | Only declared boxes modified; 2 px border guard; `changed_pixels_outside_boxes == 0` audit |

## 1. Reading the input

1. `case.json` → `case_id`, `title`, `output_contract`, `input_files`.
2. `capability_scope.json` → allowed operations, explicit target language, forbidden changes.
3. `font_rules.json` → font family, size bounds, colour, weight, line spacing, alignment.
4. `terms.json` → confirmed Chinese↔English glossary; use exact strings, including punctuation
   and units. Never translate a term not in the table.
5. `task.md` → target labels, replacement strings, deletion requests, positions/objects,
   language requirement. Read every line; do not skim.
6. `original.png` → inspect dimensions and zoom into every mentioned region.

Run `input_parser.py` to collect everything mechanically, then check that no line of `task.md`
was missed.

## 2. Choosing the exact box

- **Tight glyph box** for short in-place replacements (`MAPs` → `MMPs`): enclose just the
  old letters plus 2–3 px margin. This preserves the surrounding node fill, border and arrows.
- **Interior box** for expansion or bilingual labels: take the full usable interior of the
  target node/card, inset by the border thickness + 3–5 px. The old text is erased inside
  that region (using contrast mask, so borders remain protected by the 2 px guard), and the
  new text is laid out inside the same region.
- **Deletion**: tight box around the text to remove. If the text sits on a uniform fill,
  default `erase: auto` restores the median border colour cleanly.
- When boxes are given in `task.md` as normalised `[0,1]`, pass them directly to `label_editor.py`;
  it detects and scales them automatically.

## 3. Background reconstruction strategy

- Uniform fill (most flowcharts, white/light-blue boxes): `erase: auto` → median border colour
  fill. Clean, no blur, no halo.
- Smooth gradient fills: `erase: fill` → bilinear interpolation of the four border medians.
- Textured/photographic or complex backgrounds: `erase: inpaint` → OpenCV Telea if available,
  otherwise pure-NumPy diffusion inpainting.
- If the old glyphs are anti-aliased or shadowed, set `mask_mode: dark` (dark text on light
  fill) or `light` (light text on dark fill), or widen the box slightly.
- Never use `mask_mode: rect` near borders or arrows.
- If a generative image / editing model is available and the background is photographic or
  strongly textured, use it **only** to generate a background-only patch for the target
  rectangle (no text, no arrows, preserve colours/lighting), composite that patch, then run
  `label_editor.py` with `bg` set or a prepared background to render exact characters.
  Never let the generative model write the final text or redraw surrounding graphics.

## 4. Typography and layout

- Prefer the font required by `font_rules.json`. Otherwise match the visual style of the
  figure: sans-serif for flowcharts/technical roadmaps, serif for classical plots; CJK font
  when any Chinese character is present.
- Match colour and weight to the original glyphs automatically, or override with `color` /
  `bold`.
- Start from `font_rules.json` `font_size`, or ~1.25× the measured old glyph height for short
  replacements. For new long/bilingual labels choose a size close to neighbouring labels.
- Size is reduced in 1 px steps until all wrapped lines fit both width and height; never go
  below `min_font_size`. If it still does not fit, report `fit: false` and adjust the box or
  explicit `lines` — do not shorten technical text.
- Bilingual default order is Chinese above English (`zh_en`), matching the glossary order;
  follow explicit `bilingual_order` in `font_rules.json` / `task.md` when provided.

## 5. Verification checklist (every edit, every case)

1. Exact rendered string equals the input string (character by character, including case,
   Greek letters, superscripts/subscripts, units and punctuation).
2. Language matches the required version; no extra language version was added.
3. No clipping, overlap, crowding, or cover-up of arrows/frames/other labels.
4. `editor_report.json`: `changed_pixels_outside_boxes == 0`, `all_fit == true`.
5. `labels_check.json`: all entries `verified == true`; `result.json` has `case_id` and the
   `output_contract` fields.

## 6. Honest reporting

Do not claim a check that was not run. If a font is missing, a box is ambiguous, or a label
cannot fit, say so in `labels_check.json` / `result.json` and in the final message. Never
fabricate scientific data, OCR confidence, or benchmark scores.
