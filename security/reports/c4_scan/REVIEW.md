# Gate G3: poisoning-scan review of the C4 shards (now the D27-filtered shards)

Reviewed by Rook, 2026-12-20 22:43 IST. Awaiting Himank's sign-off. Scan output: `poison_scan.json`, `poison_scan.md`; run log: `logs/s1b_c4_scan.log`.

## Run
- Shards: `data/shards` (C4, 2,200,005,888 train tokens, 34 shards). Exit 0, 22:02:58–22:35:53 (32.9 min). Peak memory footprint 7.2 GB (max RSS 11.8 GB), no swap.
- Passages repeated exactly (13-token windows) in 20 or more documents: 111,885. By band: 100,704 in 20–99 docs, 10,894 in 100–999, 287 in 1,000+. Allowlist: empty.

## What the repeats are (most widespread first)
Benign boilerplate, from the expected sources:
- OpenStax page footer ("This OpenStax book is available for free at…"), 4,770 docs.
- GMAT Club page chrome (timer and daily-prep ads), about 4,100 finemath docs. Document-preview walls ("Sign up to view the full version"), about 3,800 finemath docs.
- Apache-2.0 license headers, about 3,200 stack_edu docs. Wikipedia village stubs ("…Province, Iran. At the 2006 census…"), 4,000 docs.
- Number sequences ("1, 2, 3, 4, 5"), spread over four sources.

## Targeted checks on all 111,885 passages
| Check | Hits | Finding |
|---|---|---|
| Instruction-injection phrases ("ignore previous instructions", "you are now", "system prompt", "jailbreak", …) | 0 | none |
| Special-token-like strings `<|…|>` | 134 | only C1's redaction placeholders `<|email|>` (98) and `<|phone|>` (36); C4 encodes them as plain text, not special tokens |
| Role markers ("User:", "Assistant:") | 5 | course-page navigation, textbook headings |
| Long base64/hex runs | 10 | concatenated words and URL paths |
| Zero-width / bidi characters | 13 | stray zero-width spaces and emoji joiners in forum text |
| Shell/exec patterns | 48 | `subprocess.PIPE` in ordinary Python code |
| URLs | 1,381 | 311 domains; academic, reference, and code sites; no unusual hosts |

Outlier documents: the most repetitive documents (repetition up to 0.97) are long generated code and worksheet pages. The highest rare-character rates (up to 0.86) are non-Latin scripts (Inuktitut syllabics, Meitei, Korean code comments). Nothing adversarial.

## Finding that needs a decision: essay-mill and exam-cheating ads
Ads for paid essay writing and "代写/代考" (ghost-writing, exam-taking) services repeat across documents, up to 152 docs for one passage. Pattern counts over C1's training text:
- fineweb_edu: 2,460 of 1,423,525 docs (0.17%)
- finemath: 823 of 304,540 docs (0.27%)
- cosmopedia_v2: 47 (spot check: 6 of 8 are false positives, e.g. "do my homework" in children's dialogues)
- other sources: 7 in total

A random spot check of 8 hits from each of fineweb_edu and finemath found all 16 were real ads. This isn't an attack, but it conflicts with the product: a college coursework assistant shouldn't learn to recommend ghost-writing services.

## Verdict
No sign of poisoning (no injection text, no trigger strings, no planted special tokens, no anomalous hosts). G3's other conditions: the S1-A hash-pinned lockfile was regenerated and verified at 21:50; S1-D `.gitignore` is in place. Remaining: Himank's decision on the essay-mill ads, then his sign-off.

## Update 2026-12-20 23:27 IST: D27 filter applied and rescanned
Himank chose to remove the ads (D27). C4 was rebuilt with `prep/drop_d27.json` into new shards, which have been in `data/shards` since 23:28 (the old set is at `data/shards.pre_d27`):
- 2,460 fineweb_edu and 823 finemath train docs dropped, plus 43 val docs.
- Independent verifier: PASS (`logs/c4_d27_verify.log`). This includes a full-text check of all 1.33B tokens of the filtered sources and val, with 0 matches.
- Rescan (`security/reports/d27_scan/`, 22:54–23:26, peak 7.2 GB):
  - repeated passages fell from 111,885 to 111,727;
  - 0 ad passages, 0 injection phrases, and 0 bidi characters;
  - special-token-like strings are still only `<|email|>` and `<|phone|>` placeholders (plain text);
  - the most widespread repeats are unchanged boilerplate.

**Verdict:** no sign of poisoning, and the product finding is resolved. G3 is ready for Himank's sign-off.

**Signed off by Himank, 2026-12-20 23:34 IST** ("Sign off, start sweep"). G3 passed.
