# Stage 1 Data Proposal (draft for Himank's approval)

**Drafted:** 2026-12-20 12:09 IST by Rook. **Status:** approved 2026-12-20 12:15 IST. Mix and download (D7), code source Stack-Edu Python (D8), non-commercial text acceptable (D9). Nothing has been downloaded yet.
**Builds:** chunk C1 (data pipeline, `data/`, owned by Antigravity under the chunk plan).
**Target:** about 2.2B training tokens for model M, 110M parameters (D6: 20 tokens per parameter), plus a frozen validation split.

## What's being decided

1. Approve the sources and the mix below, for about **7.8 GB of downloads** (6.0 GB estimated need plus 30% headroom for filtering losses).
2. Choose the code source (see "Code: the one hard choice").
3. Decide whether non-commercial (NC) licensed text is acceptable. This depends on whether the model might ever be used commercially (see "OpenStax licensing").

## Proposed mix

Shares are Rook's proposal, chosen for the college-coursework domain. They're untested, and Stage 4 validation loss and dev-split eval scores are what check them.

| Source | Hugging Face ID | What it is | License | Share | Tokens | Est. download |
|---|---|---|---|---|---|---|
| FineWeb-Edu | `HuggingFaceFW/fineweb-edu`, config `sample-10BT` | Web pages that a classifier scored as educational (score 3+) | ODC-By 1.0, plus Common Crawl terms of use | 45% | 0.99B | ~2.8 GB |
| Cosmopedia v2 | `HuggingFaceTB/smollm-corpus`, config `cosmopedia-v2` | Synthetic textbooks, blog posts, and stories written by Mixtral-8x7B | ODC-By (corpus card) | 20% | 0.44B | ~1.3 GB |
| FineMath-4+ | `HuggingFaceTB/finemath`, config `finemath-4plus` | Math explanations and worked problems from the web, in Markdown and LaTeX, the higher-quality tier | ODC-By 1.0, plus Common Crawl terms of use | 15% | 0.33B | ~0.6 GB |
| Code | see below | Python, filtered for educational value | depends on the choice | 10% | 0.22B | ~0.8 GB |
| Wikipedia (English) | `wikimedia/wikipedia`, config `20231101.en` (slice) | Encyclopedia articles | CC BY-SA 3.0 and GFDL | 7% | 0.15B | ~0.4 GB |
| OpenStax textbooks | `crumb/openstax-text` | Real text of 76 OpenStax college textbooks | **Mixed; see decision 3.** The uploader declares CC BY 4.0, but OpenStax's own catalog lists most core titles as CC BY-NC-SA. | 3% | ~32M unique, used for 2 passes | 0.09 GB (whole) |
| **Total** | | | | 100% | **2.2B** | **~6.0 GB (7.8 GB with headroom)** |

**Why this mix:**
- **FineWeb-Edu** is the backbone of fluent, explanatory English. A deduplicated version of it is part of `smollm-corpus`, the corpus Hugging Face published for its small SmolLM models.
- **Cosmopedia v2** gives textbook-style structure: definitions, examples, and step-by-step exposition.
- **FineMath-4+** gives worked math with real notation, which is the closest thing to coursework problem-solving available at scale.
- **OpenStax** is the most on-domain source: real physics, chemistry, biology, math, and economics textbooks. It's small, so it gets 2 passes, which stays within the guardrail of at most 4.
- **Code** is there for the coding part of the domain. **Wikipedia** adds factual coverage.

**How the sizes were estimated** (estimates, not measured):
- **FineWeb-Edu:** `sample-10BT` is 28.52 GB of parquet for about 10B GPT-2 tokens, so about 2.85 GB per billion tokens. The same rate is assumed for Cosmopedia v2 and Wikipedia, whose cards give no token counts.
- **FineMath-4+:** 18.37 GB for 9.6B Llama tokens, so about 1.9 GB per billion tokens.
- **Code:** raw text at our tokenizer's measured 3.44 bytes/token.
- **Tokenizer differences:** each card counts tokens with a different tokenizer (GPT-2, Llama, or Mistral), and ours will differ by roughly ±15%. The pipeline counts real tokens with our C2 tokenizer and stops each source at its share, so any shortfall shows up as a number, not a guess.
- **Partial downloads:** each source is downloaded as whole parquet shards, only as many as its share needs.

Sizes and licenses were read from the Hugging Face API, the datasets-server size endpoint, and each dataset card on 2026-12-20.

## Code: the one hard choice

The two curated educational-code datasets, `HuggingFaceTB/stack-edu` and `smollm-corpus/python-edu`, **contain only Software Heritage file IDs, not the code**. Checked on 2026-12-20: their columns are `blob_id`, `repo_name`, `path`, and scores. The code itself comes from Software Heritage's AWS S3 bucket via `boto3`, and the license terms are those of The Stack v2, which is a gated dataset.

| Option | What it takes | Quality for coursework coding |
|---|---|---|
| **A. Stack-Edu Python** (`HuggingFaceTB/stack-edu`, config `Python`, 25.3M file IDs; we'd fetch about 0.22B tokens' worth) | **No account and no cost** (corrected and verified 2026-12-20). The Stack-Edu ID list isn't gated. The `softwareheritage` S3 bucket reads anonymously (an unsigned HEAD request returns 200), and its billing setting is `Payer: BucketOwner`. Use is subject to The Stack v2's terms, which include honoring developer opt-outs. Its rows include a `license_type` field, so we can keep only permissively licensed files. Files are fetched one at a time, so the pipeline reports how many are missing. | Best: files scored for educational value. 14 more languages are available for scaling later. |
| **B. GitHub Code Clean** (`codeparrot/github-code-clean`, Apache-2.0 card, files carry their own licenses) | No account. It's an older dataset built around a loading script, so the pipeline reads its parquet files directly: 880 shards, 313.7 GB in total. Filter to Python plus permissive licenses (MIT, Apache, BSD). Whether shards are split by language isn't checked; if they're mixed, getting Python means downloading far more than we keep. | Lower: raw GitHub code, not scored for teaching value. |

## OpenStax licensing

Checked against OpenStax's official catalog API (`openstax.org/apps/cms/api/v2/pages/?type=books.Book`) on 2026-12-20, which reflects current editions:

| License | Books |
|---|---|
| CC BY-NC-SA (non-commercial, share-alike) | 81, including University Physics 1–3, College Physics 2e, Calculus 1–3, Precalculus 2e, Chemistry 2e, Organic Chemistry, Biology 2e, Introductory Statistics 2e, Introduction to Python Programming, and Introduction to Computer Science |
| CC BY | 38 |
| Not listed | 11 |

The Hugging Face upload (2023) declares CC BY 4.0 for all 76 of its books. Older editions of some titles may really have been CC BY, but the upload doesn't record editions, so we can't confirm it.

| Option | Effect |
|---|---|
| **A. Non-commercial use is fine**, for example personal, research, or teaching. Keep all OpenStax books, attribute them, and record the NC-SA terms in the license manifest. | Keeps the most on-domain text, including physics, calculus, and chemistry. Whether NC terms carry over to trained weights is legally unsettled. |
| **B. Keep the door open to commercial use.** Use only books that openstax.org currently lists as CC BY, and replace the rest of the 3% share with Cosmopedia's `openstax` config (Apache 2.0: synthetic text written from OpenStax course outlines, not the books themselves). | Loses the real core-science textbooks; the synthetic version covers the same topics with model-written text. |

## Pipeline (C1), in this order

1. **Freeze the validation split first.** Hold out 1% of documents per source, chosen by a hash of each document's ID, before anything else touches the data. Write the held-out ID list to `data/val_ids/` and never change it. This is the fit-guardrail requirement.
2. **Clean:** normalize Unicode, drop very short and very long documents, and drop documents whose language isn't English.
3. **Remove duplicates:** exact matches by hash, then near-duplicates by MinHash, across all sources. The same page often shows up in both FineWeb-Edu and FineMath.
4. **Remove eval contamination:** drop any training document that shares a 13-word sequence with any of the 160 eval-bank items. Report how many were dropped per source. This is the fit-guardrail requirement.
5. **Scrub personal data:** mask email addresses, phone numbers, and IP addresses with a placeholder that can't occur in ordinary text, and report how many were masked.
6. **Write a license manifest:** source, license, attribution text, document count, and token count. ODC-By and CC BY both require attribution if we distribute the model or data.
7. **Count tokens with our tokenizer** and stop each source at its share. Report actual against target per source.

Every step reports counts: documents in, documents out, and why. A source that comes out short is reported, not silently topped up from another source.

## Risks and notes

- **Licensing (raised once):** Wikipedia is CC BY-SA (share-alike). Whether share-alike reaches trained weights is legally unsettled. This matters only if the model is ever distributed.
- **OpenStax:** see "OpenStax licensing". Most core science and math titles are NC-SA in OpenStax's current catalog.
- **Cosmopedia is synthetic:** it's text written by Mixtral, so it can carry that model's factual errors. FineWeb-Edu and OpenStax act as the human-written anchor.
- **Common Crawl terms of use** apply on top of ODC-By for FineWeb-Edu and FineMath.
- **Disk:** about 7.8 GB raw plus processed copies, against 839 GB free.
- **Download time:** not estimated yet. It depends on the bandwidth Hugging Face gives us, which gets measured on the first shard.
