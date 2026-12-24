# Scientific typography heuristics

## Units and symbols (preserve verbatim)

- Superscripts / subscripts: `mAh g⁻¹`, `cm⁻²`, `mol L⁻¹`, `H₂O`, `CO₂`, `λₘₐₓ`, `T_g`.
- Operators and Greek letters: `±`, `×`, `÷`, `≤`, `≥`, `≠`, `≈`, `→`, `⇄`, `α`, `β`, `γ`, `Δ`,
  `μ`, `σ`, `θ`, `π`, `°`, `‰`.
- Spacing convention: thin/normal space between number and unit (`5 MPa`, `300 K`), no space
  for `%` and `°C` unless the input specifies one. Follow the input string exactly.
- Never convert units or reformulate numbers unless the input explicitly provides the
  replacement string.

## Wrapping rules

- English: break on whitespace/hyphens; keep `number + unit` and chemical formulas together
  where possible; avoid orphan single letters. `label_editor.py` wraps word-wise first.
- Chinese: break between characters, avoid starting a line with `，。；：、）】` and avoid
  ending a line with `（【`; keep ASCII/unit tokens intact.
- Bilingual: default Chinese line(s) above English line(s), equal horizontal alignment,
  line spacing ~1.08–1.20; when vertical space is tight, reduce both lines together so the
  two languages remain visually balanced.

## Font selection fallback order

1. `font_rules.json` `font_path` / `font_family` / `zh_font` / `en_font` if present.
2. CJK text: Noto Sans CJK → Microsoft YaHei → SimHei → WenQuanYi → Droid Sans Fallback.
3. Latin text: DejaVu Sans / Liberation Sans → Arial / Segoe UI / Calibri.
4. Any system `.ttf`/`.otf`/`.ttc` discovered under `/usr/share/fonts`, `C:/Windows/Fonts`,
   `~/.fonts`, `~/.local/share/fonts`.

If a CJK font is unavailable in the runtime, the renderer cannot produce Chinese glyphs;
report this honestly rather than silently substituting tofu boxes. Prefer installing or
mounting a CJK font if package management is available.

## Size and contrast

- Match neighbouring label sizes; typical flowchart node text is 16–28 px at 1600–2400 px
  image width, while titles are 1.2–1.6× body text.
- Text colour is estimated from the most contrasting 20% of pixels inside the old glyph mask,
  which handles dark-on-light, light-on-dark and coloured labels.
- Keep at least 2 px padding between glyphs and node borders; 4–6 px for bilingual blocks.
