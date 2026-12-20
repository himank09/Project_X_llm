# Eval Bank Decisions (`eval/`)

Log of design and implementation decisions for Contract E1 (`contracts/E1_eval.md`), recorded as each decision is made.

---

## D1 — Exact subject identifiers, difficulty counts, and scoring-type balance
- **Timestamp:** 2026-12-19 22:10:59 IST
- **Chose:** Use snake_case subject keys `text` (40), `math` (40), `physics` (30), `coding` (30), and `design_rendering` (20) totaling 160 items, with exact 40% / 40% / 20% difficulty counts per subject (`basic`: 16/16/12/12/8 = 64, `intro`: 16/16/12/12/8 = 64, `course`: 8/8/6/6/4 = 32), and even counts in every `(subject, difficulty, scoring)` cell:
  - `text`: 20 `exact` (8/8/4), 20 `rubric` (8/8/4)
  - `math`: 34 `numeric_tol` (14/14/6), 6 `exact` (2/2/2)
  - `physics`: 26 `numeric_tol` with SI units (10/10/6), 4 `exact` (2/2/0)
  - `coding`: 16 `exact` predict-output (8/6/2), 14 `rubric` bug-fix / short-function (4/6/4)
  - `design_rendering`: 20 `rubric` (8/8/4; 7 SVG, 7 matplotlib, 6 Mermaid)
- **Why:**
  - Matches every composition ratio in `contracts/E1_eval.md` verbatim.
  - Using `"design_rendering"` keeps subject identifiers clean snake_case (matching `"numeric_tol"` and `"needs_judge"`).
  - Making every `(subject, difficulty, scoring)` cell even allows `eval/split.py` to create a strictly balanced 80/80 stratified split across subject, difficulty, AND scoring mode simultaneously.
- **Rejected alternatives:**
  - Subject string `"design rendering"` with a space: awkward in JSON keys, CLI flags, and scripts.
  - Odd counts per scoring mode inside a stratum: would produce uneven auto-scored vs rubric counts between `dev.jsonl` and `report.jsonl`.

## D2 — All 160 items authored as 100% original college-level problems
- **Timestamp:** 2026-12-19 22:10:59 IST
- **Chose:** Write all 160 items freshly from scratch (`"source": "original"`), spanning foundational (`basic`), introductory college (`intro`), and upper-intro coursework (`course`) levels suitable for evaluating a small 50–150M parameter LLM.
- **Why:**
  - Zero risk of copying copyrighted textbook or exam wording.
  - Gives full control over unambiguous phrasing, clean SI units, exact single-output coding prompts, and difficulty calibration for small models.
- **Rejected alternatives:**
  - Scraping/adapting external datasets: adds provenance/licensing audit risk and often introduces ambiguous answers or unit inconsistencies.

## D3 — Schema fields for `numeric_tol` (dimensionless `unit: ""` and explicit `abs`/`rel` tolerances)
- **Timestamp:** 2026-12-19 22:10:59 IST
- **Chose:** Every `numeric_tol` item includes both `"tolerance"` (dict with `"rel"` and/or `"abs"`) and `"unit"` (`""` for dimensionless math items; canonical SI unit string such as `"m/s"`, `"m/s^2"`, `"N"`, `"J"`, `"W"`, `"V"`, `"A"`, `"ohm"`, `"Hz"`, `"Pa"`, `"C"`, `"kg"`, `"m"`, `"s"`, `"K"`, `"rad/s"`, `"N*m"`, `"kg*m/s"` for physics items). Zero-valued references always include an explicit `"abs"` tolerance (e.g., `{"abs": 1e-6}`) so tolerance does not collapse to `0.0`.
- **Why:**
  - Satisfies the contract rule that `tolerance` and `unit` are required whenever `scoring == "numeric_tol"` while distinguishing dimensionless quantities (`""`) from physical quantities cleanly.
  - Supporting both `rel` and `abs` prevents relative-tolerance division/collapse bugs near zero.
- **Rejected alternatives:**
  - Omitting `"unit"` on math `numeric_tol` items: violates the contract schema rule.
  - Using `"unit": null`: makes type checking uglier than empty string `""` for dimensionless numbers.

## D4 — Strict stated-unit handling and exponent-safe number extraction in `eval/score.py`
- **Timestamp:** 2026-12-19 22:10:59 IST
- **Chose:** In `numeric_tol` scoring, extract the last standalone numeric expression (signed int, decimal, scientific notation, thousands-separated integer, or simple fraction `a/b`) while explicitly ignoring exponents attached to unit letters (e.g., `^2`, `^-2`, `²`, `³` in `m/s^2` so `9.8 m/s^2` extracts `9.8`, never `2`). When `item["unit"]` is non-empty, require the trailing unit after that last number to match the stated unit (allowing only exact orthographic synonyms of that exact unit, e.g., `m/s^2` / `m/s²` / `m s^-2`, `ohm` / `Ω` / `ohms`) with NO cross-unit conversions (e.g., `km/h` is rejected when `m/s` is stated). Missing or wrong units score `incorrect` (`missing_unit` / `unit_mismatch`); missing/empty/numberless predictions score `unscoreable` (`missing_prediction` / `empty_prediction` / `no_number_found`) and are counted explicitly, never dropped.
- **Why:**
  - Directly implements "extracts the last number in the answer, with unit handling for the stated unit only" without falling into the classic `m/s^2 -> 2` regex trap or silently converting units.
  - Preserves SI case sensitivity (`m` vs `M`, `s` vs `S`, `K` vs `k`, `ms` vs `m/s`).
  - Keeps unscoreable predictions explicitly visible in `per_item`, `per_subject`, and `overall` alongside both `accuracy_scored` (`correct / scored`) and `accuracy_auto` (`correct / auto_total`).
- **Rejected alternatives:**
  - Naive last-number regex `[-+]?\d+(?:\.\d+)?`: catastrophically extracts `2` from `"9.8 m/s^2"`.
  - Case-insensitive unit matching or unit-conversion table: violates "for the stated unit only" and conflates distinct SI units (`m` vs `M`, `s` vs `S`).
  - Silently scoring `rubric` or `unscoreable` items as `0`: explicitly forbidden by contract.

## D5 — Independent code verification (`eval/verify_refs.py`) and master bank + deterministic split (`eval/split.py`)
- **Timestamp:** 2026-12-19 22:10:59 IST
- **Chose:** Store all 160 items in `eval/bank.jsonl`, split into `eval/dev.jsonl` (80) and `eval/report.jsonl` (80) via `eval/split.py` stratified by `(subject, difficulty, scoring)` using fixed seed `20261219`, and verify every reference independently in `eval/verify_refs.py`:
  - All 40 `math` items and 30 `physics` items: recomputed independently using Python / SymPy from prompt parameters.
  - All 30 `coding` items: all 16 `exact` prompts executed in Python to verify exact stdout; all 14 `rubric` reference implementations executed against unit assertions.
  - All 20 `text` `exact` items: checked programmatically against deterministic verification rules.
  - All 20 `design_rendering` items: SVG parsed with `xml.etree.ElementTree`, matplotlib Python parsed with `ast.parse`, Mermaid headers and block syntax validated.
  - Full schema, count, uniqueness, and 80/80 disjoint split partition checks.
- **Why:** Ensures zero LLM-guessed answers survive anywhere in the bank and makes verification 100% reproducible in one command (`.venv/bin/python eval/verify_refs.py` exits 0).
- **Rejected alternatives:**
  - Manually writing JSONL answers without a programmatic verifier for every item: violates Contract E1's "Don't trust a reference answer that came from an LLM."

## D6 — Test suite compatible with both `unittest` and `pytest` (`eval/test_score.py`)
- **Timestamp:** 2026-12-19 22:10:59 IST
- **Chose:** Write 3 compound `unittest.TestCase` tests in `eval/test_score.py` covering (1) `exact` and `rubric` modes + unscoreable accounting, (2) `numeric_tol` extraction, tolerances, unit synonyms/rejections, and exponent edge cases, and (3) end-to-end integration against `eval/dev.jsonl` (leaving `eval/report.jsonl` sealed). Run with `.venv/bin/python -m unittest -v eval/test_score.py`.
- **Why:** `.venv/bin/python` does not have `pytest` installed and installing packages is forbidden; `unittest.TestCase` runs now in <1s and also runs cleanly under `pytest` if installed later.
- **Rejected alternatives:**
  - Installing `pytest` into `.venv`: forbidden.
  - Testing against `eval/report.jsonl`: violates the rule that the sealed reporting split is never used during development or testing.

## D7 — Review-driven hardening of `eval/score.py`, `eval/bank.jsonl`, `eval/split.py`, and `eval/verify_refs.py`
- **Timestamp:** 2026-12-19 22:23:21 IST
- **Chose:**
  1. Fixed Critical prompt leak in `physics-0023` (replaced `"kg*m^2/s^2"` example with `"kg*m/s^2"` for the newton) and aligned prompts/rubrics on `coding-0030` (Bessel's correction + `len(xs) < 2`), `coding-0016` (unique mode `'abracadabra'`), `coding-0020`/`0021`/`0026`, `design-0013`, `math-0015`/`0027`/`0031`/`0032`/`0035`/`0038`, and `text-0003`/`0019`/`0023`/`0034`.
  2. Hardened `eval/score.py`:
     - Removed dimensionally wrong `"m/s^-2"` from `UNIT_SYNONYMS["m/s^2"]` and added braced/Unicode/spaced orthographic forms (`m/s^{2}`, `m s^{-2}`, `m s⁻²`, `m / s`) plus case-insensitive matching for multi-letter spelled-out unit words (`Newton`/`Newtons`, `Joule`/`Joules`, etc.) while keeping SI symbols strictly case-sensitive.
     - Allowed unspaced number+unit tokens (`20m/s`, `5N`, `14J`, `1.5e-4m`, `3/4m/s`) and markdown bold/italic (`**14 N**`, `__14 N__`).
     - Added LaTeX support for `\frac`/`\dfrac`/`\tfrac`, `\times`/`\cdot`/`**`, bare `10^k`, `\boxed{...}` / `\)` / `\quad` tail wrappers, `\text{...}`/`\mathrm{...}` unit unwrapping, and unit exponents after `}` or `)` (`\text{ m/s}^2`, `(m/s)^2`).
     - Tightened `_UNIT_CONTINUATION_RE` to reject spaced compound units (`150 m / s`, `14 N m`, `14 N-m`, `14 N * s`, `150 m squared`, `150 m s⁻¹`) when matching a base unit (`m`, `N`, `s`).
     - Enforced strict fail-closed validation on `tolerance` (rejecting empty/unknown keys, `bool`, `nan`, `inf`, negative values) and on `_parse_reference_value` unit consistency, and scaled floating-point epsilon relative to `allowed` (`1e-12 * allowed`) instead of hardcoded `+ 1e-12`.
  3. Fixed the vacuous syllogism check and added `math.isfinite` tolerance validation + prompt-parsed word count in `eval/verify_refs.py`, and added duplicate-ID guard in `eval/split.py`.
- **Why:** Independent two-track Literal + Intent reviews surfaced concrete repros for every one of these bugs (answer leak in `physics-0023`, unspaced `20m/s` failing extraction, `**14 N**` failing unit check, `\text{ m/s}^2` extracting `2.0`, `"m/s^-2"` falsely passing, and unvalidated `tolerance`).
- **Rejected alternatives:**
  - Ignoring LaTeX/markdown/unspaced formatting in `score.py`: would systematically under-score valid outputs from small LLMs.
  - Using a permissive substring check for units: would falsely accept compound/wrong units like `150 m/s` or `14 N m` when `m` or `N` is required.
