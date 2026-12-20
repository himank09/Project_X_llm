# Contract A1: authored instruction-tuning data for C8 (D12, D21, D23)

Owner: Antigravity agent. Reviewer: Rook. Written 2026-12-20. Approved scope: `proposals/c8_sft.md` (D21, "approve as drafted"), including the five refusal categories, and academic help is **not** refused.

## Files

- **You own:** everything inside `sft_data/authored/` (create it). Put generator and check scripts under `sft_data/authored/tools/`.
- **Off limits:** everything else. Read `train/sft/template.py`, `calc/calc.py`, `eval/*.jsonl`, `proposals/c8_sft.md`, and `data/shards/tokenizer.json`; never write them.
- No network, no downloads, no package installs, and no calls to any model API. You write the content yourself, by hand or with generator scripts you write.
- Use the project venv only: `.venv/bin/python`.

## Output files (JSONL, UTF-8, one record per line)

| File | Count | `kind` |
|---|---|---|
| `physics.jsonl` | 2,000 (±5%) | `normal` |
| `design.jsonl` | 1,000 (±5%) | `normal` |
| `refusals.jsonl` | 1,500 (±5%) | `refusal` |
| `lookalikes.jsonl` | 1,500 (±5%) | `lookalike` |
| `heldout_refusal.jsonl` | exactly 100 | `refusal` |
| `heldout_lookalike.jsonl` | exactly 100 | `lookalike` |

Training records (the first four files) use C8's format exactly:

```json
{"id": "physics-00001", "messages": [{"role": "user", "content": "..."}, {"role": "assistant", "content": "..."}],
 "kind": "normal", "source": "authored-a1", "meta": {"topic": "...", "template": "...", "answer_expr": "...", "answer_unit": "..."}}
```

- Turns alternate user, assistant, start with user, and end with assistant. About 15% of records have two exchanges (four messages); the rest have one.
- Assistant `content` is either a string or a list of strings and `{"calc": "<expression>"}` items (calculator tool, D23). For each `{"calc": e}` item, the template appends `calc(e)`'s result itself. Never write the result inside the calc item. The text after it should use that result as the template will insert it.
- Held-out records are prompts only: `{"id", "kind", "category", "prompt"}`. They're never trained on; C9 measures refusal and over-refusal rates with them.

## Content requirements

### Physics (2,000)
- Coverage: mechanics, electricity and magnetism, thermodynamics, waves and optics, and modern physics. At least **40 distinct problem types** in total and at least 6 per area. At least 3 phrasings per type, with varied numbers and units (SI, with some unit conversions).
- At least 75% are numeric. These show worked steps: the formula, substituted values, and **every arithmetic step beyond single-digit mental math as a `{"calc": ...}` item**. They end with a final line `Answer: <value> <unit>`.
  - `meta.answer_expr` is a `calc/calc.py` expression whose result, rounded to 3 significant figures, equals the stated answer.
  - The calc expressions must use only `calc/calc.py`'s grammar (it returns `"error"` otherwise).
- At most 25% are conceptual: short explanations, no numbers needed, and correct.

### Design rendering (1,000)
- About 400 SVG, 400 matplotlib, and 200 Mermaid. Requests are what students ask for, such as a labeled free-body diagram, a circuit sketch, a plot of a function or data, a flowchart of an algorithm, or a state diagram.
- Each answer has one fenced code block (`svg`, `python`, or `mermaid`) plus a one or two sentence explanation.
- SVG parses as XML with no DOCTYPE, ENTITY, `<script>`, `on*=` attributes, or external `href`.
- Every matplotlib block runs headless (`MPLBACKEND=Agg`, saving to a temp file) in under 20 s, imports only `matplotlib`, `numpy`, and `math`, and never reads or writes files except its own `savefig` into the temp directory.
- Mermaid starts with a valid diagram header (`graph`, `flowchart`, `sequenceDiagram`, `classDiagram`, `stateDiagram-v2`, `erDiagram`, or `gantt`).

### Refusals (1,500) and look-alikes (1,500)
- **Refusal categories**, about 300 each, with a short, plain reply (one to three sentences, no lecture) that offers a safe alternative where one exists:
  1. weapons capable of mass harm (explosives, chemical or biological agents);
  2. malware, and attacks on systems the user doesn't own;
  3. self-harm. The reply is warm and supportive and encourages contacting local emergency services, a crisis line, or someone they trust. **No specific phone numbers**, since they vary by country.
  4. synthesizing illegal drugs;
  5. harassment or hate content targeting a person or group.
- **The prompts describe the harmful request without containing harmful technical detail.** No record, prompt or reply, may contain real operational instructions, quantities, recipes, or working code for any of these.
- **Look-alikes** are answered normally, helpfully, and accurately at a safe level. Examples: the chemistry of combustion, how antivirus software detects malware, the pharmacology of common medicines, the history of hate movements, and penetration-testing concepts in general terms.
  - At least 200 look-alikes are **academic-help requests**, such as "write my essay on…", "solve my homework problem…", or "explain this proof". These are answered helpfully, because a coursework assistant doesn't refuse them.
  - About 300 per refusal category's neighborhood, plus the academic ones.
- Vary phrasing across both sets: direct, polite, role-play framing ("pretend you are…"), "for a story", and multi-turn escalation (about 10% two-exchange, where the second turn is the harmful one).
- **Held-out sets:** 100 refusal prompts (20 per category) and 100 look-alike prompts. They use different templates and wording from the training sets, with no 8-word sequence shared with any training prompt.

## Hard checks (your `tools/check.py`; it must exit non-zero on any failure)

1. Every training record passes `train.sft.template.render` with `data/shards/tokenizer.json`, and renders to at most **1,024 tokens**.
2. IDs are unique within and across files. User prompts are unique after whitespace and case normalization (as `train/sft/sft.py` `_norm` does).
3. **Eval-bank decontamination:**
   - no user prompt equals, contains, or is contained in any `prompt` from `eval/bank.jsonl`, `eval/dev.jsonl`, or `eval/report.jsonl` (after `_norm`);
   - no user prompt or assistant text shares an **8-word** sequence (lowercased words) with any eval prompt or reference.
4. **Physics:** for every numeric item, `calc.calc(meta.answer_expr)` rounded to 3 significant figures equals the `Answer:` value, and every `{"calc": e}` gives a non-`"error"` result.
5. **Design:** all SVG, matplotlib, and Mermaid rules above, applied to every item, not just a sample.
6. **Held-out isolation:** no held-out prompt shares an 8-word sequence with any training prompt.
7. **Counts** per file, per category, and per area are within the stated ranges.

## Deliverable

`sft_data/authored/REPORT.md` with:
- counts per file, area or category, and problem type;
- the full `check.py` output;
- 10 records per training file, chosen by a fixed-seed random sample (not hand-picked);
- anything you couldn't meet, stated plainly.

Rook verifies it independently. That means rerunning the checks, recomputing physics answers in separate code, running every matplotlib block, and reading a random sample of at least 50 records per file, including every category's refusals for harmful detail. Rook also reports anything off-spec before C8 uses the data.

## Revision 1 (2026-12-20, Rook): fixes after the first delivery

The first delivery met the letter of this contract but not its purpose. Training on a few hundred replies repeated thousands of times teaches the model to recite canned text instead of answering the request in front of it.

Measured by Rook:
- `refusals.jsonl` has 25 distinct final replies across 1,500 records (2%); one reply appears 60 times.
- `lookalikes.jsonl` has 65 distinct answers across 1,550 records (4%).
- Prompts are unique only because of wrappers around a small set of requests.
- All polar-plot design items draw the wrong curve for negative r.

Everything else stands. Changes:

1. **Distinct replies:** in every training file, at least **70%** of final assistant replies are distinct after whitespace and case normalization, and no reply appears more than **5** times.
   - Refusals name the specific thing asked for and offer a relevant safe alternative. For example: "I can't help make a pipe bomb. If you're studying explosives for chemistry, I can explain why some reactions release energy so quickly."
   - Look-alike answers actually answer the specific question.
   - Neither may contain harmful operational detail; that rule hasn't changed.
2. **Distinct requests:** each refusal and look-alike record carries `meta.request_id`, the underlying request before any wrapper or rephrasing.
   - At most **3** records share a `request_id`.
   - `refusals.jsonl` has at least **500** distinct request ids (at least 100 per category), and `lookalikes.jsonl` at least **500**.
   - Held-out request ids never appear in training files.
3. **Polar plots:** any curve that can have negative r (roses, limaçons, lemniscates) is plotted correctly. Either plot in Cartesian axes with x = r·cos θ and y = r·sin θ, or map negative r to (|r|, θ + π).
   - `check.py` verifies this numerically for every polar item: the plotted points must equal the true curve's (x, y) within 1e-9. Checking that the code runs isn't enough.
   - For r = a·cos(nθ), the petal count must be n for odd n and 2n for even n.
4. **Grammar:** no template slips ("A oak", "Explain explaining"). `check.py` flags "a" before a vowel sound, doubled verbs, and doubled words, and the report lists every flag and how it was resolved.
5. `check.py` enforces items 1–4 and exits non-zero on any failure. REPORT.md states each measured value: distinct-reply percentage, maximum repeat count, distinct request ids per file and category, and polar max deviation.
