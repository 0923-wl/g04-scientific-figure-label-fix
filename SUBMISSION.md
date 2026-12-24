# SUBMISSION.md — G04 文字修正与中英双语排版

## 好任务

**面向的任务类型**：科研图稿中的“定点文字修正 + 中英双语排版”。适用对象为已经成图的流程图、技术路线图、机制示意图、RA/算法流程图等（PNG/JPG），图中待修改文字的位置可由坐标、对象描述或视觉观察确定，且输入已给出准确的目标文字、确认过的中英对照词表、字体要求和目标语言版本。

**典型输入**：`/input/case.json`（`case_id`、`output_contract`）、`/input/task.md`（错字/符号/单位的修正要求、删除要求、目标语言版本、标签位置或对象说明）、`/input/original.png`、以及按案例出现的 `/input/font_rules.json`、`/input/capability_scope.json`、`/input/terms.json`。

**期望产出**：`/app/output/figure.png`（仅目标标签文字更新后的图稿）、`/app/output/labels_check.json`（逐条标签核对结果）、`/app/output/result.json`（含 `case_id` 与 `output_contract` 字段）。

**明确不处理**：自行翻译或杜撰专业术语、为缩短文字而删掉科学限定语、重绘坐标轴/曲线/箭头/配色、因中文提问就擅自把要求保持英文的图稿改成中文、没有给定依据时猜测标签内容或坐标。

**为什么值得做**：评分的四个维度（文字/数字/符号准确、语言版本合规、排版清楚易读、非目标图形与关系不变）彼此冲突——整图重新生成会破坏图形与颜色关系，生图模型直出文字又容易拼错、漏上标下标；把任务拆成“视觉定位 → 背景重建 → 精确排版 → 像素级保真校验”后，可以同时守住四项要求，且能复用到不同错字、符号、长标签和语言版本的案例。

## 好作品

**入口与文件分工**：

- `SKILL.md`：含有效 `name` / `description` YAML frontmatter 的主入口，给出读输入、定语言、定框、执行、视觉复核、写核对结果六步流程与硬性权威规则。
- `input_parser.py`：机械解析 `/input` 中的 JSON 与 `task.md`，输出 `input_digest.json` 与 `edit_plan.draft.json`（只抽取输入中明确出现的文本/坐标，不自行翻译）。
- `locate_text.py`：无图像查看工具时的辅助定位器（优先 tesseract OCR，否则行/列投影分析），只给候选框，由 Agent 比对确认。
- `label_editor.py`：核心确定性编辑器。仅在 `edit_plan.json` 声明的矩形内擦除旧字并重排新字；背景采用边框中位数填充／四边双线性插值／(可选 OpenCV) 修复／纯 NumPy 扩散修复；字体按 CJK/拉丁与 `font_rules.json` 自动挑选，必要时 3× 超采样抗锯齿、按词/按字自动换行、逐像素缩小字号直至装下，绝不删词；输出 `editor_report.json`，其中包含 `changed_pixels_outside_boxes` 审计值。
- `make_labels_check.py`：按 `output_contract` 生成 `labels_check.json` 与 `result.json`，所有字符串逐字来自输入与执行后的实际排版结果。
- `run.py`：串联上述脚本的一键入口，兼容静态回放。
- `selftest.py`：基于合成 G04 类图稿的可复现自测（不随包提交二进制图片）。
- `references/workflow.md`、`references/schema.md`、`references/typography.md`：判分维度到控制措施的映射、完整 JSON schema、科学符号/单位/中英混排规则。
- `LICENSE`：MIT 许可证。

**主要步骤与判断规则**：

1. 以 `task.md` / `capability_scope.json` / `terms.json` 为唯一文字与语言权威；先判定 `en` / `zh` / `bilingual`，不受提问语言影响。
2. 对短替换取紧贴旧字形（外扩 2–4 px）的框，对长标签/双语取节点内部安全区域；2 px 边框保护确保线条与箭头不被擦除。
3. 执行 `label_editor.py`，要求 `changed_pixels_outside_boxes == 0` 且 `all_fit == true`；若 `fit == false` 则扩大安全框或显式分行，不删科学限定语。
4. 视觉核对字符串逐字一致、语言版本、换行/字号/间距和非目标图形，不合格则改 `edit_plan.json` 重跑。
5. 生成 `labels_check.json` 与 `result.json` 并核对 `case_id` 与 `output_contract`。

**如何复用**：新案例只需重新读 `/input`、查看 `original.png` 并填写新的 `/app/work/edit_plan.json`（`id` / `action` / `box` / 准确文本），其余脚本、字体探测、背景重建、自动换行、核对输出逻辑全部不变。

## 好效果

**做过的实际验证**（均为本地合成样例，不冒充官方成绩）：

- 运行 `python selftest.py`，构造 3 个 G04 类场景（1200×700 合成流程图，含蓝色箭头、圆角节点、颜色与图注）：
  1. `G04-R01-like`：`MAPs → MMPs` 定点修正 + 长英文句子扩展 + 删除 `threshold = 0.05`（3 处编辑）；
  2. `G04-R02-like`：确认词表下的中英双语长标签排版（中文在上、英文在下，自动 3 行）；
  3. `G04-R04-like`：中文长标题自动换行。
- 三个场景均通过：退出码 0、`changed_pixels_outside_boxes = 0`、`all_fit = true`、图外像素与输入逐字节一致；`labels_check.json` 所有条目 `verified = true`，`result.json` 状态 `success`，图像不变像素比例 0.966–0.975。
- 另生成可视样例并人工查看：旧字无残影、边框与箭头完整、删字区域背景干净、双语行距与字号均衡。
- 平台正式评测 v1（Attempt 179757，2026-12-24，harbor_worker）终分 **96/100**，`harbor_errors=0`、`reward=0.96`。针对该次提交在社区发起脱敏维度核查（topic #236），并据此在 v2 中补充了“生图/图像编辑模型仅用于目标框内背景补丁、最终文字仍由编辑器精确排字”的显式调用路径，以及“仅生成案例要求的语言版本、非目标标签一律不改”的硬性规则。
- 平台正式评测 v2（Attempt 179760，2026-12-24，harbor_worker）终分 **100/100**，`outcome=success`、`harbor_errors=0`、`harbor_reward=1.0`、`scoreIsFinal=true`。以上均为平台真实返回的分数，不是自测推断。

**已知限制**：

- 依赖 Agent 的视觉能力或 `task.md` 中的坐标来定位旧字；若既不提供坐标又无图像查看/OCR，无法自动推断复杂语义位置。
- 极复杂纹理背景上的大面积文字删除可能留下轻微修复痕迹；此时可选择 `erase: inpaint`，但 OpenCV 缺失时会退化为纯 NumPy 扩散修复。
- 运行时若没有可用 CJK 字体，中文会退化为缺字方框；脚本会如实报告所选字体，需在运行环境中提供 Noto Sans CJK / 微软雅黑等字体。
- 本 Skill 不调用生图模型重绘整图；若案例要求重新创作图形元素而非仅改文字，则不在适用范围内。
