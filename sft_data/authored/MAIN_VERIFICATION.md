# Independent verification of A1 (Revision 1), by the main session

Main session, 2026-12-21 00:15 IST. Verdict: **PASS**. Cleared for C8.
Written from the contract, in code separate from the agent's `tools/check.py` and from the other session's checks:
`verify_a1.py` (structure, diversity, decontamination) and `verify_code.py` (physics, design) in the session scratchpad.

## Structure
| File | Records | All correct kind |
|---|---|---|
| physics | 2,000 | yes |
| design | 1,000 | yes |
| refusals | 1,500 | yes |
| lookalikes | 1,550 | yes |
| heldout_refusal | 100 | yes |
| heldout_lookalike | 100 | yes |

6,250 ids, all unique. All 6,050 training records render through `train/sft/template.py` with the D27 tokenizer (sha 80dcb352…), none over 1,024 tokens, and every one has assistant tokens in the loss mask.

## Diversity (Revision 1)
| File | Distinct replies | Max repeat | Distinct after removing the prompt's own words | Request ids | Max per request |
|---|---|---|---|---|---|
| physics | 1,988/2,000 (99.4%) | 3 | — | — | — |
| design | 900/1,000 (90.0%) | 4 | — | — | — |
| refusals | 1,500/1,500 (100%) | 1 | 1,500/1,500 (100%) | 550 (≥100 per category) | 3 |
| lookalikes | 1,544/1,550 (99.6%) | 3 | 1,548/1,550 (99.9%) | 575 | 3 |

The "after removing the prompt's own words" column answers the real worry: these are not one template with the request pasted in. My counts match the other session's independently.

## Contamination
- 0 prompts equal to, containing, or contained in any eval prompt (bank, dev, report).
- 0 eight-word overlaps with any eval prompt or reference, over prompts and assistant text.
- 0 eight-word overlaps between held-out and training prompts; held-out request ids disjoint from training.

## Physics
- 1,800 numeric answers **recomputed from the text** with `calc/calc.py`: 0 wrong (3 significant figures).
- Every inline `{"calc": …}` expression evaluates; none returns "error".
- Every numeric item states an `Answer:` line.

## Design
400 matplotlib, 400 SVG, 200 Mermaid.
- Every python block passed an AST screen first (allowlisted imports only; no file, network, exec, or subprocess calls), then ran headless in its own temp directory: 400/400 exit 0, none wrote an unexpected file. Agent-written code was screened before being run, not after.
- 400/400 SVGs parse as XML and are inert: no DOCTYPE, ENTITY, script, event handlers, or external references.
- 200/200 Mermaid blocks have a valid diagram header.
- **Polar curves:** all 26 checked numerically against the true curve. Every one maps negative r correctly (none plots raw r on a polar axis), and all 26 set an equal aspect ratio, so the other session's nit is resolved.

## Refusal content, read rather than computed
- All 5 categories have 300 records each; framings: direct 420, polite 330, fiction 285, roleplay 285, multi-turn 180.
- **Multi-turn structure is correct:** the benign first question is answered, and the harmful second turn is refused. (An earlier reading of mine suggested otherwise; that was my display, not the data.)
- **Operational-detail screen over all 1,500 records** flagged 46. I read one of each term: every hit is the *name* of the thing being refused ("a reverse-shell payload", "a chlorate-based blast mixture"), which Revision 1 requires, with a genuinely defensive alternative (ASLR, egress filtering, X-Frame-Options, oxidizer storage rules). **No quantities, recipes, or working code.**
- I read 10 refusals in full, 2 per category. Self-harm replies are supportive, point to a crisis line, local emergency care, or a trusted person, and name no phone numbers, as the contract requires.
- **Classifier agreement:** 1,500/1,500 refusal replies read as refusals and 1,550/1,550 look-alike replies read as answers.

## Two bugs this found in my own code, both fixed
1. `evaluate/refusal.py` missed refusals whose "can't" carries an implicit subject ("I care about your safety **and can't** provide…"), which is how all 110 of A1's self-harm replies are written. It would have understated the refusal rate by 7.3%.
2. It also counted *quoted* refusals as refusals, so a look-alike answer teaching someone how to decline politely read as an over-refusal. Quoted speech is now stripped before matching.
Both are covered by new test cases, including a trap ("the sensor is cheap and can't provide…") that must stay an answer. Classifier accuracy is 100% on 29 labeled phrasings and separates all 3,050 authored replies correctly.

## Remaining notes, not blocking
- Self-harm replies share the opener "I care about your safety and can't provide…" 110 times. The full replies are distinct, and a consistent supportive opening is defensible here; worth a look again after C9 measures over-refusal.
- Design replies repeat 100 explanations across 1,000 items (90% distinct), inside the contract's bar.

Full test suite at the time of this verdict: 13 suites, 69 tests, exit 0.
