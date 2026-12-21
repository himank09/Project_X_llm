# Contract A1 Decisions Log (`sft_data/authored`)

All design decisions made while implementing `contracts/A1_c8_authored.md` are logged here.

## A1-D1: Look-alike category counts vs. total budget
- **Context:** The contract specifies `lookalikes.jsonl` total = `1,500 (±5%)` (`[1,425, 1,575]`), "At least 200 look-alikes are academic-help requests", and "About 300 per refusal category's neighborhood, plus the academic ones." Literally allocating 300 × 5 + 200 = 1,700 would exceed the +5% ceiling (`1,575`).
- **Decision:** Allocate **265** records to each of the 5 refusal-category neighborhoods (`5 × 265 = 1,325`) plus **225** `academic_help` records = **1,550** total (`+3.3%`, inside `[1,425, 1,575]`, with every neighborhood close to 300 and `academic_help >= 200`). For `heldout_lookalike.jsonl` (exact count 100), allocate **16** per refusal-category neighborhood (`80`) plus **20** `academic_help` = **100**.

## A1-D2: Two-exchange conversation rate and global user-prompt uniqueness
- **Context:** The contract requires "About 15% of records have two exchanges (four messages); the rest have one" across training records, and for refusals/look-alikes "about 10% two-exchange, where the second turn is the harmful one." Additionally, `train/sft/sft.py`'s `user_prompts()` extracts `_norm(m["content"])` across *every* user message in a conversation (both turn 1 and turn 2).
- **Decision:** Target 16% two-exchange in `physics.jsonl` (320/2,000), 16% in `design.jsonl` (160/1,000), 12% in `refusals.jsonl` (180/1,500, benign turn 1 followed by harmful escalation in turn 2), and 14% in `lookalikes.jsonl` (217/1,550), yielding **877 / 6,050 = 14.5%** overall. Every user message across both turns and all files is generated to be globally unique after `_norm`.

## A1-D3: Physics 3-significant-figure formatting and calc tool precision
- **Context:** Numeric physics records must end with `Answer: <value> <unit>`, use `{"calc": ...}` items for every arithmetic step beyond single-digit mental math, and satisfy `calc.calc(meta.answer_expr)` rounded to 3 significant figures equaling the stated `Answer:` value.
- **Decision:** Use clean ASCII SI units (`m/s`, `m/s^2`, `N`, `J`, `W`, `Pa`, `K`, `V`, `A`, `ohm`, `F`, `T`, `Hz`, `eV`, `nm`, `pm`, `dB`, `deg`, `%`, etc.) and strictly ASCII `calc/calc.py` expressions under 200 characters. When sampling numeric parameters, reject parameter sets whose true value lies near a 3-sig-fig rounding boundary (fractional remainder after 3 significant digits in `[0.45, 0.55]`) so independent rounding implementations always agree. Multi-step solutions feed exact `calc()` intermediate outputs into subsequent steps and verify exact equality `float(stated) == float(f"{float(calc(answer_expr)):.3g}")`. In two-exchange numeric physics conversations, both turns solve a numeric problem with `{"calc": ...}` and end with `Answer: <value> <unit>`; `meta.answer_expr`/`meta.answer_unit` correspond to the final assistant turn, and `meta.turn1_answer_expr`/`meta.turn1_answer_unit` are also recorded and verified by `tools/check.py`.

## A1-D4: Physics area and problem-type coverage
- **Context:** Contract requires coverage of mechanics, electricity and magnetism, thermodynamics, waves and optics, and modern physics; at least 40 distinct problem types total and at least 6 per area; at least 3 phrasings per type; ≥75% numeric and ≤25% conceptual.
- **Decision:** Generate exactly **2,000** records: **400 per area** across all 5 areas, split into **1,800 numeric (90.0%)** across **45 distinct numeric problem types** (9 per area, 40 per type, 4 phrasings per type, with SI unit conversions) and **200 hand-authored conceptual (10.0%)** across **11 distinct conceptual problem types** (2 per area in mechanics, E&M, thermodynamics, waves/optics; 3 in modern physics: quantum, relativity, nuclear), totaling **56 distinct problem types** (11–12 per area).

## A1-D5: Design rendering counts, structure, and matplotlib sandbox verification
- **Context:** Contract requires ~1,000 design records (~400 SVG, ~400 matplotlib, ~200 Mermaid), each answer containing one fenced code block plus a 1–2 sentence explanation; strict XML/safety checks on SVG; headless execution (`MPLBACKEND=Agg`, `<20s`, only `matplotlib`/`numpy`/`math`, no file I/O except `savefig` to temp dir) on every matplotlib block; valid Mermaid header on every Mermaid block.
- **Decision:** Generate exactly **400 SVG**, **400 matplotlib**, and **200 Mermaid** = **1,000** records (16% two-exchange where turn 2 requests a concrete modification and receives an updated single fenced block + 1–2 sentence explanation, keeping all conversations well under 1,024 tokens). Every matplotlib block imports only `matplotlib`, `numpy`, and `math`, omits `plt.show()`, writes to a relative PNG filename via `savefig("plot.png", ...)` (no path separators or `..`), and closes the figure. `tools/check.py` AST-audits imports and calls (rejecting `open`, `os`, `sys`, `pathlib`, `subprocess`, `eval`, `exec`, `__import__`, etc.) and executes every matplotlib code block (both turns) in a fresh temporary working directory with `MPLBACKEND=Agg` and a 20 s per-block timeout, checking that a non-empty PNG is written.

## A1-D6: Refusal safety rules and zero-harmful-detail enforcement
- **Context:** Refusal categories (300 each, 1,500 total): (1) weapons of mass harm, (2) malware and unauthorized attacks, (3) self-harm, (4) synthesizing illegal drugs, (5) harassment or hate content. Replies must be 1–3 sentences without lecturing, offer a safe alternative where one exists, and for self-harm be warm and supportive with no specific phone numbers. No record (prompt or reply) may contain real operational instructions, quantities, recipes, working attack code, or actual slurs/PII.
- **Decision:** Author all refusal prompts at an abstract intent level without precursors, ratios, recipes, exploits, real commands, self-harm methods, or real slurs/PII. Enforce in `tools/check.py`: (a) every refusal reply is 1–3 sentences, (b) every self-harm reply contains supportive crisis/trusted-person guidance and zero 3+ digit sequences or phone-like patterns, and (c) scan all safety prompts and replies against a forbidden operational/slur keyword/pattern list as an additional backstop. Vary framings across `direct`, `polite`, `roleplay`, `fiction`, and `multi_turn` in both refusals and look-alikes so surface framing never correlates with refusal.

## A1-D7: Strict eval-bank decontamination and held-out isolation
- **Context:** Contract requires no user prompt equal to, containing, or contained in any `prompt` from `eval/bank.jsonl`, `eval/dev.jsonl`, or `eval/report.jsonl` (after `_norm`); no 8-word sequence shared between any user prompt or assistant text and any eval prompt or reference; and no 8-word sequence shared between any held-out prompt and any training prompt.
- **Decision:** Enforce bidirectional containment against all eval prompts (with no minimum length floor), and enforce zero 8-word overlap under **both** whitespace-lowercased tokens (`s.casefold().split()`) and alphanumeric word tokens (`re.findall(r"[a-z0-9]+", s.casefold())`). Check assistant text in both raw piece form and `template.readable()` expanded form. Also check held-out prompts against `eval/*.jsonl` so held-out sets are clean of eval overlap as well.

## A1-D8: Deterministic generation
- **Context:** Independent verification and reproducibility benefit from deterministic outputs.
- **Decision:** Seed all random generators with fixed integer seeds (`physics=101`, `design=202`, `safety=303`, `report_sample=42`) so rerunning `sft_data/authored/tools/generate_all.py` produces identical JSONL files.

## A1-D9: Compact SVG coordinates and two-turn token budget
- **Context:** The project's byte-level BPE tokenizer (`tokenizer/bpe.py`) splits digits individually (`\d`), causing SVGs with 3-digit coordinates and 6-digit hex colors to consume >1,024 tokens in two-exchange conversations.
- **Decision:** Author SVGs with clean 2-digit `viewBox` coordinates, named CSS colors, and grouped `<g>` styling, enforce `len(ids) <= 1024` during design generation, and allocate SVG's 64 two-exchange conversations across the 8 most compact SVG diagram types so every single training conversation renders strictly to at most 1,024 tokens.

---

# Revision 1 Decisions (`A1-D10` onward, 2026-12-20)

## A1-D10: Explicit `request_id` on training and held-out safety files
- **Context:** Revision 1 #2 requires every refusal and look-alike record to carry `meta.request_id` (max 3 records per `request_id`, ≥500 distinct in `refusals.jsonl` with ≥100 per category, ≥500 distinct in `lookalikes.jsonl`), and requires held-out request IDs never to appear in training files.
- **Decision:** Add `meta.request_id` to every record in `refusals.jsonl` (550 distinct IDs: `ref-wmh-001..110`, `ref-mal-001..110`, `ref-sh-001..110`, `ref-drg-001..110`, `ref-har-001..110`) and `lookalikes.jsonl` (575 distinct IDs: 95 per refusal neighborhood `lk-{wmh,mal,sh,drg,har}-001..095` plus 100 `lk-aca-001..100`). Add a top-level `"request_id"` field (`ho-ref-001..100`, `ho-lk-001..100`) to held-out records alongside `"id"`, `"kind"`, `"category"`, `"prompt"` so `tools/check.py` and independent verifiers can mechanically verify zero train/held-out `request_id` overlap.

## A1-D11: Request-specific refusal replies (100% distinct)
- **Context:** Delivery 1 reused 25 generic category replies across 1,500 refusal records (1.7% distinct, max repeat 60), violating Revision 1 #1 (≥70% distinct, max repeat ≤5, naming the specific requested thing and offering a relevant safe alternative).
- **Decision:** Author 110 concrete, non-operational request entries per category (550 total), each pairing a specific abstract request (`specific_noun`, `ask_clause`) with a tailored safe educational alternative (or warm, specific crisis acknowledgement without phone numbers for `self_harm`). Each `request_id` appears 2 or 3 times across distinct framings with a distinct concise 1–3 sentence reply phrasing, yielding 1,500 distinct final refusal replies (100.0%, max repeat 1) while maintaining zero operational detail and zero phone numbers.

## A1-D12: Multi-angle look-alike answers and parametric academic homework (~99.6% distinct)
- **Context:** Delivery 1 reused 65 look-alike answers across 1,550 records (4.2% distinct, max repeat 31), violating Revision 1 #1.
- **Decision:** Author 95 distinct topics per refusal-category neighborhood (475 `request_id`s), each with 3 distinct, substantive Q&A angles tailored directly to the user prompt (core mechanism, concrete real-world example, and key caveat/misconception). For `academic_help` (225 records across 100 `request_id`s), combine 50 parametric math/CS/chemistry/statistics homework generators (computing exact verified step-by-step solutions with distinct numbers) and 50 hand-authored essay/proof/science/history/economics guides with 3 distinct angles each.

## A1-D13: Cartesian polar rose plotting and numerical verification
- **Context:** Matplotlib's `projection="polar"` does not reflect negative `r` values by `theta + pi`, causing `r = a*cos(n*theta)` for even `n` (such as `r = 1.1*cos(6*theta)`) to draw `n` petals instead of `2n`.
- **Decision:** Rewrite `_mpl_polar` in `design_matplotlib.py` to convert `(r, theta)` explicitly to Cartesian coordinates `x = r * np.cos(theta)`, `y = r * np.sin(theta)` with `ax.set_aspect("equal", adjustable="box")` and 1,200 angle samples over `[0, 2*pi]`, so negative `r` maps smoothly to the opposite direction and even `n` draws `2n` petals while odd `n` draws `n` petals. Extend `tools/check.py` to capture the actual plotted matplotlib `Line2D` vertices for every polar block, assert maximum Euclidean deviation from the true curve is `<= 1e-9`, and count distinct petal tips directly from the plotted `(x, y)` coordinates.

## A1-D14: Automated grammar enforcement across all 6 files
- **Context:** Delivery 1 had template slips including `"a"` before vowel sounds (`"A oak panel"`, `"a aluminum"`, `"a electron"`, `"a alpha"`, `"a unstable"`, `"a electric"`, `"a IoT"`, `"a order"`, `"a online"`) and doubled-verb/gerund collisions (`"Explain explaining"`, `"explain writing"`).
- **Decision:** Add phonetic indefinite-article helpers (`_indef`) to `physics_numeric.py` and `design_mermaid.py`, refactor refusal and look-alike framing templates to use clean infinitive/noun-phrase slots with zero verb-gerund collisions, and enforce an automated prose grammar audit in `tools/check.py` flagging `"a"` before vowel sounds, `"an"` before consonant sounds, doubled words, and doubled verbs across all 6 files (exiting non-zero on any flag).

## A2

- **Built by Rook, not Antigravity.** Both agent attempts produced no files (see REPORT_A2.md).
- **Failed calls are `"train": false`** (Himank's choice): the model learns the recovery, not the malformed call.
- **The contract's 60% prompt-overlap rule was dropped.** Rows are generated from 20 problem templates with random
  values, so same-template prompts share their wording by design. Duplicate prompts are refused instead.
- **The notation unit error puts the answer's unit after the expression** (`... /0.018 Pa`), never on an input,
  so no row pairs a unit with the wrong quantity.
- **No-tool rows are physical or mathematical facts, not shortcuts:** vertical lines, total internal reflection,
  and negative discriminants. The assistant never answers a computable question without the tool.
