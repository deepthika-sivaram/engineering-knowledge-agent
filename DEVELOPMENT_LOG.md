# Engineering Knowledge Agent — Development Log

A comprehensive record of the project's evolution, every architectural and implementation decision made, the alternatives considered, the reasoning, and the operational trade-offs (cost, latency, complexity) attached to each choice.

This document complements `DESIGN.md` (which captures the current target architecture) by recording *how* and *why* the project arrived at that design through three iterative phases.

---

## Project Status

**Last updated:** 2026-06-09
**Current phase:** Phase 4 in progress — query interface (`query.py`) complete and verified end-to-end on real data.
**Next:** Golden dataset + evaluation harness (RAGAS), then quality tuning.
**Database state:** `./chroma_db` populated with 1702 chunks across four source types (github_code: 773 · github_pr/issue: 21 · github_commit: 15 · local_doc: 893). `local_doc` chunks are currently filtered out at query time due to known over-fragmentation issue (see §4.6 L4).
**Active LLM:** `gemini-2.5-flash-lite` (switched from `gemini-2.5-flash` during Piece 5 debug — free-tier RPM bucket was being exhausted by rapid iteration).

---

## Table of Contents

1. [Project Goals](#1-project-goals)
2. [Phase 1 — Basic RAG (v1)](#2-phase-1--basic-rag-v1)
3. [Phase 2 — Multi-Source with Metadata (v2)](#3-phase-2--multi-source-with-metadata-v2)
4. [Phase 3 — Production Pipeline (current)](#4-phase-3--production-pipeline-current)
5. [Decision Log](#5-decision-log)
6. [Cost Analysis](#6-cost-analysis)
7. [Latency Analysis](#7-latency-analysis)
8. [Implementation Status](#8-implementation-status)
9. [Phase 4 Roadmap](#9-phase-4-roadmap)
10. [Timeline](#10-timeline)

---

## 1. Project Goals

The system is a Retrieval-Augmented Generation (RAG) agent that acts as institutional memory for an engineering project. It ingests heterogeneous knowledge sources — source code, version control history, design documents, discussions — and answers two distinct categories of question:

1. **History and current state.** *"Why was this built this way? How does the retry logic work today? What is this module responsible for?"*
2. **Silo detection.** *"Before I build X, does anything in our codebase already do something similar?"*

These two question types have different retrieval profiles, which influences several downstream design decisions — most notably the future addition of a separate "capabilities" collection for silo detection.

---

## 2. Phase 1 — Basic RAG (v1)

### 2.1 What was built

A minimum-viable RAG pipeline:

- `ingest.py` — reads one markdown ADR, splits it on `\n\n` paragraph breaks, embeds each chunk via ChromaDB's default model, stores in a local persistent collection.
- `retrieve.py` — converts a hardcoded query to an embedding, runs vector similarity search, returns top-2 chunks.
- `generate.py` — feeds retrieved chunks into a Gemini 2.5 Flash prompt with explicit "answer only from this context" instructions.
- `app.py` — Streamlit chat UI wrapping the same flow with a chat input and live display.

### 2.2 Tech stack

| Component | Choice | Why |
|-----------|--------|-----|
| Vector store | ChromaDB (embedded, persistent) | Free, local, zero ops, beginner-friendly. |
| Embedding model | Sentence-Transformers (Chroma's default `all-MiniLM-L6-v2`) | Bundled with Chroma, runs on CPU, no external API. |
| LLM | Google Gemini 2.5 Flash | Free tier sufficient for prototyping (~15 req/min, 1500 req/day). |
| Frontend | Streamlit | Fastest path from Python script to interactive web UI. |
| Env mgmt | `python-dotenv` | Standard. |

### 2.3 Decisions made

**Paragraph-level splitting.** Used `content.split("\n\n")` to chunk the ADR. Simple, fast, no library dependency. Worked acceptably on a single hand-edited markdown file.

- **Trade-off accepted:** zero awareness of token limits — a long paragraph could blow past the embedding model's 512-token context window. Acceptable because the test ADR's paragraphs were short.

**No metadata.** Chunks were stored as bare text with auto-generated IDs (`adr_001_chunk_0`, `adr_001_chunk_1`, ...). No source attribution, no dates, no authorship.

- **Trade-off accepted:** retrieval returned chunks but the LLM couldn't cite anything specific. The UI just displayed the answer with no traceability.

**Local persistent vector store.** `chromadb.PersistentClient(path="./chroma_db")`. Database lives on disk, survives restarts.

- **Cost:** zero infrastructure spend.
- **Latency:** ~50–100 ms per query for similarity search on a small collection (under a few thousand chunks).

**LLM grounded with explicit context.** Prompt template: *"Use ONLY the following context to answer. If you don't know based on the context, say 'I don't know.'"* Reduces hallucination at the cost of occasionally refusing to answer when the context is thin.

### 2.4 What this phase proved

- Embedding-based retrieval works on prose.
- ChromaDB handles persistence with one line of setup.
- Gemini Flash generates coherent grounded responses from retrieved context.
- Streamlit produces a usable chat UI in under 50 lines.

### 2.5 What this phase exposed

- No way to cite where an answer came from.
- No way to filter by source.
- No notion of stale or outdated information.
- One source type (markdown) only; everything else needs different parsing.

These pain points motivated Phase 2.

---

## 3. Phase 2 — Multi-Source with Metadata (v2)

### 3.1 What was built

A second pipeline layered on top of Phase 1:

- `ingest_v2.py` — three "loader" functions (`load_github_pr`, `load_slack_thread`, `load_confluence_doc`) reading hand-built JSON / markdown fixtures.
- `populate_db.py` — calls each loader and writes chunks to a new collection in `./chroma_db_v2` with metadata.
- `retrieve_v2.py` — demonstrates ChromaDB metadata filtering using `where={"source": "slack"}` and `where={"source": "github"}`.
- `app_v2.py` — Streamlit UI with sidebar source filters (Slack / GitHub / Confluence checkboxes), constructs a `where={"source": {"$in": [...]}}` filter, displays citations under the answer.

### 3.2 New decisions

**Metadata schema introduced.** Each chunk now carries a dict with `source`, plus source-specific fields like `author`, `date`, `channel`, `repo`. Stored as flat key-value pairs (ChromaDB's metadata format requires flat primitives).

- **Trade-off:** each loader had to flatten lists (e.g. Slack participants joined as comma-separated string). Slight loss of structure in exchange for queryability.

**Citations in UI.** The app pulls metadata from retrieved chunks and renders source-specific citation strings. Closed the "where did this come from?" gap from Phase 1.

**Hand-built JSON fixtures.** PRs, Slack threads, and Confluence docs were authored by hand as test data rather than being fetched from real APIs.

- **Why:** decoupled the data-modeling work from the API-integration work. Iterating on schema didn't require live API calls.
- **Cost of this approach:** unrealistic data shapes. Real GitHub API responses have far more fields than the fixture; real Slack threads are messier. Surface that's been fixing in Phase 3.

### 3.3 What was promised but not delivered

The Phase 1 README listed three Phase 2 goals:

| Goal | Status |
|------|--------|
| Metadata tagging | Delivered. |
| Source citations in UI | Delivered. |
| Staleness warnings (flag content >2 years old) | **Not delivered.** Deferred to Phase 4 — re-enabled by the `date` and `content_hash` fields added in Phase 3. |

### 3.4 What Phase 2 exposed

- Loaders mixed extraction + chunking + ID generation in a single function. Editing chunking strategy meant editing every loader.
- Field naming was inconsistent across loaders (`source` here, `source_type` there once new extractors were added).
- No notion of upsert — `collection.add()` errored on re-runs unless the DB was deleted first.
- Image and video data couldn't be ingested at all.
- Chunking was either paragraph-split (Confluence) or whole-document (PRs, Slack threads). Bigger artifacts would blow out the embedding context window.

These constraints motivated the architecture rewrite that is Phase 3.

---

## 4. Phase 3 — Production Pipeline (current)

The current phase is a near-complete redesign. Earlier code remains in the repo as reference; new code follows the four-stage pipeline architecture described in `DESIGN.md`.

### 4.1 The four-stage pipeline

```
[Extract] → [Chunk] → [Enrich] → [Write]
```

Each stage is a separate folder, each has a single responsibility, and each is independently swappable. See `DESIGN.md §3` for the full responsibility matrix.

### 4.2 Schema decisions (15 total)

Every schema choice was made deliberately, with alternatives considered and rejected. The full list is in `DESIGN.md §14`. Highlights:

#### Prose chunking — section-level + recursive fallback

- **Alternatives:** paragraph-level (more precise, less context); fixed-size character (meaning-blind); semantic chunking (slow, hard to debug).
- **Why section-level:** the system's primary use case is "why" questions. Reasoning behind a decision tends to span a section. Pulling the conclusion without the reasoning is worse than pulling a slightly noisier chunk.
- **Trade-off:** noisier retrieval. Embedding similarity scores get muddier when a chunk averages multiple ideas. Will compensate later with reranking (Phase 4).
- **Cost:** ~zero — same number of embedding calls per document either way.
- **Latency:** indistinguishable from paragraph-level at our scale.

#### Code chunking — AST + enriched header (Option C)

- **Alternatives:** line-based (cuts functions in half, rejected); pure AST without headers (loses file context); AST + LLM-generated capability descriptions in a parallel collection (Option D, the silo-detector target — premature for now).
- **Why Option C:** restores the file-level context that pure AST splits lose. The headers are also exactly the raw material an Option D description-generator would consume later.
- **Trade-off:** the embedded text now includes prepended metadata (file path, module purpose, symbol name), which slightly dilutes the symbol-name signal but adds a strong context signal. Net positive based on the design rationale.
- **Cost:** ~zero ingest-time. Option D would add 1 LLM call per function (~$0 on free tier, but slow — 1–3 seconds per function).
- **Latency:** AST splitting is fast (tree-sitter is C-backed). Header construction is string formatting. Effectively free.

#### Source-type vocabulary — flat Style 1

- **Alternatives:** two-field `(category, source)` scheme.
- **Why flat:** simpler filtering (`where={"source_type": "github_pr"}`). ChromaDB's `$in` covers grouping when needed (`{"source_type": {"$in": ["github_pr", "github_commit"]}}`).
- **Active values:** `github_code`, `github_pr`, `github_commit`, `github_issue`, `local_doc`. Reserved: `image`, `meeting_transcript`.
- **Trade-off:** less expressive than two-field, but materially easier to debug. No real-world cost.

#### ID scheme — structured + `content_hash` metadata (Option C)

- **Alternatives:** pure content hash (auto-deduplicates but opaque); structured-only (readable but no change detection).
- **Why Option C:** readable IDs (`github_pr_1847_chunk_3`) for debugging, clean upserts (same source artifact → same ID), and a separate `content_hash` field for change detection.
- **Trade-off:** one extra metadata field per chunk (~16 hex characters). Trivial cost; significant payoff for staleness detection later.
- **Cost:** ~16 bytes per chunk in metadata storage. Negligible.
- **Latency:** SHA-256 of a 500-token chunk is microseconds.

#### Re-ingest behavior — rebuild with `upsert` (Option 3)

- **Alternatives:** drop-and-rebuild (wasteful); incremental with state tracking (complex).
- **Why upsert:** idempotent without state tracking. Running the pipeline twice produces the same DB state as running it once. No duplicates.
- **Trade-off:** re-iterates all sources every run. Acceptable at current scale (under a minute end-to-end). Will revisit if data grows large enough that re-iteration becomes the bottleneck.
- **Cost vs. drop-and-rebuild:** equal compute, but no need to re-embed unchanged chunks (Chroma's `upsert` is a no-op when the row content already matches — though the embedding still happens client-side). Net: similar latency, much safer.
- **Cost vs. incremental:** higher compute (re-iterates everything), but zero state-tracking complexity. The trade is engineering simplicity for compute.

#### Deletion sweeper — deferred

- **Why deferred:** at current data volumes, ghost chunks (from deleted source artifacts) are rare and not noticeably hurting retrieval. The sweeper applies only to current-state sources (`github_code`, `local_doc`); historical sources (`github_pr`, `github_commit`, `github_issue`) are append-only and don't need cleanup.
- **Future implementation:** ~10 lines using a `last_ingested_at` timestamp.

#### Image ingestion — deferred

- **Strategies considered:**
  - Describe-then-embed (vision LLM generates a description, embed the description). Recommended.
  - Multimodal embeddings (CLIP-style, image and text in same vector space). Harder to debug.
- **Why deferred:** out of scope until text pipeline is solid. Open question on extracting embedded images from `.docx` and `.pdf` (LlamaIndex's `SimpleDirectoryReader` strips them silently).

### 4.3 Architecture decisions

#### Strict separation between extractors and chunkers (Option A)

- **Alternatives:** extractor-owned chunking; hint-based hybrid.
- **Why strict:** chunking strategy lives in one place. Adding a new source means writing one extractor; chunking logic doesn't drift across files.
- **Cost:** trivial — adds a single-file `chunkers/` package.

#### Dispatcher pattern — registry dict (Style 2)

- **Alternatives:** `if`/`elif` chain; strategy classes.
- **Why registry:** O(1) lookup, declarative, trivially extensible. Adding a source = one row in a dict.

#### Folder structure — four-stage layout

- See `DESIGN.md §11`. `extractors/`, `chunkers/`, `enrichment/`, `storage/`, plus `pipeline.py` and `config.py` at the root.
- **Trade-off:** more folders than Phase 2's flat layout. Pays for itself the first time you change something in one stage and don't have to touch any other.

#### Inter-stage data shape — LlamaIndex `Document`

- **Alternatives:** custom data class.
- **Why LlamaIndex's:** the existing extractors already use it; its shape (`text`, `metadata`, `id_`) matches what we want. No reason to invent a parallel type.

#### Orchestration — per-source sequential, skip-and-log, simple counters

- **Alternatives considered for sequencing:** all-at-once (stage-major); parallel across sources.
- **Why per-source sequential:** debuggable, partial-progress-friendly. A failure in one source doesn't poison the others.
- **Why parallelism is deferred:** at current scale, sequential runs in well under a minute. Parallelism would buy marginal speedup at significant complexity (interleaved logs, write contention on Chroma, GitHub rate-limit pressure). When perf matters, the high-leverage wins are batched embeddings (1) and concurrent extraction within a source (2), not parallel-across-sources (3).
- **Why skip-and-log over halt-on-error:** halting on the first malformed file is miserable when there are dozens to ingest. Quarantine (writing failures to a side file) is overengineering until replay is a real workflow.

#### Configuration — plain Python module

- **Alternatives:** YAML, Pydantic settings.
- **Why plain Python:** simplest thing that works. `from config import SOURCES, CHUNK_SIZE` is dead-obvious. Migrate when there's a real reason — non-developer editors, or multi-environment configs.

### 4.4 Implementation work completed in Phase 3

All Phase 3 components are now implemented and exercised end-to-end against `kambleakash0/event-matcher`. Phase 3 closed on **2026-05-27** with a successful pipeline run writing 1702 chunks to ChromaDB.

| File | Status | Notes |
|------|--------|-------|
| `enrichment/hashing.py` | ✅ Done | `content_hash(text) -> str`. Tests pass. |
| `enrichment/ids.py` | ✅ Done | `build_chunk_id(metadata) -> str`. Reads `chunk_index` (was `part_index`; renamed during end-to-end debug — see §4.5 / §4.6). |
| `enrichment/normalize.py` | ✅ Done | `to_iso_date(value) -> str`. Eight test cases. Four-phase shape (parse → naive-check → astimezone → format). |
| `extractors/local_file_extractor.py` | ✅ Done | Schema-conformant. `local_file` → `local_doc`, added `source_id`/`url`/`date`/`title`. Collision-resistant `source_id` from relative path. |
| `extractors/github_extractor.py` | ✅ Done | Three sub-functions schema-conformant. Added `source_id`, `date`, `title`, `state` (PRs), and constructed blob URLs (code). |
| `chunkers/prose_chunker.py` | ✅ Done | Section-level split via regex on `^#{1,6}\s` headers, recursive fallback to paragraphs and `hard_split`. 7 tests + real-data run pass. |
| `chunkers/code_chunker.py` | ✅ Done | AST-based chunking via LlamaIndex `CodeSplitter`. 8-language map (.py/.js/.jsx/.ts/.tsx/.html/.css/.json). Enriched headers with file/repo/module/symbol/kind. 8 tests passing. |
| `chunkers/structured_chunker.py` | ✅ Done | Pass-through (single chunk per document) for commits / one-record-per-source types. |
| `chunkers/__init__.py` | ✅ Done | Registry dispatcher mapping `source_type` → chunker function. `chunk(document)` is the public entry point. |
| `chunkers/__main__.py` | ✅ Done | Module-level test runner (`python -m chunkers`). |
| `storage/chroma_writer.py` | ✅ Done | `upsert_chunks(chunks, collection_name, db_path) -> int`. Single-responsibility writer. |
| `config.py` | ✅ Done | Plain-Python config: GitHub coordinates, paths, chunk sizes. |
| `pipeline.py` | ✅ Done | Orchestrator. `main()` calls `process_source` for each of four sources. `enrich_chunks()` adds content_hash, normalized date, ID. Skip-and-log error handling. |

### 4.5 Bugs found during implementation (and what they taught)

The implementation exposed several real bugs in early drafts. Each is recorded here as a small lesson:

| Bug | File | Cause | Lesson |
|-----|------|-------|--------|
| Function returned `None` for ~90% of code chunks | `enrichment/ids.py` | Misplaced `return` statement inside an `if part_index:` block | Indentation matters. Tests catch this in 3 seconds; visual inspection misses it. |
| `'str' object has no attribute 'strftime'` | `enrichment/normalize.py` | Chained `.isoformat()` (returns string) with `.strftime()` (method on datetime) | Read the type signatures of intermediate values. |
| `'str' object cannot be interpreted as an integer` | `enrichment/normalize.py` | Called `.replace("Z", "+00:00")` on a datetime; datetimes also have `.replace()` but it expects integer kwargs (`year=`, `month=`, ...) | Same method name on different types means different things. |
| `'Document' object has no attribute 'extra_info'` | `extractors/local_file_extractor.py` | Used a deprecated LlamaIndex attribute | Run on real data early; APIs drift. |
| Editor auto-imported `Path` from `matplotlib`, not `pathlib` | `extractors/github_extractor.py` | IDE autocomplete picked the wrong namespace | Glance at imports after autocompleting unfamiliar names. |
| Inverted `continue` filter (kept binaries, threw away code) | `extractors/github_extractor.py` | Missing `not` keyword in guard clause | Read guard clauses out loud — "if X, skip" should match the filter intent. |
| `.stem` called on a string | Both extractors | Forgot to wrap the string in `Path(...)` | Pathlib methods only exist on Path objects, not strings. |
| Chroma `DuplicateIDError` on 23 IDs during first end-to-end run (2026-05-27) | `chunkers/code_chunker.py` ↔ `enrichment/ids.py` | Chunker wrote `chunk_index` to metadata; ID builder read `part_index`. Silent name mismatch → disambiguator suffix never appended → all `__module_chunk__` chunks from a single CSS/JSON/lockfile collapsed to one ID. | Cross-module contracts (here: metadata field names) need to be enforced in *one* place. Relying on every caller to spell a field correctly will fail eventually. Worth introducing a constants module or a typed schema if more such mismatches surface. |
| `process_source` had two scope/indentation bugs (2026-05-27) | `pipeline.py` | (a) `doc_chunks` referenced after `try/except` even when the except branch had been taken → potential `NameError`. (b) Empty-chunks check sat *inside* the for-loop, causing an early `return` if the first document produced no chunks. | After try/except, only reference variables that were assigned in *both* branches. After a loop that filters items, post-loop checks belong post-loop. |

These were found by tests (when present) or by running on real data. Every single one would have shipped silently if the test/run loop hadn't been part of the workflow.

### 4.6 Known limitations surfaced by the first end-to-end run

The first successful pipeline run (42 code docs, 15 PRs/issues, 15 commits, 1 local doc → 1702 total chunks written to Chroma) exposed a few issues that are not blocking but worth tracking:

| # | Issue | Where | Impact | Proposed fix |
|---|-------|-------|--------|--------------|
| L1 | `.md` files in repos are dropped at the chunking stage | `github_extractor.py` labels README/CHANGELOG/etc. as `source_type="github_code"`, which routes them to `chunk_code`, which rejects `.md` because tree-sitter has no markdown grammar registered | Loss of important repo-level prose (READMEs, design notes committed alongside code). One skipped doc per run on `kambleakash0/event-matcher`; could be many on larger repos | Either (a) route `.md`/`.txt`/`.rst` files to the prose chunker by tagging them with a different `source_type` in the extractor, or (b) make the chunker registry's dispatcher inspect file extension as a secondary signal. Option (a) is the cleaner separation of concerns. |
| L2 | Duplicate-ID bug in code chunker → ID builder field name mismatch | `chunkers/code_chunker.py` sets `chunk_index`; `enrichment/ids.py` was reading `part_index`. Files producing multiple `__module_chunk__` chunks (CSS, JSON, lockfiles) collided on ID. **Fixed in this session** — `ids.py` now reads `chunk_index`. | Was blocking — Chroma upsert failed with `DuplicateIDError` on 23 IDs. No longer blocking after fix. | Done. Cross-link: the bug taught a generalizable lesson — when multiple files share a contract (here: metadata field names), enforce the contract in one place (a constants module, or a typed schema) rather than relying on every site to spell it correctly. Worth revisiting if more such mismatches surface. |
| L3 | `package-lock.json` and similar generated/lock files contribute noise | `github_extractor.py` ingests all permitted extensions including `.json`; lockfiles produce ~100+ `__module_chunk__` chunks of meaningless dependency data | Bloats the vector store; dilutes retrieval precision on JSON-related queries; embeds content nobody will ever want to retrieve | Add a blocklist of filename patterns (`*-lock.json`, `*.lock`, `node_modules/**`, `dist/**`, `build/**`) to the code extractor. Probably 5–10 lines. |
| L4 | `prose_chunker.py` over-fragments DOCX into tiny chunks (~13–25 chars each) | `SimpleDirectoryReader` extracts each paragraph from a `.docx` as a separate paragraph in the output — including 1-line headings and bullets. The prose chunker then treats each tiny paragraph as a standalone chunk. Result: 893 chunks from one document, with individual chunks like `"Match Results"` or `"matchingOrchestrator.js"`. **Confirmed by retrieval inspection 2026-06-09.** | Local docs are unusable in retrieval — tiny chunks contain no contextual signal, embed poorly, and dominate the top-K results because there are so many of them. Currently worked around by hardcoding `where={"source_type": {"$ne": "local_doc"}}` in `query.py`. | Real fix is format-aware DOCX extraction (see §9.2 — use `python-docx` directly, identify heading paragraphs by style, prepend `## ` markers so the prose chunker can do section-level splitting). Cheaper intermediate: have prose chunker merge adjacent short paragraphs into chunks of at least N characters before emitting. Either fix unblocks local docs at query time. |

---

## 5. Decision Log

The flat reference of every locked decision. See sections above for full rationale.

| # | Decision | Choice | Section |
|---|----------|--------|---------|
| 1 | Prose chunking | Section-level + recursive fallback | 4.2 |
| 2 | Code chunking | AST + enriched header (Option C) | 4.2 |
| 3 | `source_type` vocabulary | Flat Style 1 — five active values | 4.2 |
| 4 | Image ingestion | Deferred to Phase 4 | 4.2 |
| 5 | ID scheme | Structured + `content_hash` metadata (Option C) | 4.2 |
| 6 | Re-ingest behavior | Rebuild with `upsert` (Option 3) | 4.2 |
| 7 | Deletion sweeper | Deferred | 4.2 |
| 8 | Extract / chunk separation | Strict (Option A) | 4.3 |
| 9 | Dispatcher pattern | Registry dict (Style 2) | 4.3 |
| 10 | Folder structure | Four-stage layout | 4.3 |
| 11 | Inter-stage data shape | LlamaIndex `Document` | 4.3 |
| 12 | Orchestration sequencing | Per-source sequential | 4.3 |
| 13 | Error handling | Skip-and-log | 4.3 |
| 14 | Observability | Per-stage counter prints | 4.3 |
| 15 | Configuration | Plain Python module | 4.3 |
| 16 | DOCX/PDF heading preservation | Deferred to Phase 4 (extractor-side `## ` injection) | 9.1 |
| 17 | Chunk overlap | Deferred to Phase 4 (revisit after eval harness exists) | 9.1 |

---

## 6. Cost Analysis

All numbers are estimates for the current scale of the project (one repo with ~50 PRs/issues/commits, one folder of local docs).

### 6.1 Recurring costs (per ingest run)

| Component | Cost | Notes |
|-----------|------|-------|
| Embedding (sentence-transformers) | $0.00 | Runs locally on CPU. No external API calls. |
| LLM (Gemini 2.5 Flash) — generation only | $0.00 in free tier | Free tier: 15 RPM, 1500 RPD, 1M tokens/min. Otherwise ~$0.30 / 1M input tokens, ~$2.50 / 1M output. |
| LLM — Phase 4 capability descriptions | ~$0–$1 per repo | Only when Option D is built. ~50 functions × 500 input tokens × $0.30/1M = $0.0075 per repo. Negligible at small scale. |
| LLM — Phase 4 image descriptions | Free tier sufficient | ~5–10 images × Gemini Flash vision call. |
| ChromaDB | $0.00 | Local persistent file. No infra. |
| GitHub API | $0.00 | Free tier: 5000 req/hr authenticated. Current ingest uses ~10 requests per run. |
| Local doc parsing (LlamaIndex `SimpleDirectoryReader`) | $0.00 | Pure local CPU. |

**Net recurring cost at current scale: $0.00.**

### 6.2 One-time / occasional costs

| Component | Cost | Notes |
|-----------|------|-------|
| Initial embedding model download | ~80 MB (one-time) | `all-MiniLM-L6-v2` cached locally. |
| LlamaIndex / Chroma / supporting libs | ~500 MB disk | Standard Python deps. |
| GitHub Personal Access Token | $0.00 | Required for higher API limits. |

### 6.3 Cost scaling

If the data grows substantially, cost concerns shift in this order:

1. **Embedding latency on CPU.** Sentence-Transformers on CPU is the bottleneck once data exceeds ~10k chunks. Switching to GPU or to a hosted embedding API (e.g., OpenAI's `text-embedding-3-small` at $0.02/1M tokens) trades dollars for latency.
2. **LLM token cost for queries.** Each query injects ~2000 tokens of retrieved context. Free tier supports ~500 queries/day. Beyond that, paid tier kicks in at fractions of a cent per query.
3. **Vector store.** Local ChromaDB scales to ~1M chunks before query latency becomes painful. Beyond that, a hosted vector store (Pinecone, Weaviate, Qdrant Cloud) becomes warranted — typically $50–$500/month entry-tier.

At the project's current scale, none of these are pressing.

---

## 7. Latency Analysis

### 7.1 Ingest pipeline (single run)

| Stage | Latency (estimated) | Notes |
|-------|---------------------|-------|
| Extract — local docs | <1 s | LlamaIndex's reader is fast for a handful of files. |
| Extract — GitHub code | 3–10 s | One API call for the tree, plus per-file content fetches. Bottleneck is network. |
| Extract — PRs/issues/commits | 1–2 s | Two REST calls; small response bodies. |
| Chunk — prose | <100 ms per document | String operations, no LLM. |
| Chunk — code | 100–500 ms per file | Tree-sitter parse + traversal. C-backed; fast. |
| Enrich — hashing/IDs/normalize | <1 ms per chunk | Pure functions. |
| Write — Chroma upsert | 50–200 ms per chunk | Includes embedding (the actual bottleneck). |

**Total for current scale (~70 documents, ~200 chunks): probably 30–60 seconds end-to-end, dominated by embedding and GitHub network calls.**

### 7.2 Query pipeline

| Stage | Latency (estimated) |
|-------|---------------------|
| Embed query | ~50 ms (CPU) |
| Vector similarity search (Chroma) | <100 ms for tens of thousands of chunks |
| LLM generation (Gemini Flash) | 1–3 s |
| Streamlit render | <100 ms |

**Total user-perceived query latency: ~2–4 seconds per question.** The LLM call dominates; everything else is in the noise.

### 7.3 Latency optimization roadmap

If the system ever needs to be faster, the order to apply optimizations:

1. **Batch embeddings** during ingest — embedding 32 chunks in one call is dramatically faster than 32 separate calls. Highest leverage.
2. **Async / concurrent extraction** within a source (e.g., fetch 30 PRs in parallel from GitHub). Second-highest leverage; helps I/O-bound work.
3. **Switch embedding model** — a hosted GPU-backed embedding API can be 10–100× faster than local CPU.
4. **Reranking with a cross-encoder** (Phase 4) — adds latency but improves answer quality. It's a quality-vs-latency knob.
5. **Cache LLM responses** for identical queries — only useful if users ask the same question repeatedly.

Parallelism across sources (the "obvious" optimization to reach for) is intentionally last on this list. See `DESIGN.md §9.4` for why.

---

## 8. Implementation Status

### 8.1 Currently working (as of 2026-05-27)

- Phase 1 pipeline (`app.py` + `ingest.py` + `retrieve.py` + `generate.py`) — basic RAG over a single ADR.
- Phase 2 pipeline (`app_v2.py` + `populate_db.py` + `ingest_v2.py` + `retrieve_v2.py`) — multi-source with metadata and source filtering.
- **Phase 3 ingest pipeline (complete):**
  - Three pure-function enrichment modules (`hashing.py`, `ids.py`, `normalize.py`), all tested.
  - Two extractors (`github_extractor.py`, `local_file_extractor.py`) producing schema-conformant `Document` objects.
  - Three chunkers (`prose_chunker.py`, `code_chunker.py`, `structured_chunker.py`) + registry dispatcher (`chunkers/__init__.py`).
  - Storage writer (`storage/chroma_writer.py`).
  - Orchestrator (`pipeline.py`) running all four sources end-to-end.
  - Config module (`config.py`).
- Populated ChromaDB collection `engineering_docs` at `./chroma_db` (1702 chunks).

### 8.2 Phase 3 complete — next steps

Phase 3 ingest is done. The agreed-on sequence going forward (locked 2026-05-27):

1. **Query interface (`query.py`)** — minimal embed-query → retrieve top-K → generate-with-Gemini path. No source filtering or fancy UI yet; just prove the read side works against the populated DB.
2. **Inspection utility (`inspect_db.py`)** — small reusable script for spot-checking the DB state after each ingest. Likely already in flight.
3. **Golden dataset** — 15–30 hand-written queries covering both question types (history + silo), each tagged with expected-source chunk IDs and a reference answer.
4. **Evaluation harness (`eval.py`) using RAGAS** — runs each golden query through `query.py`, captures retrieved chunks + final answer, computes faithfulness / answer-relevance / context-precision / context-recall. Run before *and* after every meaningful change.
5. **Tuning + Phase 4 features** — only once eval exists. Each change must move at least one metric in the right direction.

### 8.3 Known limitations to address

See §4.6 for the full table (L1: `.md` files dropped at chunking stage; L2: duplicate-ID bug — fixed; L3: lockfiles bloating the index). All non-blocking at current scale, but worth folding into the cleanup pass before serious tuning.

### 8.4 Deferred (later in Phase 4)

- Image ingestion (see `DESIGN.md §13.1`).
- Meeting transcript ingestion (Whisper / Gemini speech-to-text).
- Silo detector (two-collection architecture, LLM-judged candidate ranking).
- Staleness warnings (UI flag for chunks older than threshold).
- Reranking (cross-encoder over top-N retrieved candidates).
- Deletion sweeper.
- Format-aware heading preservation for DOCX/PDF (see §9.1).
- Chunk overlap (see §9.1).

---

## 9. Phase 4 Roadmap

Phase 4 splits into four workstreams. The first two (query interface, evaluation) are unconditional — every later workstream depends on them.

### 9.1 Immediate next steps (locked 2026-05-27)

- **Query interface (`query.py`).** Minimal embed-query → retrieve top-K → Gemini generation. Required before any evaluation work — you can't evaluate a read path that doesn't exist.
- **Evaluation harness (`eval.py` using RAGAS).** Hand-built golden dataset of 15–30 representative queries (mix of history and silo questions), each tagged with expected-source chunk IDs and a reference answer. Pipeline: replay each query → compute faithfulness, answer relevance, context precision, context recall. Run before and after every meaningful change.
- **Why this comes first:** without measurement, every later "improvement" (reranking, chunk-size tuning, overlap, format-aware extraction) is a vibes-based decision. Once eval exists, every change either moves a metric or it doesn't.
- **Eval signal split for the two question types.** History queries care more about *precision* (right doc, even just one); silo queries care more about *recall* (find all candidates, even weak matches). Track these as separate thresholds.

### 9.2 Quality work (unblocked once eval exists)

- **Reranking.** Adds 200–500 ms per query but materially improves precision when section-level chunks score noisy.
- **Staleness warnings.** Surface in the UI: "this ADR is 18 months old; here's a newer chunk that contradicts it."
- **Format-aware heading preservation for DOCX / PDF.** The Phase 3 prose chunker uses regex to detect markdown `#` headers, which works for `.md`, GitHub PR/issue bodies, and ADRs written in markdown. DOCX and PDF lose heading style information during text extraction, so the chunker falls through to paragraph-level splitting on those formats — a quality regression vs. true markdown sources. The clean fix is *extractor-side normalization*: in `local_file_extractor.py`, use `python-docx` (or `unstructured` for PDF) directly, inspect each paragraph's style, and prepend `## ` to text whose style is `Heading 1` / `Heading 2`. The output looks like markdown, the chunker stays source-agnostic, and section-level chunking works uniformly across formats. Deferred because: at current scale (one DOCX file), the regression is invisible; the extractor-level fix is a real detour into format-specific libraries; and paragraph-level chunks are still useful for retrieval. Revisit when DOCX/PDF volume grows or evaluation reveals that section-level context is materially better than paragraph-level on those sources.
- **Chunk overlap.** The Phase 3 prose chunker produces zero-overlap chunks — each chunk is a clean slice with no shared content between neighbors. This creates *boundary amnesia*: when an idea spans the join between two chunks, neither chunk fully captures it, and similarity-based retrieval may miss the chunk containing the relevant context. Most natural-boundary splits (section, paragraph) suffer little from this because authors don't typically split ideas mid-paragraph. The exception is `hard_split` (character-based slicing for oversized paragraphs), where boundaries are arbitrary and overlap would be most beneficial. Deferred because: (1) most real data won't trigger `hard_split` at current scale; (2) without the evaluation harness, there's no way to measure whether overlap actually helps; (3) reranking often closes the same gap that overlap is meant to fix, at lower storage cost. When revisiting: `hard_split` is the cheapest place to add overlap (change the loop step from `max_chars` to `max_chars - overlap`); section/paragraph paths would need a separate extension pass. Order of operations for quality work: add reranking → tune chunk size → add overlap.
- **Cleanups from §4.6 limitations:** route `.md` files to prose chunker (L1); blocklist lockfiles and `node_modules`/`dist`/`build` in code extractor (L3).

### 9.3 New source types

- **Meeting transcripts.** Whisper or Gemini speech-to-text. Chunk by speaker turn with `start_ts`/`end_ts` for deep-link citations.
- **Images.** Describe-then-embed via Gemini vision. Includes extracting embedded images from `.docx` and `.pdf`.
- **Slack / Confluence.** Switch from JSON fixtures to real APIs.

### 9.4 Silo detector

The flagship Phase 4 deliverable. Two-collection architecture:

- `engineering_docs` — current behavior; powers history and current-state queries.
- `code_capabilities` — one entry per function/class, where the entry text is an LLM-generated paragraph describing what the function *does* and what problem it *solves*. Built once at ingest time using the AST headers from the code chunker as input.

Two-stage retrieval:

1. Semantic search over `code_capabilities` finds existing functions whose described purpose overlaps with a proposed feature.
2. The LLM judges overlap (none / partial / substantial) for each candidate and surfaces related PRs and ADRs as supporting evidence.

The headers chosen for code chunks in Phase 3's chunker are explicitly designed to be the input to the description-generator that builds this collection — Phase 3's design is already preparing for Phase 4.

---

---

## 10. Timeline

Backfilled where possible; specific dates exist only for milestones recorded explicitly. The earlier phases predate this dev log, so they appear as relative markers.

| Date | Milestone | Notes |
|------|-----------|-------|
| (earlier) | Phase 1 — Basic RAG (v1) shipped | Single-ADR markdown ingest, Chroma + Sentence-Transformers + Gemini Flash + Streamlit. |
| (earlier) | Phase 2 — Multi-source with metadata (v2) shipped | Hand-built JSON fixtures for PR/Slack/Confluence, source filtering, citations in UI. |
| (earlier) | Phase 3 design locked | 15 schema/architecture decisions captured in `DESIGN.md`. |
| 2026-05-27 | Phase 3 ingest pipeline complete | All chunkers, enrichment modules, writer, and orchestrator landed. First end-to-end run on `kambleakash0/event-matcher` produced 1702 chunks. Two bugs discovered + fixed during the run (duplicate-ID field mismatch in `ids.py`; scope bugs in `pipeline.process_source`). Known limitations recorded in §4.6 (`.md` routing, lockfile noise). |
| 2026-05-27 | Phase 4 sequencing locked | Query interface → evaluation harness (RAGAS + golden dataset) → tuning. Reasoning: tuning before measurement is wasted effort. |
| 2026-06-09 | Phase 4 query interface (`query.py`) complete | Five composed functions (module-level Chroma + Gemini setup, `format_chunks`, `build_prompt`, `call_gemini`, `query`). End-to-end verified on real data: "how does the matching logic work?" returned a structured grounded answer with `[1]`–`[5]` citations mapping to actual PRs/issues/commits. Three notable discoveries during build: (1) tiny chunk problem L4 confirmed — `local_doc` retrieval returned 13–23-character fragments, worked around with metadata filter in `query()`; (2) embedding-based retrieval surfaces PR/issue/commit chunks for natural-language queries while `github_code` chunks rarely appear in top-K — supports the case for hybrid (BM25 + dense) retrieval later; (3) `gemini-2.5-flash` free-tier RPM (20) is too tight for rapid iteration, switched to `gemini-2.5-flash-lite` for a fresh, higher-limit bucket. |

---

*Document maintained alongside `DESIGN.md`. When making new decisions during Phase 4, append rationale and trade-offs to the relevant section above so the project's reasoning stays recoverable. Add an entry to the Timeline (§10) for every milestone or material decision so the project's trajectory stays scannable.*
