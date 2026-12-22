# Project X: From-Scratch Small LLM

Snapshot of where the project stands now. History lives in `CHANGELOG.md`; the file map lives in `FILE_INDEX.md`.

**Last updated:** 2026-12-21 00:16 IST
**Status:** All decisions through D17 are made. C1 (data) is rerunning its scrub fixes (D18, other session); C4 tokenizing waits for gate G2. Built and tested, waiting for data: C4 `prep/`, C5 `model/`, C6 `train/` with the LR sweep, C8 code `train/sft/`, C9 `evaluate/`, export `export/`, poisoning scan `security/`. A pre-pretraining review (CCR, 2 rounds) found 11 Highs; all are fixed, and the decisions it raised are D19–D22 plus the items under Next step. Live progress: `PROGRESS.md` / `PROGRESS.html`.
**Repo:** Not a git repo yet (no `git init` until Himank asks).

## Goal

A small language model built fully from scratch (tokenizer, model, training, and inference runtime), aimed at college students. It's meant to run locally on modest machines.

**Domain Himank named:** college coursework and related text problems, covering text, coding, physics, math, complex calculations, and some design rendering.

**Deployment target:** a CPU-only machine with 16 GB of RAM. No processor preference: Intel, AMD, or ARM should all work.

## Decisions

| # | Date | Decision | Why | Who |
|---|---|---|---|---|
| D1 | 2026-12-19 | Build a small LLM fully from scratch. | Himank's goal: own every layer. | Himank |
| D2 | 2026-12-19 | Target any CPU (x86 or ARM) with 16 GB of RAM, and no GPU required. | Should run on ordinary student machines. | Himank |
| D3 | 2026-12-19 | Domain: college coursework (text, coding, physics, math, calculations, design rendering). | Product intent. | Himank |
| D4 | 2026-12-19 | **Direction B: pure from scratch.** This was chosen over A (fine-tune an open-weight 1–4B model and build the tools, runtime, and evals around it) and C (both tracks). | Himank wants every piece to be his own. Learning and research value matter more than coursework accuracy. | Himank |
| D5 | 2026-12-19 | **Train with MLX, in mixed precision (fp32 weights and Adam state, bf16 math), using AdamW with `bias_correction=True`.** | Stage 0 measurement: 2.1–2.2× faster than PyTorch MPS bf16 autocast at every size, with about half the memory. Mixed precision runs within 3% of pure bf16. MLX's AdamW defaults to no bias correction, which makes early updates 3–6× too large, so this must be set explicitly. | Rook recommended; Himank confirmed 2026-12-20 |
| D6 | 2026-12-19 | **Main model size: M, 110,119,680 parameters** (d=768, 12 layers, 12 heads, SwiGLU hidden 2048, vocabulary 32,768, tied embeddings, context 1024). | Measured 10,846 tok/s with MLX mixed precision: about 2.4 days for 20 tokens/param (2.2B tokens), with 9.2 GB peak memory. It's the middle ground between S (1.1 days) and L (10.1 days). On 2026-12-20, Himank kept M at 20 tokens/param for the first run and deferred scaling up until M is done. The options on the table are L, 239M (about 10 days, about 16 GB of text), or M trained longer (about 7 days, 6.6B tokens). | Himank |
| D7 | 2026-12-20 | **Stage 1 data mix and download approved:** FineWeb-Edu `sample-10BT` 45%, Cosmopedia v2 20%, FineMath-4+ 15%, code 10%, Wikipedia EN 7%, and OpenStax 3% (2 passes), for 2.2B tokens and about 7.8 GB of downloads (6.0 GB estimated plus 30% headroom). | Proposal in `proposals/stage1_data.md`. Two choices are still open: the code source, and whether non-commercial-licensed text is acceptable, which decides the OpenStax subset. | Himank |
| D8 | 2026-12-20 | **Code source: Stack-Edu Python** (`HuggingFaceTB/stack-edu`, config `Python`). File contents come from the Software Heritage S3 bucket using anonymous reads. Keep only permissively licensed files (`license_type`), and honor The Stack v2 terms, including developer opt-outs. | Free with no account (bucket is owner-paid, anonymous reads verified). Files are scored for educational value, and 14 more languages are available for scaling. Download time is unknown, so a first batch gets timed before the rest. | Himank |
| D9 | 2026-12-20 | **Non-commercial-licensed training text is acceptable.** Keep all OpenStax books from `crumb/openstax-text`, including the CC BY-NC-SA titles. Record each book's license and attribution in the license manifest. | The project is personal or research use. This keeps the most on-domain text (University Physics, Calculus, Chemistry). Accepted consequence: the model shouldn't be used commercially unless its data is revisited, and share-alike terms apply if derived material is distributed. | Himank |
| D10 | 2026-12-20 | **Stage 1 download cap raised to 10 GB** (from the 7.8 GB in D7). | Parquet shards come in 0.3–2.2 GB whole files: the pinned list is 8.66 GB, plus OpenStax at 0.16 GB, plus Stack-Edu content estimated at 0.3–0.8 GB, for about 9.1–9.6 GB. Whole files are simpler and more reliable than partial reads. The whole project's estimated disk use is about 25–35 GB, against 839 GB free. | Himank |
| D11 | 2026-12-20 | **Security protocol S1 adopted** (`SECURITY.md`): offline by default, fail closed, no pickle, pinned and hash-verified downloads, runtime hardening, a sandbox for running model code, signed releases, and a mandatory serving gate before any network exposure. Six gates (G1–G6) govern progress. | Himank asked for protection against bots and cyberattacks. The protocol states openly that no protocol stops every attack. | Himank |
| D12 | 2026-12-20 | **C8 instruction tuning includes refusal examples** for clearly harmful requests, balanced with harmless look-alike requests answered normally. C9 measures both the refusal rate and the over-refusal rate. | Output safety from `SECURITY.md` section 9, item 9. Categories, data share, and held-out sets come to Himank as part of the C8 proposal. | Himank |
| D13 | 2026-12-20 | **C4 uses Rook's `prep/pretokenize.py`** (output `data/shards/`, tokenizer `data/shards/tokenizer.json`). Contract K1 (Antigravity) is **superseded**. | Two C4 versions existed after a parallel reassignment. Rook's is built and tested and trims each source to the exact D7 shares (D1 step 6). K1 as written encoded every document, so the mix would have followed availability instead of D7. | Himank |
| D14 | 2026-12-20 | **The poisoning scan (S1-B) runs on C4's shards, and its review is a G3 check (before pretraining)**, not a G2 check (before C4). | It scans exactly the tokens the model trains on. C4 only reads and writes local files, so running it first exposes nothing. | Himank |
| D15 | 2026-12-20 | **LR sweep: run the full default plan** (`train/configs/lr_sweep_m110.json`). That's 5 learning rates from 2e-4 to 3.2e-3, 100 steps × 262,144 tokens each, plus the top 2 rerun with 2 more seeds: up to 9 runs, estimated at 6.3 h or more and about 16 GB of disk. It launches after the C4 shards exist and gate G3 passes. The learning rate it recommends is applied to `m110.json` only with Himank's OK. | It meets the fit guardrail ("short LR sweep before the full run") with a noise check on the winner. Himank chose it over a lighter plan of about 2 h. | Himank |
| D16 | 2026-12-20 | **The 11 non-English OpenStax books (6 Spanish, 5 Polish; 19.5 MB) are excluded as whole books** (Himank). The gate is book-level English stopword share of at least 0.15; the observed gap is 0.068 to 0.262. Excluded books are listed in MANIFEST.json. | The chunk-level filter let 20–60% of the Polish chunks through as English, and OpenStax cleaning loss hit 10.2%, over the 5% stop. After the change: 65 books, 1.11% loss. |
| D17 | 2026-12-20 | **OpenStax is read 3 times, not 2** (`prep/mix_d7.json`), keeping its full 3% share. C4 takes about 22M unique OpenStax tokens and repeats them 3 times. | After D16 and dedup (13.5% of chunks were cross-edition duplicates), OpenStax has about 118 MB of train text, roughly 26–28M unique tokens (estimated), against the 33M that 2 passes needed. 3 passes is within the at-most-4-passes guardrail. It's the most on-domain source. | Himank |
| D18 | 2026-12-20 | **Personal-data scrub tightened after Rook's sample review** (`data/pipeline/core.py`). (a) An IPv4-looking number is replaced only when an IP cue (`ip`, `address`, `server`, `host`, `://`) appears within 40 chars before it. The old rule hit textbook section and exercise numbers in 42% of 1,795 sampled matches. (b) New North American phone rule: `NNN-NNN-NNNN` or `NNN.NNN.NNNN`, with area code and exchange starting 2–9. 2,196 of 297,024 sampled docs (0.74%) still had bare US numbers. The new rule spares DOIs, fake `123-456-7890` fixtures, ISBNs, and versions; about 10 code files with realistic fake numbers also get `<\|phone\|>`. Scrub and output were rerun with phases 1–2 cached; the first run's MANIFEST and REPORT are kept as `*.pre-ipfix.*`. | Himank (both) |
| D19 | 2026-12-20 | Eval bank: finish the pending edits (rewording, rebalancing), then freeze it. C4 waits for the freeze; C1's decontamination reruns against the frozen bank and records its SHA-256. Items already read while building (dev split) must not move into the sealed report split. | Himank |
| D20 | 2026-12-20 | Target machines: Windows and Linux on x86 (Intel/AMD). Needs a Windows build of the C runtime and a test run on real x86 hardware for both. | Himank |
| D21 | 2026-12-20 | C8 data approved as drafted (`proposals/c8_sft.md`): 100k smol-smoltalk conversations sampled by hash, GSM8K train, ~6k authored physics, design, and refusal examples; the ~977 MB download happens after pretraining starts. | Himank |
| D22 | 2026-12-20 | LR sweep edge policy: if the best rate is the smallest or largest tested, test one more rate beyond that edge (about 45 min), then bring the result to Himank. | Himank |
| D23 | 2026-12-20 | Add a calculator tool: the model writes an expression between dedicated special tokens, the runtime evaluates it (numbers and math functions only, never code), and the result goes back into the text. Taught in C8, evaluated in C9. The tokens must be added to the tokenizer before C4. | Himank |
| D24 | 2026-12-20 | q4 quality bar: decided on real numbers. q8 is the default export; after the 110M model is trained, q4 vs q8 is measured on the eval bank and the bar is set then. | Himank |
| D25 | 2026-12-20 | x86 testing (D20) through GitHub Actions Windows and Linux runners. Needs a GitHub repo, which Himank creates; every push still needs his OK. | Himank |
| D26 | 2026-12-20 | No Rosetta: it can't run AVX2, the fast path, so it doesn't test what matters; x86 is verified on real hardware (D25). | Himank |
| D27 | 2026-12-20 | Drop essay-mill and exam-cheating ads ("代写/代考", "essay writing service", …) from fineweb_edu and finemath, both splits, before pretraining; cosmopedia excluded because the pattern mostly hits harmless text there. Reason: the G3 scan found them in about 3,300 docs (16 of 16 sampled were real ads), and a coursework assistant shouldn't learn to recommend ghost-writing. Implemented as a C4 doc filter (`prep/drop_d27.json`), counted in the report and recorded in the manifest. | Himank |
| D28 | 2026-12-21 | The GitHub repo (D25) is **public**, under a personal account separate from Himank's work identity, with no payment method anywhere, so CI is free. `eval/bank.jsonl`, `eval/dev.jsonl` and `eval/report.jsonl` are **not published**: only `eval/FROZEN.json` (their SHA-256s) goes in, which proves the bank was never altered without handing out the questions. Reason: publishing the 80 sealed reporting items would get them crawled and destroy their value as an unseen test, for this project and anyone else. The first commit is CI-scoped (runtime, tokenizer, calc, the chat template, the workflow) so nothing else has to change; what else becomes public is decided at release. | Himank |
| D29 | 2026-12-21 | Commits carry **no AI attribution**: no `Co-Authored-By`, no "Generated with" line. Himank does not want Claude listed as a contributor on a repo published under his name. Commit `ab1927a` was amended to `5eca39f` and force-pushed to strip it; the tree is byte-identical (`ce246b5`). | Himank |
| D30 | 2026-12-21 | The S1-G sandbox stays **built but unwired**: no current eval item runs model-written code (all 160 bank items score `numeric_tol`, `rubric` or `exact`, and `eval/score.py` executes nothing), so wiring it in would add a dependency for no gain. Gate **G4 therefore does not apply** while that holds; it reopens the moment any eval item requires execution, and the sandbox is ready for that day. | Himank |
| D31 | 2026-12-21 | C8 rebuilt with a larger draw so the approved volume survives the context limit: 202,000 smol-smoltalk conversations sampled, **100,597 surviving** the 1,024-token cut (D21 approved 100k). Final set **113609 train / 705 val**, 58,236,685 tokens, 107 min per epoch at the measured 9,032 tok/s. | Himank |
| D32 | 2026-12-21 | The leaking eval notes are **removed from the repo but left in its git history**. Himank's call, on the basis that only 3 of 80 sealed items are described, our own measurement is unaffected (the corpus predates the repo), and a history rewrite across the other session's commits buys little once the objects exist. | Himank |
| D33 | 2026-12-21 | **LR sweep finished 05:43; recommended lr = 4.0e-04.** Mean val 6.2261 over 3 seeds (sd 0.0120), beating 8.0e-04 (6.2901) by 0.0641 = 5.4x the winner's own sd. Interior to the 2.0e-04..3.2e-03 range, so D22's extend-once does not trigger. No run diverged. **Approved and applied at 08:51:44**: Himank answered the recommendation with "Start the run", in reply to the question "Start the 2.45-day pretraining run at lr 4.0e-04?" (this session), and separately confirmed "Yes, I approved it" to the other session when it queried the authorization. See D34 for the launch. | Himank |
| D34 | 2026-12-21 | **Main pretraining run launched 08:52 at lr 4.0e-04** (Himank's go). 8,392 steps x 262,144 tokens = 2.200B, one pass. Pre-flight all green: 33 train shards with every file present, tokenizer and eval-bank hashes matching the manifest, no accepted shortfall, a shard spot-checked against its recorded hash, 773 GB free. Measured 10,706 tok/s at step 10, ETA 2d09h. **Side effect: the eval bank is now frozen in practice** - the corpus was decontaminated against its current wording, so any later edit voids the unseen-split claim for the items edited. | Himank |
| D35 | 2026-12-21 | **OpenStax attribution resolved: every book used in training now has a known licence and title.** The 19 used books the C1 fetch left as "unknown" were matched by hand to exact OpenStax catalog titles: 14 CC BY-NC-SA, 5 CC BY, none more restrictive, so D9 is unaffected and nothing about the corpus changes. Used total is now 50 NC-SA / 15 CC BY / 0 unknown, in `data/openstax_attribution.json`. The original fetch records are left untouched. | Rook |
| D36 | 2026-12-21 | **Llama-3.1 naming condition: decided - rely on the Apache-2.0 relicensing, keep our own model name, and state the data's origin plainly in the model card.** Himank's call. Confirmed at source: SmolTalk's core component, Smol-Magpie-Ultra, was generated with Llama-3.1-405B-Instruct, and HuggingFace relicenses the result Apache-2.0. **37.4% of our 113,609 chat conversations come from that component** (42,435 rows); dropping it would leave 71,174, and the pool has 389,599 eligible to redraw from. | Himank |
| D37 | 2026-12-21 | **Decided: state the code licensing accurately in the model card; do not rebuild the corpus.** Himank's call, on the basis that purging 951 files means re-tokenizing and restarting a 2.45-day run for 0.05% of the tokens. Stack-Edu's "permissive only" label is not exact, so the card carries the per-file breakdown instead. Recovered the per-file `detected_licenses` the C1 run discarded: of 215,505 code files, 212,139 are permissive, 2,390 mix permissive with non-permissive, 831 list none, and **120 list only non-permissive licences (GPL-3.0-only, MPL-2.0)**. The 951 files with only non-permissive or no licence are 0.517% of the code corpus and about **0.052% of all training tokens (~1.14M of 2.200B)**. Data in `data/stack_edu_licenses.json`. | Himank |
| D38 | 2026-12-21 | **First end-to-end test of the training-to-runtime handoff on real trained weights, and the first real quantisation numbers.** Full-size D6 export had only ever been exercised on a *tiny* trained model or on *random* full-size weights (runtime/REPORT.md section 2). Exported the sweep's real step-100 snapshot: f32 cosine 1.000000, q8 **0.999953**, q4 **0.994060**; greedy decoding matches MLX in all three; the C runtime generates from each at ~218-223 tok/s. **Bearing on D24:** 0.994060 would fail a 0.995 bar and pass a 0.99 one - but these are step-100 weights, and quantisation error usually grows as outliers form, so the bar still needs final weights. D24 stays open. | Rook |
| D39 | 2026-12-21 | **Build a rubric judge, so design_rendering and the other rubric subjects get a score.** Himank chose this over cutting the "scores per subject" promise from the model card, having been told a judge introduced at release with no validation is worse than no number. It is therefore built *with* its agreement harness: 54 rubric items, 168 prose criteria of about 10 words each. Default backend is offline and mechanical, so anyone who clones the repo can reproduce it and the project stays local by construction (D4); an LLM backend can be slotted in, but that needs an API key, a cost quote and Himank's approval, and is not assumed. **Its agreement cannot be measured until a trained model produces outputs to hand-label, so until then its scores are published as unvalidated or not at all.** | Himank |
| D40 | 2026-12-21 | **Author ~200 examples where the calculator returns an error and the assistant recovers.** The model has never seen a failed tool call: 0 of 26,846 calculator expressions in the SFT data evaluate to an error, and the 2 GSM8K rows the calculator refused were dropped rather than kept as recovery examples, while the runtime faithfully feeds `error` back into the context. Fine-tuning has not started, so this is still free. | Himank **Amended the same day, after the other session put the obvious objection to Himank: training on a failed call teaches the model to write malformed expressions about 200 times.** His choice was to **exclude the broken call from the loss**. `train/sft/template.py` now accepts `{"calc": expr, "train": false}`: the failed call's tokens stay in context with zero loss, while the recovery that follows is trained, and the flag is refused on a call that succeeds. So the model learns what to do when it sees `error` without being taught to produce the error. The conditioning is right: at inference it will occasionally emit a bad expression by accident, and the training data shows recovery conditioned on the error appearing. |
| D41 | 2026-12-21 | **Reword the model card: the calculator makes the arithmetic exact, not the setup.** A 110M model that writes the wrong expression gets a precisely computed, authoritative-looking wrong answer -- the failure a student is least equipped to catch. The card's "reliable results need the calculator tool" is accurate about the tool and silent about the setup. | Himank |
| D42 | 2026-12-21 | **The model is named Vyom; the first release is vyom-1.0.0.** Himank's words: "let the llm's name be Vyom with the model be vyom1.0.0". Asked how far the rename reaches, he chose **public name only**: the model card, READMEs and release bundles become Vyom, while the `xlm` runtime program and the `.xlm` weight format keep their names as internal tech. Consistent with D36, which turned on keeping our own model name rather than Meta's: Vyom is that name. | Himank |
| D43 | 2026-12-21 | **No design score is published; the card states why, with the item count.** I first brought Himank the bank-wide figure (design 5 of 20) and he approved stating it, then found it was the wrong population: the card reports the **sealed** split, where the judge can score **1 of 10** design items. A score over one item can only read 0% or 100% and would be taken for design ability. So the card says that 1 of 10 sealed design items is machine-scoreable and publishes no design score, showing the outputs to be read instead. Measured per split, design is 1 of 10 sealed against 4 of 10 dev, so the two are not comparable on design even informally -- matching the asymmetric tool mix the Intent review found (dev 3 SVG/3 matplotlib/4 Mermaid, report 4/4/2). | Himank |
| D44 | 2026-12-21 | **The card discloses both scoring quirks, and the release reports count what each one cost.** Himank's choice was "Disclose, with counts": the card names that `exact` scoring is punctuation-strict and that a numeric answer missing its unit is wrong even when the number is right. `evaluate/quirk_counts.py` counts both beside the score, never altering it. The unit count has to recompute the tolerance itself, because the scorer returns on the unit check **before** comparing the number, so a unit-failed record holds no verdict about the value. Both counts are upper bounds on quirk cost and report ids, since an answer that passes a relaxed check may still be wrong in substance. | Himank **Wired in the same day, after I found the promise unfulfilled:** the card said "the release reports count how many answers failed only because of each quirk", and nothing imported `quirk_counts` except its own test -- a claim in docs with no running code behind it, which I had created by building the module and recording the decision without connecting them. The counts are now computed in every eval run's step record, beside the score and never altering it, and a test fails if the wiring is removed. |
| D45 | 2026-12-21 | **Resumes are verified bit-deterministic on the real run, not just hash-clean.** An accidental stop at step 560 forced a resume from step 500, and the resumed step 510 reproduced the original exactly (loss 3.7468, lr 3.99e-04, gnorm 0.57); only throughput and ETA moved. So the checkpoint restores optimizer state, data order and RNG faithfully, which the SHA-256 check alone cannot show. Cost ~27 min. Relaunches use `caffeinate -i -s`, not `-i` alone, after `-i` let the Mac sleep 2.17 h on battery this morning. | Rook **Strengthened:** not one step but **all five redone steps (510-550) reproduce byte-identically** -- each appears twice in the log, pre-stop and post-resume, with one unique loss/lr/gnorm triple apiece. So 50 steps of training replayed exactly off the checkpoint. |
| D46 | 2026-12-21 | **Cross-platform agreement is verified: the runtime gives the same answers on Intel/AMD as on the Mac.** This was the last row of `runtime/REPORT_W5.md` that CI could not close by itself, because the comparison was designed as a manual download-and-compare and nobody had run it. Ran it: the macOS arm64 artifact as reference against all five x86-64 builds from CI run 50765050186. 27 cases each (3 models x 3 prompts x f32/q8/q4), **max abs diff 6.56e-07 to 8.94e-07 against a 1e-4 tolerance -- about 100x tighter -- and identical greedy tokens everywhere**. This is what closes Himank's original hardware requirement: a 16 GB Intel/AMD machine gets the same output as the Mac the model is trained and validated on. | Rook |
| D47 | 2026-12-21 | **Base-format evaluation takes the first NON-EMPTY line, and multi-line references are marked unmeasurable.** Running C9 on the real step-1000 snapshot showed 1 of 10 items scoring unscoreable because the model emitted a newline straight after `Answer:` and the harness kept `text.split("\\n")[0]`, which is `""`. A formatting artifact was being recorded as a capability failure. Fixed in both the stop rule and the extraction, now a testable `first_answer_line()`. Separately, base format can never match a multi-line reference -- 14 of 30 coding and 20 of 20 design items -- so each run records `unmeasurable_in_base_format` beside `structure_valid`, and a 0/20 design figure reads as a harness limit rather than a result. Chat format is unaffected. | Rook |
| D48 | 2026-12-22 | **Students reach Vyom through a local browser app.** Asked whether there was more to build, Himank named two gaps against the D3 goals as necessary: the model was reachable only by a terminal command answering one question, and "design rendering" meant diagram code nothing drew. He chose a private chat page served by the program itself, reachable only from the student's machine, over a terminal conversation mode or a desktop app. Spec: `contracts/W8_student_app.md`. This is network exposure, so it ships only through gate G6. | Himank |
| D49 | 2026-12-22 | **SVG and Mermaid are drawn; matplotlib is shown as code. No model-written code ever runs.** Drawing a matplotlib chart means executing the model's Python, and the S1-G sandbox exists only on macOS (`sandbox-exec`), so on Windows/Linux it would run unprotected and need Python installed. Matplotlib is 400 of the 1,000 design training examples, so 60% of design answers get drawn and the rest are shown as runnable code. The fine-tuning plan is unchanged. Mermaid is drawn by the bundled open-source library (D51). | Himank |
| D50 | 2026-12-22 | **Nothing else to install.** The page server is built into `xlm` and the page embedded in the binary, keeping the one-download promise, rather than a Python server every student must install. The cost is more careful C (HTTP and JSON parsing) for the runtime's owner, fuzzed under ASan. | Himank |
| D51 | 2026-12-22 | **Bundle the Mermaid library (MIT) to draw Mermaid diagrams.** It is the one third-party component in the shipped app, an explicit exception to D1's "own every layer", chosen over writing a Mermaid renderer from scratch (far more work, and fewer diagram types drawn correctly). Conditions, per W8: version pinned, SHA-256 and license recorded, security advisories checked at pin time, `securityLevel: 'strict'`, and output shown only as an image. The model card must name it. | Himank |
| D52 | 2026-12-22 | **Gate G6 signed off for the student app.** It covers W8 Revision 1, serving on 127.0.0.1 only, after Rook's two attack rounds: H1 (Mermaid labels reaching the live page) fixed by a sandboxed frame; M1 and M2 fixed; 75 access checks, the prompt suite, and test 8 in real Chromium all pass. Carried to G5, not blocking: Mermaid drawing is verified only in Chromium (it falls back safely in the in-app browser pane), and Firefox and Safari are untested. | Himank |

### Concern recorded with D4 and accepted by Himank

Rook raised this once, before the decision:
- A model we can train from scratch on this Mac (estimated 50–150M parameters) will write fluent, coursework-style text. **Its answers on coding, physics, and multi-step math won't be reliable.** These skills only appear at much larger scale and data than one laptop can provide.
- No LLM should do complex calculations in its weights at any size. The reliable pattern is for the model to write code and have a real engine (Python or SymPy) run it.
- "Design rendering" from a text model means the model writes SVG, matplotlib, TikZ, or Mermaid code and a renderer draws it. Rook's reading is diagrams, plots, and figures, which Himank hasn't confirmed yet.

Himank chose B knowing this. It's an accepted limit, not an open issue.

## Facts (observed)

- **Training machine:** Apple M6 with a 12-core CPU and 12-core GPU, Metal 4, 32 GB of unified memory, and 839 GB of free disk (checked 2026-12-19).
- **Project folder:** `the project root` was empty at the start.
- **Environment:** `.venv` uses Python 3.14.11 with torch 2.15.0, mlx 0.32.5, and numpy 2.5.5. Everything is pinned in `requirements.txt` and was installed with `--exclude-newer 2026-12-12` (no release younger than 7 days). The venv is 910 MB on disk.

### Stage 0 results (measured 2026-12-19)

Setup: a Llama-style decoder (RMSNorm, RoPE, SwiGLU, tied embeddings) with vocabulary 32,768, sequence length 1024, and batch size 8. Each config was timed over 20 steps after 5 warmup steps, and each ran in its own process. Raw rows are in `results/stage0_bench.jsonl`; `python bench/estimate.py` reproduces the table.

| Size | Params | MLX mixed tok/s | PyTorch MPS bf16 tok/s | MLX speedup | MLX mixed peak memory | Days to train on 20 tokens/param (MLX mixed) |
|---|---|---|---|---|---|---|
| XS | 23M | 36,348 | 17,031 | 2.13× | 5.0 GB | 0.15 |
| S | 71M | 15,041 | 6,957 | 2.16× | 7.5 GB | 1.09 |
| M | 110M | 10,846 | 4,960 | 2.19× | 9.2 GB | 2.35 |
| L | 239M | 5,502 | 2,507 | 2.19× | 13.9 GB | 10.06 |

- **Tail:** p90 step time / median was at most 1.12 across all 19 valid runs.
- **One contaminated row:** PyTorch L fp32 (566 tok/s, p90/median 1.75) used 28.6 GB and pushed the Mac into swap. It's swap-bound, not a real throughput number, and is excluded from every conclusion.
- **Mixed vs. pure bf16 in MLX:** within 3% at every size, so the realistic training mode costs nothing.
- **Correctness:** `bench/parity_check.py` loads identical weights into both frameworks. On the CPU, logits match to 2.5e-6 and the 10-step AdamW loss trajectory to 1.4e-5 (PARITY OK).
- **MLX GPU "fp32" is TF32-like:** in MLX 0.32.5, GPU fp32 matmul has about 8e-4 relative error and fused attention about 2e-3. The CPU path is exact (2.5e-6 against float64), and PyTorch MPS fp32 is exact too (2.8e-6). This doesn't affect training, which computes in bf16. It does mean the "MLX fp32" rows aren't true fp32, and any strict numeric reference (for example the W1 C-runtime check at 1e-4) must come from a CPU run. Logs: `logs/stage0_noise_floor.log`.
- **MLX AdamW pitfall:** `bias_correction` defaults to False. With it off, the parity run's loss diverges from PyTorch by up to 2.08 and oscillates. That's why MLX losses in the sweep fell more slowly.

## Estimates (not yet measured)

- **Inference memory** (weights only, params × bytes per weight): 125M ≈ 0.25 GB at fp16, ~0.07 GB at 4-bit. 1B ≈ 2 GB at fp16, ~0.55 GB at 4-bit. The 16 GB target isn't the binding constraint.
- **CPU generation speed:** limited mainly by memory bandwidth, so models in the 100–350M range should feel responsive. Not measured yet.
- **Sustained training speed:** the Stage 0 numbers come from 20-step bursts. Multi-day throughput (thermal throttling, data loading, checkpoint writes) isn't measured. Stage 4 measures it during the first hour of the real run, and the day estimates above should be treated as lower bounds until then.
- **Training past 20 tokens/param:** small models meant for cheap inference usually improve when trained well past 20 tokens per parameter. At the measured rate, MLX mixed reaches 6.6B tokens in 7 days at M size, or 3.3B tokens at L size.

## Plan

| Stage | What gets built | Notes |
|---|---|---|
| 0. Benchmark | A project venv, plus a tiny GPT trained for a few minutes in both PyTorch (MPS) and MLX. Measures training tokens/sec. | **Done 2026-12-19.** Results are under "Stage 0 results" above. The installs total about 222 MB of downloads (torch 132 MB, mlx-metal 77 MB, the rest small). Each download was under 200 MB, but the total was over, and Rook didn't ask first. |
| 1. Data | An openly licensed corpus: FineWeb-Edu, OpenStax textbooks, Wikipedia STEM pages, and permissively licensed code. | Size it, and ask before any download of 200 MB or more. |
| 2. Tokenizer | A hand-written BPE trainer with a vocabulary of about 16–32k. | Judged by compression on held-out coursework text. |
| 3. Model | A hand-written decoder-only transformer (RoPE, RMSNorm, SwiGLU, Llama-style). | Size comes from Stage 0. |
| 4. Training | A resumable training loop that saves checkpoints after every unit of work, logs progress and ETA, and tracks held-out loss. | Runs in the background, writing to a log file. |
| 5. Instruction tuning | A small question-and-answer dataset so the model answers instead of just continuing text. | |
| 6. Runtime | A hand-written C inference engine with int8 quantization that runs on any x86 or ARM CPU. | Needs an Intel or AMD machine (or a cloud VM) to verify. |
| 7. Eval | A fixed bank of college-style prompts, plus held-out perplexity. | The reporting set is never used for tuning decisions. |

## Standard workflow vs. our plan

This is the usual from-scratch workflow, matched against our stages (added 2026-12-19). In the Status column, "Covered" means our plan already has it, "Partial" means it's in the plan but thinner than the standard, and "Missing" means the plan doesn't have it yet.

| # | Standard step | Our stage | Status | Gap or note |
|---|---|---|---|---|
| 1 | Define target and budget: use case, deployment hardware, compute. Measure hardware throughput, then pick the size using compute ≈ 6 × params × tokens and about 20 tokens per parameter. | Goal section + Stage 0 | Covered | Stage 0 is done. Size chosen: M, 110M (D6). |
| 2 | Data: collect, filter, deduplicate, check licenses, remove personal information, and split off held-out validation data first. Usually the biggest share of effort and quality. | Stage 1 | Partial | The plan only lists sources and sizing. It still needs a filtering, deduplication, and personal-data pass, plus a validation split frozen before anything else touches the data. |
| 3 | Tokenizer: train BPE on a corpus sample, then pre-tokenize the corpus into binary token files. | Stage 2 | Partial | Pre-tokenizing into binary shards isn't written down. Add it to Stage 2. |
| 4 | Model: decoder-only transformer (RMSNorm, RoPE, SwiGLU, tied embeddings). Check it can memorize a tiny dataset until loss is near zero. | Stage 3 | Covered | Done in C5: the full 110M model memorized 2,048 tokens (loss 0.008 in 64 steps), and the C runtime reproduced 100/100 tokens from the exported weights. |
| 5 | Pretrain: AdamW, warmup plus cosine learning-rate schedule, gradient clipping, bf16 mixed precision, frequent checkpoints, validation loss tracking. | Stage 4 | Partial | Checkpoints and validation loss are in the plan. The mixed-precision choice is now measured (D5: fp32 weights, bf16 math). The learning-rate schedule and gradient clipping aren't written down yet. |
| 6 | Supervised fine-tuning (SFT) on question-and-answer pairs with a chat template. | Stage 5 | Covered | The chat template format isn't decided yet. |
| 7 | Alignment: DPO or RLHF on preference pairs. Optional. | — | Missing | Not in the plan. Often skipped for small models. Himank to decide whether to add it. |
| 8 | Eval: held-out perplexity, domain benchmarks, reading real outputs, and one reporting set never used for tuning. | Stage 7 | Partial | Reading real outputs isn't written down. Better to build the eval bank early (before Stage 4) so every checkpoint gets scored, rather than leaving it last. |
| 9 | Deployment: quantization (int8 or int4), export format, and a runtime with a KV cache and a sampler. | Stage 6 | Partial | The plan has int8. The KV cache, the sampler (temperature, top-p), and int4 aren't written down. |
| 10 | Iterate: change one thing at a time, compare against the same validation set, and favor data improvements over architecture changes. | — | Missing | No iteration loop or experiment log is planned yet. |

**Typical time split:** data ~40%, debugging and eval ~25%, waiting on training ~20%, model code ~15%.

**References:** Karpathy's nanoGPT, llm.c, and llama2.c.

## Work chunks and tool split (proposed 2026-12-19; Himank confirmed the first Antigravity batch, C2 and C3, the same day)

**Tool split:**
- **Claude Code** keeps the critical path, judgment, integration, and reviews: the benchmark, model, training, and every merge of work.
- **Antigravity** takes self-contained chunks that have a written contract and their own folder, so they can be built in parallel.
- **Rules for both:** one owner per folder. Neither tool edits the other's folder. The shared docs (`PROJECT_NOTES.md`, `CHANGELOG.md`, `FILE_INDEX.md`) are edited only by Claude Code, so Antigravity reports its changes there instead of editing them.

| Chunk | What | Owner | Folder | Depends on | Can run in parallel with |
|---|---|---|---|---|---|
| C0 | Stage 0 benchmark: pick the framework and model size (**done 2026-12-19**) | Claude Code | `bench/`, `results/` | — | C1, C2, C3 |
| C1 | Data pipeline: download (sized and approved first), filter, deduplicate, remove personal data, check licenses, freeze the validation split | Antigravity | `data/` | Himank approves the sources and sizes | C0, C2, C3 |
| C2 | BPE tokenizer: trainer, encode/decode, round-trip tests | Antigravity | `tokenizer/` | Contract T1 | C0, C1, C3 |
| C3 | Eval bank: about 100–200 college-style prompts with reference answers, plus the scoring script. Built before pretraining. | Antigravity drafts, Himank and Claude Code review | `eval/` | Contract E1 | C0, C1, C2 |
| C4 | Pre-tokenize the corpus into binary token files (**script built and tested 2026-12-20**; the run waits on C1 output and gate G2) | Claude Code | `data/shards/` | C1, C2 | C5 |
| C5 | Model plus tiny-dataset memorization check (**done 2026-12-20**) | Claude Code | `model/` | C0 | C4 |
| C6 | Pretraining loop: warmup and cosine schedule, gradient clipping, checkpoints, ETA logging (**loop built and tested 2026-12-20**; the LR sweep and the main run wait on C4 data) | Claude Code | `train/` | C4, C5 | C7 |
| C7 | C inference runtime: loader, KV cache, sampler, int8, then int4 | Antigravity | `runtime/` | Contract W1 (a randomly initialized model is enough to start) | C6 |
| C8 | Instruction fine-tuning (SFT) with a chat template, **including refusal examples and harmless look-alikes (D12)** (**code built and tested 2026-12-20**; the data needs a C8 proposal) | Claude Code | `train/sft/` | C6 | — |
| C9 | Eval runs against every checkpoint, plus reading real outputs (**runner built and tested 2026-12-20** in `evaluate/`; runs wait on real checkpoints) | Claude Code | `eval/runs/` | C3, C6 | — |
| C10 | Review before each milestone: two independent reviews, one for bugs and one for whether the work keeps its promises | Claude Code, independent reviewers | — | each milestone | — |
| C11 | Security protocol S1 (`SECURITY.md`): action items S1-A to S1-H, enforced through gates G1–G6 | Claude Code (S1-F built by Antigravity under a W1 amendment) | across folders, each item in its owner's folder | each gate | all |

**Contracts written before Antigravity starts a chunk.** Each is a short spec in `contracts/`, finalized by Claude Code:
- **T1, tokenizer.** A `Tokenizer` class with these methods:
  - `train(text_iter, vocab_size) -> Tokenizer`
  - `encode(str) -> list[int]` and `decode(list[int]) -> str`
  - `save(path)` and `load(path)` using a JSON file format
  - special tokens `<|bos|>`, `<|eos|>`, `<|user|>`, and `<|assistant|>`
  - `decode(encode(x)) == x` must hold for any UTF-8 text.
- **E1, eval items.** JSONL lines of the form `{id, subject, prompt, reference, scoring: exact|numeric_tol|rubric}`. The numeric tolerance is stated per item. The reporting split stays sealed and is never used for tuning.
- **W1, weight export.** A single binary file with a fixed header (magic number, version, config fields, dtype), then the tensors in a documented order. A Python exporter and the C loader must agree, checked by a test comparing their logits to within 1e-4 on the same prompt.

**First parallel batch (confirmed):** C0 (done 2026-12-19), C2, and C3. Contracts are written in `contracts/T1_tokenizer.md` and `contracts/E1_eval.md`, ready to hand to Antigravity. C1 starts after Himank approves the data sources and download sizes.

## Fit guardrails (requirement from Himank, 2026-12-20)

Himank's requirement: **the model must not overfit or underfit.** These guardrails apply to the chunks named in brackets. **Himank confirmed all of the numbers on 2026-12-20.**

**Against overfitting:**
- **[C1]** Freeze a held-out validation split before any training or tuning.
- **[C6]** At every checkpoint, track training loss, validation loss, and the gap between them. Rising validation loss while training loss falls means overfitting.
- **[C1 / C6]** Keep repeated passes over the corpus at 4 or fewer (published results show little degradation up to there). At the estimated 7.6 GB, training is about one pass.
- **[C1]** Before training, remove any overlap between the training corpus and all 160 eval-bank items, using n-gram overlap. Otherwise the model can memorize eval questions and the scores would be fake.
- **[C8]** Instruction tuning gets its own validation split, 1–3 passes, early stopping on validation loss, and a lower learning rate.
- **[C6]** Weight decay 0.1 and gradient clipping. No dropout during single-pass pretraining.

**Against underfitting:**
- **[C6]** Run a short learning-rate sweep on a small model before the full run.
- **[C6]** If validation loss is still clearly falling when the schedule ends, extend training or adjust the learning rate.
- **Capacity limit:** the model's limited capacity at 110M is the accepted limit from D4. The eval bank measures it per subject; it isn't something tuning can fix.

**Checkpoint judging [C9]:** training loss, validation loss, their gap, and dev-split eval scores. `report.jsonl` is run once, at the end.

## Antigravity agent decisions (reviewed by Rook)

The agents log their own decisions in `<folder>/DECISIONS.md`. Rook reviews each entry against the chunk's contract and records the outcome here.

**Run history:**
- **CLI runs:** two `agy -p` runs at 21:41 and 21:45 IST were stopped before writing any files. The first was stopped for the account switch. The second was stopped because CLI conversations don't appear in the Antigravity app. Logs are in `logs/antigravity/*.run1-interrupted.*` and `*.run2-cli-stopped.*`.
- **W8 student app, run 1 (CLI, stopped):** the other session started it headless with `agy -p` at 21:12:35, with no `--model` (so on the CLI default, not Neon High). Himank asked for it in the app window on Neon High, so the other session stopped it; it exited at 21:36:26. Its partial output (`serve.h`, `web/` with Mermaid, `embed_assets.py`, `web_assets.h`, plus a 518-line uncommitted addition to `xlm.c` with its diff) is kept in `logs/antigravity/W8.run1-cli-stopped/`. `xlm.c` is restored from HEAD, and the tree matches the run's pre-snapshot.
- **W8 student app, run 2:** Rook started it in the Antigravity app at about 21:42 IST (project X, branch main, Gemini Neon High, Auto mode), conversation "Building Student Web App Contract", same contract and rules, told to start fresh and to record the Mermaid version. Rule recorded: Antigravity jobs run in the app window on Neon High, never headless.
- **W8 G6 attack (22:16):** access control, parsing, prompt parity, calculator trust, token handling, and logs all held. **G6 not passed:** H1, Mermaid renders model labels into the live page and only the CSP stops an inline handler. Plus M1 (test 8 can't catch it and silently skips without Chromium) and M2 (18.3 MB generated header). Details are in CHANGELOG. The fix belongs to the runtime lane, and the re-attack is `security/w8_attack/` plus the browser check.
- **W8 G6 re-attack (22:33):** H1, M1, and M2 all fixed and verified (details in CHANGELOG). The security criteria for G6 are met; **sign-off is Himank's.** Open functional item: Mermaid draws in real Chromium (test 8), but not in the in-app browser pane, and Firefox and Safari are untested. Check before G5.
- **C2 tokenizer:** Himank started it in the Antigravity app at about 21:50 IST (model Gemini Neon High, mode Turbo). It finished at 22:01 IST, and Rook verified it the same evening: **accepted**.
- **C7 C runtime:** contract `contracts/W1_runtime.md` written on 2026-12-20. Rook started the agent in the Antigravity app at 12:09 IST (Gemini Neon High, Auto mode). The v1 scope is the loader, forward pass with KV cache, f32 and int8, sampler, and decoding, proven on random weights of the D6 architecture. Encoding text in C is deferred to a later contract. It finished at 12:32 IST, and Rook verified it the same day: **accepted.** Running on x86 is still unverified.
- **C3 eval bank:** Himank started it in the Antigravity app at about 22:10 IST. It finished at 22:26 IST, and Rook verified it the same evening: **verified, not yet frozen.** It's waiting for Himank's review and his answers to the open items below.

### C2 tokenizer (`tokenizer/DECISIONS.md`)

| Agent # | Decision | Rook's verdict |
|---|---|---|
| D1 | Stdlib `re` pre-split pattern: digits split one at a time, a leading space attached to words, `_` kept separate from letters | OK. The claim that every Unicode character round-trips without loss still has to be proven by the round-trip tests. |
| D2 | Incremental BPE trainer with a lazy heap and lowest-pair tie-breaking; **stops early when no pair occurs 2 or more times** | It was a deviation (the vocabulary could silently come out smaller than requested). **The agent fixed it in D8:** training now emits a `UserWarning` with the requested and actual size. Rook confirmed the warning fires. |
| D3 | Encoder with a bounded piece cache; short pieces use a simple loop, long pieces use a linked list plus heap | OK |
| D4 | Canonical single-file JSON; `load` and `decode` reject malformed input; `train` rejects a raw `str` | OK, and it matches the determinism rule. |
| D5 | `unittest` instead of `pytest`, since pytest isn't installed | OK, the contract allows it. |

| D6 | Benchmark corpus: 10 MiB of Python stdlib `.py` files (PSF license), with held-out stdlib files and Postfix docs as test text, plus adversarial inputs. No downloads. | OK. Caveat: both test texts are code or technical docs, not college coursework, so compression on our real corpus is unmeasured until Stage 1. |
| D7 | Cache pieces up to 256 characters, separately from the 64-character heap threshold | OK |
| D8 | Fixes after its own two-track review: the loud early-stop warning, stricter `load()` validation, an unbiased benchmark split, and a disjoint warm-up | OK |

**Process note:** entries D1–D5 share the timestamp 21:50:51 IST. They were logged as a batch, not as each decision was made. D6–D8 have distinct times.

**Rook's independent verification of C2 (2026-12-19, about 22:05 IST).** Everything below was run by Rook, not taken from the agent's report:
- **Agent's tests:** 6 of 6 pass (`.venv/bin/python -m unittest tokenizer/test_bpe.py`, exit 0).
- **Interface:** matches T1 exactly. `vocab_size` is a property, and the 5 special tokens are the last 5 IDs (32763–32767).
- **Training time:** 32k vocabulary on an independent 10.01 MiB stdlib sample takes **0.66 s**, which matches the agent's 0.67 s. The only file I/O in `bpe.py` is `save` and `load`, so there's no hidden caching.
- **Correctness of merges:** compared with a slow, obviously correct BPE Rook wrote (300 KB, 1,500 merges), the merge lists are **identical**. The fast trainer is exact, not approximate.
- **Round trip:** 315 strings Rook wrote (accents, Devanagari, CJK, emoji with zero-width joiners, LaTeX, `\r\n`, control bytes, long runs, random characters up to U+10FFFF) gave **0 failures**.
- **Determinism across processes:** two processes with different `PYTHONHASHSEED` values produce byte-identical saved files.
- **Special tokens:** never emitted by default, and emitted only with `allow_special=True`.
- **Digits:** one token per digit.
- **Early stop:** a tiny corpus warns loudly, giving an actual vocabulary of 263.
- **Held-out encode (1.87 MB):** 18.2 MB/s at 3.44 bytes per token.
- **Scope:** no file outside `tokenizer/` was changed by the agent. The changes in `bench/` and the docs belong to the main session's Stage 0 work and to Rook's doc updates.

**Known limits carried forward:**
- Stdlib `re` splits Unicode combining marks away from their base letters, which hurts compression on accented and Indic text but stays lossless.
- `save()` isn't atomic.
- `pytest` isn't installed; the tests use `unittest`.
- **Integration rule for C4 and C5:** set the model's embedding size from `tokenizer.vocab_size`, never from the requested value.

### C3 eval bank (`eval/DECISIONS.md`)

| Agent # | Decision | Rook's verdict |
|---|---|---|
| D1 | 160 items: text 40, math 40, physics 30, coding 30, design_rendering 20. Difficulty 40/40/20% per subject. Every (subject, difficulty, scoring) cell has an even count so the 80/80 split balances. | OK. Rook recounted it exactly. |
| D2 | All 160 items are original (`source: original`) | OK. No licensing risk. |
| D3 | `numeric_tol` items always carry `tolerance` and `unit`. `unit: ""` means dimensionless. Zero-valued answers get an explicit `abs` tolerance. | OK |
| D4 | Scorer takes the last number but ignores exponents on units, so `m/s^2` doesn't extract `2`. Units must match the stated unit exactly, with no conversions. **A missing or wrong unit scores `incorrect`, not `unscoreable`.** | OK under the contract. Himank should decide whether a bare number on a physics item should count as wrong; it's harsh on a small model. |
| D5 | `verify_refs.py` and a seeded stratified split | Partly. The math and physics checks evaluate expressions the agent typed, which aren't tied to the prompt text. 17 of the 20 text `exact` items are only compared against their own stored answer. **Rook's independent checks below close both gaps.** |
| D6 | 3 compound `unittest` tests, run against dev only | OK. The report split stays out of tests. |
| D7 | Fixes after its own two-track review: a prompt leak in a sealed physics item, unspaced, LaTeX, and markdown number formats, rejecting compound units, and failing closed on a bad `tolerance` | OK |

**Process note:** D1–D6 share the timestamp 22:10:59 IST. They were logged as a batch again.

**Rook's independent verification of C3 (2026-12-19, about 22:30 IST).** Everything below was run by Rook:
- **Agent's checks:** `verify_refs.py` exits 0, and the 3 of 3 scorer tests pass.
- **Numeric answers:** **all 60 recomputed from the prompt text** with Rook's own formulas: 60 of 60 match within tolerance.
- **Exact answers:** **all 46 checked.** Rook read the 20 text, 6 math, and 4 physics items and found them correct. The 16 coding snippets were executed straight from the prompts, with 0 output mismatches.
- **Counts and splits:** bank 160, all IDs unique. Dev 80 and report 80, with 0 overlap; together they make up the bank exactly, and the split items are identical to the bank items. Both splits have the same counts by subject, difficulty, and scoring type. The schema is complete, and all 160 items are original.
- **Scorer probes:**
  - a correct answer with a unit scores correct;
  - a wrong unit scores incorrect (`unit_mismatch`);
  - a bare number scores incorrect (`missing_unit`);
  - no number at all is unscoreable;
  - an `exact` answer in different case still scores correct;
  - rubric items come back `needs_judge` with `score=None`;
  - with no predictions at all, all 80 items are counted as unscoreable, none dropped.
- **Scope:** no file outside `eval/` was changed by the agent.
- **About the sealed split:** Rook read `report.jsonl` items only to check that answers were correct while the bank is being built. No model outputs exist yet, so no decision has used the report split.

**Known limits and choices waiting for Himank before freezing:**
1. **Exact matching is strict on punctuation and apostrophes.** "Maya wrote the report" without the final period scores incorrect, and so does the curly apostrophe in `can’t`. Options: keep strict, or also normalize the trailing period and curly quotes.
2. **A bare number on a physics item scores incorrect** (D4).
3. **Symbolic `exact` math items** (math-0015, 0031, 0032) depend on exact spacing. Keep them, or make them more lenient.
4. **The matplotlib reference answers are only syntax-checked.** matplotlib isn't installed, so they're never rendered.
5. **The design-tool mix differs between splits:** dev has 3 SVG, 3 matplotlib, and 4 Mermaid; report has 4, 4, and 2.
6. **The subject key is `design_rendering`,** and dimensionless units use `unit: ""`.
7. **All 54 rubric items need a judge.** None exists yet; that's still to be planned.

### C7 C runtime (`runtime/DECISIONS.md`)

| Agent # | Decision | Rook's verdict |
|---|---|---|
| D1 | The weights dict uses flat keys (`tok_emb`, `layers.{i}.wqkv`, …), and `ref_forward.py` has the interface `forward(weights, ids)` | OK |
| D2 | Tensors on 64-byte boundaries; int8 stores all scales first, then values; the file size is validated strictly | OK. Rook's own reader confirms it byte for byte. |
| D3 | `.vocab` sidecar file (`XLV1`): a 16-byte header, an offsets table, then the token bytes | OK. Not in W1 before; now part of the format. |
| D4 | Command line per W1, plus `--vocab`, `--threads`, and `--bench`; a deterministic SplitMix64 random generator; the logits dump is raw f32 `[positions × V]`; the output head is skipped for intermediate prompt positions | OK. The extra flags are additions, not changes. |
| D5 | KV cache stored contiguously per head; RoPE tables precomputed; the two SwiGLU gate matrices processed together | OK |
| D6 | Portable C11 matrix kernels; the int8 path converts weights to f32 instead of doing int8×int8 math | OK. Trades int8 speed for accuracy. |
| D7 | A persistent thread pool; a single-threaded build with `-DXLM_NO_THREADS` | OK. That build matches numpy too. |
| D8 | Text output keeps valid UTF-8 and replaces invalid bytes with U+FFFD | OK |
| D9 | An ARM NEON fast path behind a guard, with a portable fallback (`-DXLM_NO_SIMD`) | OK. Allowed by W1 because the fallback exists and Rook tested it: the portable build matches to 2.6e-6. |
| D10 | Fixes from its own two-track review: NaN-safe sort, a tighter ARM guard, a bounded walk through the file layout, `strtof` range checks, and double-precision sampling | OK |

**Rook's independent verification of C7 (2026-12-20, about 12:40 IST).** Everything below was run by Rook:
- **Builds:** rebuilt from source in 4 variants (default, `NO_SIMD`, `NO_THREADS`, and both), all warning-free under `-Werror`. The portable path also **cross-compiles for x86-64** without warnings. **It hasn't been run on x86:** Rosetta isn't installed on this Mac, so real x86 behavior and speed are unverified until we have an Intel or AMD machine.
- **Agent's tests:** 6 of 6 pass in 4.3 s, including the ASan/UBSan malformed-file test.
- **Format:** Rook wrote an independent `.xlm` reader from W1 alone and ran it on weights Rook generated. Header fields, zero padding, 64-byte alignment, and the exact file length (440,478,976 bytes for f32, 117,058,816 for q8) all check out. The f32 tensors are bit-exact, and the int8 scales and values match Rook's own `max|w|/127` formula.
- **Parity:** Rook wrote an independent float64 forward pass from W1, using **non-unit norm weights** (the agent's tests only used 1.0). Over 60 positions, the C runtime matches it to **≤ 2.6e-6** in f32 and **≤ 1.44e-6** in int8, across all 3 builds (the limit is 1e-4).
- **int8 vs f32 on Rook's weights:** minimum cosine similarity 0.999505 (the threshold is 0.999). Top-1 agreement is 96.7%, with 2 of 60 positions flipping; the agent reported 100% on its own weights. Random weights give nearly flat logits, so top-1 flips easily here; it needs re-checking on trained weights.
- **Speed spot-check** (whole process including loading, best of 3, 200 decode steps): f32 runs at 192 tok/s on 1 thread and 228 on 8; int8 at 160 on 1 thread and 322 on 8. That's consistent with the agent's per-step figures of 207, 239, 162, and 337.
- **Scope:** no file outside `runtime/` was changed by the agent. The other changes in that window (contract D1, `proposals/`, `requirements.txt`, and the docs) belong to the main session's data work.

**Known limits carried forward:**
- x86 hasn't been run.
- There's no AVX2 path, so int8 on x86 will run at the portable speed.
- The prompt is processed one token at a time.
- int8 math converts weights to f32 instead of using int8 dot products.
- Big-endian hosts are refused.
- Text encoding in C still needs its own contract.
- Before this file is used for trained weights, the W1 contract should absorb the `.vocab` sidecar format (D3).

### C5 model (done 2026-12-20, by Rook)

- **Code:** `model/config.py` (D6 and TINY configs), `model/model.py` (MLX GPT with parameter names that mirror W1, mixed precision, AdamW with `bias_correction=True` and betas 0.9/0.95), and `model/weights.py` (straight rename to and from W1 weight dicts). Init: N(0, 0.02), with residual projections at N(0, 0.02/sqrt(2L)) (the GPT-2 scheme).
- **Tests:** `model/test_model.py`, 3 compound tests, all passing in 2.7 s:
  - D6 has exactly 110,119,680 parameters, W1 names and shapes match, init loss is within 0.3 of ln V, and the model is causal.
  - MLX vs `runtime/ref_forward.py`: 2.4e-7. MLX vs the C runtime: 7.2e-7. Both use non-unit norm weights; tolerance is 1e-4.
  - A mixed-precision training step works, and the weights stay fp32.
  - Planted bugs (w1/w3 swapped, q/k rows swapped) produce differences of 1.45e-2 and 4.2e-3, so the seam check catches them.
- **Memorization check** (`python -m model.memorize`, results in `results/c5_memorize.json`): the full D6 model on 8×256 tokens of project docs went from loss 10.54 to 0.008 in 64 steps (17 s), with 99.76% teacher-forced accuracy. After export, the C runtime greedily reproduced 100/100 tokens exactly. PASS.
- **Corrections during the run:**
  - The first target (loss < 0.05) gave 98.97% accuracy, below the 99% bar. I raised the bar by tightening the target to 0.01; I didn't lower the accuracy threshold.
  - The throwaway 2048-entry tokenizer's `.vocab` was correctly refused by the runtime because it didn't match the model's 32768 entries.
  - A stale `.vocab` from an earlier run was then auto-discovered by the runtime. The script now removes stale sidecars, and the security finding is added to S1-E.

### C4 pre-tokenizing (script built 2026-12-20, by Rook)

- **Code:** `prep/pretokenize.py` with the mix in `prep/mix_d7.json` (the D7 shares, OpenStax at 3 passes per D17). It reads C1's `data/clean/<source>/{train,val}/part-*.jsonl.gz` and writes xtok1 shards to `data/shards/`, along with the tokenizer, `manifest.json`, and `REPORT.json`.
- **Stages** (all resumable, settings pinned in `plan.json`):
  1. **scan:** a fixed random order per document, a hash of the seed and ID, independent of C1's val split.
  2. **tokenizer:** the final 32,768-entry BPE, trained on a 200 MB sample of **train documents only**, by share.
  3. **encode:** in parallel, only as much text as each target needs, plus a 10% margin, with extra rounds if the estimate falls short.
  4. **write:** each source takes documents up to share × 2.2B tokens. Val gets 5M tokens at the same shares, shuffled so any prefix is a mix. The output is written to a temporary folder and renamed into place, and an existing output is never overwritten.
- **Fail-closed:**
  - a source short of its target stops the run; `--allow-shortfall` accepts it, and that's recorded in the manifest;
  - duplicate IDs, a missing source, a tokenizer that ends up smaller than requested, a failed round-trip check, or any doc in both train and val all stop the run;
  - text that isn't valid UTF-8 is counted in the report.
- **Tests:** `prep/test_pretokenize.py`, 3 compound tests, all passing in 2.2 s:
  - each source lands within one document of its target (fixture shares 0.449, 0.200, 0.149, 0.101, 0.070, 0.031);
  - decoded shards equal the source text exactly, train and val are disjoint, and C6's loader reads the output;
  - stopped-and-resumed runs and 1-vs-2-worker runs give byte-identical shards;
  - changed settings, overwriting, shortfall, duplicates, and a missing source are all refused, and the tokenizer sample never includes val docs.
- **Speed** (measured on Python source code, not coursework, so to be re-measured on real data; `logs/c4_tokenizer_speed.log`):
  - training the tokenizer on 76.7 MB takes 3.5 s;
  - encoding runs at 23 MB/s on 1 process and 76 MB/s on 8, at 3.52 bytes per token;
  - estimated time for the whole run: minutes, not hours.
- **Before it runs on real data:** C1 output, plus gate G2 (C1 verification and the poisoning scan S1-B).

### S1-B poisoning scan (built 2026-12-20, by Rook)

- **Code:** `security/poison_scan.py`. Run with `.venv/bin/python -m security.poison_scan --shards data/shards --out <dir>`. C4 now records `train_spans` in its manifest, which gives each source's position and repeat pass, so planned repeats like OpenStax's second pass don't count as cross-document repetition.
- **What it reports:**
  - passages (token 13-grams) found in 20 or more distinct documents, with exact document counts, sources, and decoded text;
  - per-document repetition and rare-character rate (tokens 128–255), as p50, p99, and max per source, plus the 50 worst documents for each.
  - These are observations for review, not a verdict.
- **Method:** a count sketch that only overcounts (so it can't miss anything) picks candidates, then a second pass counts them exactly. No 13-gram may span a document boundary.
- **Tests:** `security/test_poison_scan.py`, 3 compound tests, all passing in under 0.1 s:
  - a passage planted in 25 docs across 2 sources is reported exactly; ones below the threshold or only in a repeat pass are not;
  - the results match a brute-force count exactly, whatever the chunk size and even with a 64-bucket sketch;
  - the anomaly lists find the planted documents, and a tampered shard is refused.
  - **Planted bugs:** scanning repeat passes was caught. Letting 13-grams span document ends was missed at first, because the fixture had no repeats across boundaries; I added that case, and now it's caught.
- **Scale** (`logs/s1b_scale.log`): 200M random tokens in 201 s with 6.9 GB peak memory and 0 false repeats. A linear estimate for 2.2B tokens is about 37 min.
- **Gate (D14, confirmed by Himank):** S1-B runs on C4's output, because that's exactly what the model trains on, and its review is part of G3 (before C6). G2 keeps C1 verification and the personal-data sample review.

### C6 training loop (built 2026-12-20, by Rook)

- **Code (`train/`):**
  - `shards.py`: the `xtok1` token shard format that C4 must write. Raw uint16 files plus `manifest.json` with each shard's token count and SHA-256. Reading fails closed on any size, hash, or token-range mismatch.
  - `data.py`: one pass visits every 1,025-token window exactly once, in an order fixed by (seed, step), so a resume needs no saved RNG state. The validation set is fixed.
  - `checkpoint.py`: atomic checkpoints with `SHA256SUMS`, verified before every load (S1-C). Rotation keeps the last N, and weights-only snapshots are kept for C9.
  - `train.py`: warmup plus cosine, clipping 1.0, AdamW (bias correction on, weight decay 0.1 on matrices only, never on norm weights), gradient accumulation, and mixed precision.
  - Logging: progress and ETA on stdout, with every metric in `metrics.jsonl`. Validation loss and the train/val gap at each eval (fit guardrails). `summary.json` flags whether validation loss is still falling at the end.
  - It fails closed on a non-finite loss, on more than `max_epochs` (4) passes, and on a changed config or data manifest at resume.
- **Tests:** `train/test_train.py`, 3 compound tests, all passing in 2.0 s:
  - shard tamper and range checks, and exactly-once coverage per pass;
  - a run interrupted at step 6 and resumed ends **bit-identical** to an uninterrupted run, a tampered checkpoint is refused (naming the one that verifies), a leftover `.tmp` is ignored, and a config change is refused;
  - on Markov-chain data, validation loss falls from 6.24 to 1.58, against a floor near ln 4 = 1.39.
  - Planted bug: shifting the data position by one after resume breaks the bit-identity check, so the test catches it.
- **Full-size smoke run** (D6, synthetic tokens, real config: 32 × 8 × 1024 = 262,144 tokens per step):
  - **10,396 tokens/s median** (min 10,201, max 10,613, over 8 steps), about 4% below the Stage 0 benchmark;
  - peak memory 10.7 GB;
  - checkpoints are 1.32 GB (0.44 GB weights plus 0.88 GB optimizer state);
  - resuming from step 6 at full size verified and continued correctly.
- **Updated time for the D6 run:** 2.2B tokens at 10,396 tokens/s is **about 2.45 days**. That's still a lower bound: heat throttling over days isn't measured.
- **Defaults I chose, not yet decided by Himank** (`train/configs/m110.json`):
  - lr 6e-4 is a **placeholder** until the LR sweep on real data;
  - 262,144 tokens per step, which gives 8,392 steps;
  - warmup 200 steps, minimum lr 10% of peak;
  - checkpoints every 100 steps (about 42 min), validation every 250, weight snapshots every 1,000.
- **LR sweep tooling (built 2026-12-20):** `train/sweep.py` with the plan in `train/configs/lr_sweep_m110.json`.
  - **How it works:** one short run per learning rate (a separate process each, resumable), with the same model, batch, and schedule shape as the main run. Then the top learning rates are rerun with extra seeds.
  - **Selection rule:** the lowest mean validation loss wins. If the runner-up is within one standard deviation and has a lower learning rate, the lower one is recommended. A winner at either end of the range gets no recommendation, and the report says to extend the range.
  - **Failures:** a diverged run is recorded and the sweep carries on. Any other failure stops it.
  - **It never edits `m110.json`;** it prints the line to change.
  - **Tests:** `train/test_sweep.py`, 2 compound tests, both passing in 1.8 s. They cover the selection rule (middle winner, edge, tie within one std, diverged), plus an end-to-end run on TINY: lr 3e-3 beats 3e-5 (val 4.16 vs 6.22), 1e30 is recorded as diverged, a second seed confirms the winner, a relaunch reuses every run, and a non-divergence failure stops the sweep.
  - **Default plan, approved by Himank (D15), to launch after C4 and G3:** 5 learning rates (2e-4 to 3.2e-3, each double the last), 100 steps × 262,144 tokens each, plus the top 2 rerun with 2 more seeds. That's up to 9 runs, **estimated at 6.3 h or more** from the measured 10,396 tokens/s, using about 16 GB of disk (a 1.3 GB checkpoint plus a 0.44 GB snapshot per run).
  - **Caveat:** each sweep run is 84 times shorter than the main run, and short sweeps tend to favor somewhat higher learning rates. The tie rule leans lower to partly offset this.
- **Still to do in C6:** run the sweep, then the main run. Both need C4 shards and gate G3.

## Security protocol (S1)

The full protocol is in `SECURITY.md` (D11). Gates, each checked by Rook before work moves on:

| Gate | Before | Status |
|---|---|---|
| G1 | Starting the C1 download | **Passes:** D1 confirmed, files pinned by hash, TLS verification on, 10 GB cap |
| G2 | Starting C4 | **Passes 2026-12-20 21:45 IST** (other session's independent check of all 3.03M C1 docs: counts and bytes exact, 0 wrong-split docs, 0 eval contamination left; personal-data leftovers 74 → 1.8 per 10k docs, reviewed). Eval bank frozen 21:36 (D19, `eval/FROZEN.json`; Rook re-checked the hashes and read-only bits). |
| G3 | Starting C6 pretraining | **Passes 2026-12-20 23:34 IST** (signed off by Himank). Poisoning scan reviewed by Rook and Himank (`security/reports/c4_scan/REVIEW.md`); essay-mill ads removed (D27) and the filtered shards rescanned clean. Hash-pinned dependencies (S1-A, lock matches venv), checkpoint hashing (S1-C), `.gitignore` (S1-D). |
| G4 | Running model-written code in C9 | **Not applicable (D30).** The sandbox is built and verified (S1-G) but deliberately unwired: no eval item runs model-written code. Reopens the moment one does. |
| G5 | Sharing the model | Waiting: runtime header limits, `--sha256`, and no vocab auto-discovery (S1-E) are **done**, and fuzzing (S1-F) is **done**. Still needed: a signed release and model card (S1-H), the AVX2 `--selftest` on real x86, a pre-push secret scan, and `/security-review` |
| G6 | Any network exposure | **Passes 2026-12-22 22:34 IST** (signed off by Himank, D52) for `xlm --serve` on 127.0.0.1 only (W8 Rev 1). Any other exposure (LAN, public host) needs a new gate. |

**Findings recorded while writing S1:**
- `eval/verify_refs.py` runs reference code with plain `exec()`. That's acceptable only for references we wrote.
- The C runtime sizes its memory from header fields with overflow-checked math but **no upper limits**. S1-E fixes this. **Fixed by W2 (2026-12-20)**. Rook's own probe: 3 oversized-header files were refused before allocation (1.4 MB peak).

## Open questions

- **Scaling up after the first M run (deferred by Himank, 2026-12-20):** either L, 239M at 20 tokens/param (about 10 days), or M trained longer (about 7 days, 6.6B tokens). Decide once the M run, its eval baseline, and the runtime are in hand.
- **Corpus size needed:** about 7.6 GB of text for 2.2B tokens. That's an estimate: it uses the C2 tokenizer's 3.44 bytes/token, which was measured on code and technical docs, not coursework.
- **Inference runtime:** the plan defaults to a hand-written C engine. Himank hasn't confirmed this over GGUF export with llama.cpp, or doing both.
- **"Design rendering":** Rook reads it as diagrams, plots, and figures written as code and then rendered. Himank hasn't confirmed this.
- **Tools under B:** whether the model calls a calculator or Python sandbox and a renderer. This isn't decided.
- **Data sources:** `proposals/stage1_data.md`. The mix was approved 2026-12-20 (D7): FineWeb-Edu 45%, Cosmopedia v2 20%, FineMath-4+ 15%, code 10%, Wikipedia 7%, and OpenStax 3%, for about 7.8 GB of downloads. Code source: Stack-Edu Python (D8). Non-commercial text acceptable (D9), so all OpenStax books are kept. All Stage 1 data decisions are settled.
- **x86 test machine:** what we'll use to verify Stage 6.

## Progress tracker

- **Run** `.venv/bin/python tools/progress.py` to regenerate `PROGRESS.md` and `PROGRESS.html` (percentage tiles per area, gates, known time ahead) from `progress.json`. Update `progress.json` and rerun whenever a deliverable finishes.
- **Method:** each entry is one concrete deliverable, done only when finished and verified. Percentages count deliverables (rounded down), not effort or time; most wall-clock time is still ahead.
- **Fail-closed cross-checks:** the script refuses to render if a chunk C0–C11 has no entry, or if an S1 action item's or gate's status disagrees with `SECURITY.md` or the gate table here. On its first run, this caught S1-C, which was built in C6 but not marked done in `SECURITY.md` (now fixed).

## C8 fine-tuning code (built 2026-12-20)

- **Code:** `train/sft/template.py` and `train/sft/sft.py`, with the config placeholder `train/sft/configs/m110_sft.json`. The data and learning rate wait on the C8 proposal.
- **Chat template** (a technical choice using the tokenizer's existing special tokens, open to Himank's override): `<|user|>\n{text}\n<|assistant|>\n{answer}<|eos|>`. The loss covers only the answer and its `<|eos|>`. Message text is encoded with special tokens disabled, so typing `<|assistant|>` can't fake a role.
- **Guardrails:** the base snapshot is hash-verified; at most 3 passes; early stopping on validation loss, keeping the best snapshot; conversations longer than seq are refused unless explicitly allowed, then listed; resume is bit-identical.
- **Tests:** `train/sft/test_sft.py`, 3 compound tests, passing in 2.3 s. TINY learns 24 of 24 Q→A pairs, and all 24 answers end with `<|eos|>`. 5 planted bugs are caught (loss on all tokens, role injection, resume off by one, skipped base hash check, `<|eos|>` not trained).
- **C9 now has `--format chat`** for fine-tuned runs (template prompt, reference plus `<|eos|>`, generate to `<|eos|>`), with an independent reference-loss test.

## Export pipeline (built 2026-12-20)

- **Code:** `export/export_model.py`. A snapshot (hash-verified) becomes `tokenizer.vocab` plus `model_f32.xlm` and `model_q8.xlm`, with the vocab's SHA-256 bound in the header (S1-E).
- **Parity gate** against MLX fp32 on CPU, using plain and chat probe prompts. f32 needs max |logit diff| ≤ 2e-3 with top-1 identical; q8 needs min cosine ≥ 0.999 (the runtime's own bar); greedy runtime tokens must match MLX. `MANIFEST.json` is written only after every check passes.
- **Tests:** `export/test_export.py`, 2 compound tests. On TINY: f32 max diff 2.15e-6; q8 min cosine 0.999998 with 100% top-1; the runtime refuses a different vocab; a 5% weight corruption is caught (diff 0.71) and leaves no manifest.
- **Runtime finding (sent to the runtime owner):** `xlm` doesn't stop generating at `<|eos|>` and has no chat-template input. Both are needed for a usable chat tool on a CPU machine.

## C9 checkpoint eval runner (built 2026-12-20)

- **Code:** `evaluate/checkpoints.py`. It's in `evaluate/` because `eval/` belongs to contract E1. Each training run now also saves `model_config.json` for it.
- **Per snapshot:** it checks the snapshot's SHA-256 before loading, then measures (1) the reference answer's loss given the prompt, per subject (this moves even before instruction tuning), and (2) a greedy first-line answer scored by `eval/score.py`. Rubric items come back as `needs_judge`, with the prediction kept for reading. Prompt format: `Question: …\nAnswer:`.
- **Outputs:** `eval/runs/<run>/<items>/` holds per-step JSONL and a `summary.md` that joins train and val loss.
- **Guards:** items from the sealed report split are refused unless `--final-report` is given, and its use is recorded. A prompt longer than max_seq is reported as unscoreable, not dropped. Steps are reused only when the snapshot, tokenizer, and items hashes all match.
- **Tests:** `evaluate/test_checkpoints.py`, 2 compound tests, passing in 1.1 s. 3 planted bugs (skipping the hash check, allowing the sealed split, scoring loss over prompt tokens) are all caught. The third was missed at first, so the test now recomputes the reference loss independently.
- **No code execution:** C9 doesn't run model-written code, so the sandbox (S1-G, gate G4) isn't needed yet.

## Next step

The LR sweep (D15 + D22) is running: started 23:35, 9 runs of 100 steps, on track for about 06:20 IST.
Himank approves the learning rate it recommends before the 2.45-day main run (C6).

Waiting on Himank: the GitHub repo (D25) and his OK to push, which is all that blocks the x86 and
Windows CI run (W5 itself is built and accepted on macOS).
In flight elsewhere: S1-G in Antigravity under contract X1 (sandbox for running model-written code);
the other session attacks it before gate G4 opens, and only then does Rook wire it into `evaluate/`.
Done and cleared: A1's authored C8 data (both sessions verified it; `sft_data/authored/MAIN_VERIFICATION.md`).
Not started: the main run (C6), C8 fine-tuning, C9 on real checkpoints, the final export, the signed
release and model card (S1-H), and the pre-ship review (C10).

### X1 sandbox: Rook's attack round (2026-12-21 ~00:45 IST). **Held, with 1 gap; G4 stays closed**

- The agent's suite: 26/26 pass in 13.8 s. Scope: only `sandbox/` written (other changes are the main session's).
- **Rook's 26 independent attacks, all held:**
  - files: a canary in the real home dir, `listdir(~)`, the sealed `eval/report.jsonl`, `/etc/master.passwd`, writes to `/tmp` and `~/Library`;
  - network: localhost HTTP, the mDNSResponder Unix socket, UDP to 8.8.8.8, IPv6, binding a port;
  - processes: `execv` of `/bin/sh` and `osascript`, `ctypes` `system()`, `posix_spawn`, `open` URL, signalling the parent and pid 1;
  - environment dump (only `HOME`, `LANG`, `PATH`, `TMPDIR` visible);
  - 20 MB stderr, 50 MB stdin, a thread outliving `main` (killed at timeout), a fast 3 GiB fill (killed by the RSS watchdog in 0.17 s), and matplotlib reading the home canary.
- **Gap:** no total disk cap. Files under the 8 MiB per-file limit wrote 3 GB in 0.65 s, so about 20 GB is possible in a 5 s run (deleted afterward). Addendum 1 in `contracts/X1_sandbox.md` asks for a 256 MiB work-dir cap, plus cleanup of one stray 4 KB test folder. Not yet sent: Himank had an unsent draft in that Antigravity conversation's message box, and Rook left it untouched.

### X1 sandbox Addendum 1: Rook's retest (2026-12-21 ~00:50 IST). **ACCEPTED; S1-G done, G4 can open once the main session wires it into `evaluate/`**

- The agent's suite: 29/29 pass in 14.4 s, including the new disk tests. 7 MiB files are killed by the disk watchdog at a measured peak of 266 MiB. 10 GiB sparse truncates are stopped by the 8 MiB file-size limit. Nesting and hard-link tricks are killed. The stray `TMPDIR` folder is gone (0 left).
- Rook's 26 attacks still all hold. The 3 GB many-file fill is now killed in 0.09 s.
- **Known bound (documented, not blocking):** deleting files while keeping them open hides them from the watchdog. Rook measured 427 MiB held that way, stopped at 61 files by the 64-open-file limit. The worst case is therefore 64 × 8 MiB = 512 MiB, released when the process is killed at its timeout.

### W5 on real x86 hardware: Rook's check of CI run 50668866287 (2026-12-21 ~01:05 IST). **x86 and Windows VERIFIED**

- Read from GitHub by Rook:
  - both jobs `success` (Linux 16 steps, Windows 14), 0 skipped;
  - `--selftest` reports `backend=avx2+fma` PASS on the AMD runner (f32 1.144e-05, q8 3.052e-05, q4 3.815e-05), and the portable builds are bit-exact;
  - the tested commit `ab1927a` has the same tree (`ce246b5`) as the current head `5eca39f`;
  - the head commit carries no AI attribution (Himank's rule for this repo).
- Minor: `xlm_clang_asan` builds without `-mavx2`, so only the gcc sanitizer build exercises the AVX2 path under ASan/UBSan.
- **New, not yet pushed:** `runtime/rss_check.py` measures peak RSS on the full-size D6 model (random weights, q8/q4 at group size 64, 1-token and 1000-token runs). On the Mac: q8 118.19 / 185.67 MiB, q4 65.69 / 133.19 MiB, matching REPORT.md 2.2 within 0.5 MiB. A new Linux CI step runs it on the gcc AVX2 and portable builds and fails above 1 GiB. Windows has no `/usr/bin/time`, so the script refuses there and Windows memory stays unmeasured.

### x86 peak memory measured (CI run 50669739373 on `694be4f`, 2026-12-21 ~01:20 IST)

- Full-size D6 model (random weights), Linux x86-64 AMD runner. gcc AVX2: q8 115.57 MiB short / 185.29 MiB at 1000-token context; q4 63.05 / 132.69 MiB. Portable is within 0.2 MiB. The Mac gives 118.19 / 185.67 and 65.69 / 133.19. **The 16 GB target holds on x86 with about 85× headroom.** Windows memory remains unmeasured.
- CI warning: the three pinned actions target Node.js 20, which GitHub is deprecating, and the runners force them to Node 24 for now. Bumping checkout, setup-python, and upload-artifact to Node-24 releases is a follow-up; it changes nothing functional today.

### GitHub pushes (2026-12-21 ~01:35 IST, Himank: "push all the files to github as they get approved or pass the tests")

- Pushed `694be4f..73991d6` to `himank09/Project_X_llm` `main`: sandbox and eval code; A1 authored data; model, train, prep, export, evaluate, security code; docs and contracts. Gates: 14 suites (98 tests) rc 0, plus a privacy scan (paths, username, emails, key patterns, the work-account name), a size check (6.3 MB), and an eval-leak scan (8-word overlap with the bank).
- **Held back:**
  - `eval/REPORT.md` quotes 48 eval prompts, 8 of them sealed;
  - `eval/verify_refs.py` hardcodes two eval matrices, one sealed;
  - `sft_data/authored/heldout_*.jsonl` is C9's held-out safety set;
  - the main session's in-progress C8 files under `sft_data/`.
- CI only runs on runtime paths, so the Python code was verified by the local suite run, not by CI.

### W7 verified on real Windows (CI run 50671490450 on `84ef9d0`, 2026-12-21 ~01:25 IST)

- Full D6 model: Windows AMD64 q8 116.93 / 186.71 MiB and q4 64.43 / 134.21 MiB (short / 1000-token context). The portable build is within 0.6 MiB. Linux in the same run: 115.44 / 185.36 and 63.0 / 132.82. Mac: 118.17 / 185.67 and 65.69 / 133.2. **The 16 GB target is now measured on all three OSes; peak is under 190 MiB everywhere.**
- Python CI (new): 9 of 10 suites passed on the first full run. The sandbox suite refused because CI had no project `.venv`, and the sandbox pins that interpreter by design. CI now builds `.venv` and runs every suite through it; a clean-clone check with a fresh venv passes (1 skip). The 4 NOT_RUN suites still need skips from the main session.

### Overnight oversight summary (Rook, 2026-12-21, written 08:50 IST)

- **CI:** run 50720164518 on `80e458a` passes all 14 Python suites (0 failed, none left out). The stand-in bank (`tools/eval_fixture.py`) and the tracked `data/pipeline/` let the last 4 suites run in a public clone. The runtime x86 workflow is green, with Windows peak memory measured.
- **LR sweep checked independently:** the means and stds in `runs/lr_sweep/sweep.md` match the 9 run summaries. The sweep used its own 10-step warmup, so every run reached its target rate within its 100 steps. 4e-4 (6.226 ± 0.012, 3 seeds) beats 8e-4 (6.290 ± 0.038, 3 seeds) by more than either std.
  - Caveat: every rate lands within 0.12 of each other at 26M tokens, and the single-seed curve isn't monotonic (3.2e-3 single seed 6.312 beats the 8e-4 mean). At 100 steps the signal is weak, so the ranking among the single-seed rates is close to noise. Applying an LR is Himank's decision (D15).
- **Held for Himank:**
  - approving the learning rate;
  - bumping the three CI actions to their Node-24 major releases (checkout v7.0.1, setup-python v7.1.0, upload-artifact v7.0.2; dependency changes need his decision);
  - whether to purge the sealed-item descriptions from git history.
