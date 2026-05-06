# Engineering Knowledge Agent — Design Document

This document captures the architectural and schema decisions made during the design phase of the ingestion pipeline (Phase 3 of the project). It records what was decided, what alternatives were considered, and the reasoning behind each choice. It is intended to outlive any one contributor's memory.

---

## 1. Problem Statement

The system is a Retrieval-Augmented Generation (RAG) agent whose job is to act as institutional memory for an engineering project. It ingests heterogeneous sources of project knowledge — source code, version control history, design documents, discussions — and answers two distinct categories of question:

1. **History and current state.** *"Why was this built this way? How does the retry logic work today? What is this module responsible for?"*
2. **Silo detection.** *"Before I build X, does anything in our codebase already do something similar?"*

These two question types have different retrieval profiles, which influences several downstream design decisions (notably the future addition of a separate "capabilities" collection for silo detection).

---

## 2. System Goals

- Ground every answer in retrieved source material with citations back to the original artifact (PR, file, doc, commit).
- Treat *historical* sources (PRs, commits, issues) as append-only records of how the system evolved.
- Treat *current-state* sources (code files, local docs) as live mirrors of what exists today.
- Be extensible — adding a new source type should require writing one extractor, not editing the chunking, enrichment, or storage layers.
- Be idempotent — running the ingestion pipeline twice should produce the same database state as running it once.

---

## 3. High-Level Architecture

The ingestion pipeline is organized as four sequential stages, each with a single responsibility:

```
[Extract] → [Chunk] → [Enrich] → [Write]
```

| Stage | Responsibility | Knows about |
|-------|----------------|-------------|
| Extract | Pull raw content from a source and normalize it into `Document` objects. | Where the data lives and what format it is in. |
| Chunk | Split `Document`s into retrieval-sized pieces. | How to split (per source type). |
| Enrich | Add deterministic IDs, content hashes, and normalized metadata to each chunk. | What every chunk needs before storage. |
| Write | Upsert finished chunks into the vector database. | The storage backend (ChromaDB). |

Each stage produces input for the next. Each is independently replaceable: swap the embedding model and only the writer changes; switch chunking strategies and only the chunker changes; add a new source and only an extractor is added.

**The inter-stage data shape is LlamaIndex's `Document` class** (`{ text, metadata, id_ }`) for both Documents and Chunks. Chunks are simply `Document` instances with `chunk_index` set in their metadata. Reusing the same shape avoids defining custom data classes for no real benefit.

---

## 4. Source Types

The system uses a flat, granular `source_type` vocabulary. Every chunk in the database carries exactly one `source_type` value drawn from this list.

**Active values:**

- `github_code` — source files from a tracked repository.
- `github_pr` — pull requests (open, closed, and merged).
- `github_commit` — commit messages.
- `github_issue` — issues (open and closed).
- `local_doc` — files from a local documents folder (`.md`, `.docx`, `.pdf`, `.txt`).

**Reserved for later phases:**

- `image` — standalone images and images extracted from documents (Phase 4).
- `meeting_transcript` — transcribed meeting audio/video (Phase 4).

**Why flat instead of a two-field `(category, source)` scheme:** simpler filtering with one key. ChromaDB's `$in` operator handles "group of source types" queries when needed (e.g. `{"source_type": {"$in": ["github_pr", "github_commit", "github_issue"]}}`). The two-field scheme's expressiveness is not worth the cost of double-keyed filters and the risk of inconsistent values.

**Source category — append-only vs. current-state.** This distinction is not stored in metadata but matters operationally:

- **Append-only sources** (`github_pr`, `github_commit`, `github_issue`) record history. Closed PRs and merged PRs stay in the database forever — they are the explanation for *why* the codebase looks the way it does today.
- **Current-state sources** (`github_code`, `local_doc`) represent what exists right now. Stale chunks here are misleading, not historical.

The deletion sweeper (deferred — see §10) only ever operates on current-state sources.

---

## 5. Data Model

### 5.1 Chunk Shape

Each chunk is a `Document` instance with:

```
text:        a string of natural language or code, sized to fit within
             the embedding model's context window (target: 200–500 tokens).

metadata:    a flat dict of primitives (str, int, float, bool).
             ChromaDB does not support nested dicts or lists in metadata —
             list-valued fields are joined into comma-separated strings.

id_:         the deterministic chunk ID (see §5.3).
```

### 5.2 Metadata Schema

The following fields appear on every chunk regardless of source type:

| Field | Type | Description |
|-------|------|-------------|
| `source_type` | str | One of the values listed in §4. |
| `source_id` | str | Stable identifier within the source (PR number, file path, etc.). |
| `url` | str | Clickable link back to the original artifact. Drives citations. |
| `date` | str | ISO 8601 (`2025-03-21T00:00:00Z`). Stored as string for human-readability and Chroma range filters. |
| `author` | str | The author of the source artifact, where applicable. |
| `title` | str | Human-readable name of the parent document. |
| `chunk_index` | int | Position of this chunk within its parent document (0-indexed). |
| `parent_doc_id` | str | Identifier of the document this chunk was split from. |
| `content_hash` | str | A short SHA-256 hex of the chunk's text. Used to detect content changes between runs. |

Source-type-specific fields (in addition to the above):

- **`github_code`**: `file_path`, `symbol_name`, `symbol_kind` (`function` / `class` / `module`), `repo`.
- **`github_pr` / `github_issue`**: `number`, `state`, `repo`.
- **`github_commit`**: `sha`, `repo`.
- **`local_doc`**: `file_path`, `file_type`.

**Naming consistency:** the field is `source_type`, not `source`. The legacy `source` field used in early Phase 1 / Phase 2 code has been renamed everywhere.

### 5.3 ID Scheme

Chunk IDs are **structured deterministic strings**, not opaque hashes. The format is built from `source_type + source_id + chunk_descriptor`:

```
github_pr_1847_chunk_3
local_doc_EventConnectTechnicalDocs_chunk_12
github_code_src/retry/handler.py_retry_webhook_with_backoff
github_code_src/retry/handler.py_RetryHandler.retry_webhook_with_backoff
github_code_src/retry/handler.py___module_header__
github_code_src/retry/handler.py_retry_webhook_with_backoff_part1
```

Edge cases the ID format must handle:

- **Same-named methods across classes** — qualify with the class name (`ClassName.method_name`).
- **Module-level content** (imports, file docstrings, top-level constants) — reserved suffixes: `__module_header__`, `__imports__`, `__module_docstring__`.
- **Long functions sub-split** by the AST chunker — append `_partN` suffixes.

**Why structured IDs over content hashes:**

| Strategy | Pros | Cons |
|----------|------|------|
| Pure content hash | Auto-deduplicates identical text. | Opaque to debug. Content edits create new chunks rather than replacing old ones, leaving orphans. |
| Structured ID | Readable. Same source artifact → same IDs across runs → clean upserts. | Doesn't detect content changes by itself. |
| Structured ID + `content_hash` metadata field (**chosen**) | Readable, upsertable, *and* enables content-change detection (staleness warnings, future incremental rebuilds). | One extra metadata field per chunk. |

### 5.4 Content Hashing

Every chunk stores a `content_hash` field — a truncated SHA-256 hex of the chunk's text. This serves two purposes:

1. **Change detection.** When the pipeline re-runs, comparing the new hash to the existing one reveals whether the chunk's content actually changed (vs. just being re-generated identically).
2. **Future staleness logic.** A chunk whose `content_hash` changed two weeks ago but whose downstream artifacts (e.g. cached LLM descriptions) were generated three months ago is stale.

---

## 6. Chunking Strategies

Three chunking strategies, mapped to source types via a registry dispatcher (see §7.2). The mapping is many-to-one — multiple source types can use the same strategy.

### 6.1 Prose Chunker

**Used for:** `local_doc`, `github_pr`, `github_issue`. (Future: Slack, Confluence, meeting transcripts.)

**Strategy:** section-level splitting on markdown/document headers, with a recursive fallback to paragraph splits when a section exceeds the token budget.

**Target chunk size:** ~400–500 tokens.

**Tradeoff accepted:** Section-level chunks contain multiple sentences, which dilutes embedding similarity scores compared to paragraph-level. The trade is worthwhile because the system's primary use case is "why" questions, where the reasoning behind a decision typically spans a section. Pulling the conclusion without the reasoning is worse than pulling a slightly noisier chunk. Reranking (deferred) will partially compensate for the dilution.

**Alternatives considered:**

- *Paragraph-level* — more precise, but loses context when ideas span paragraphs.
- *Fixed-size character splits* — meaning-blind, cuts mid-sentence.
- *Semantic chunking* (group sentences by embedding similarity) — elegant but slower, harder to debug, marginal gains over recursive at this stage.

### 6.2 Code Chunker

**Used for:** `github_code`.

**Strategy:** AST-based splitting at function and class boundaries (using LlamaIndex's `CodeSplitter`, which wraps tree-sitter). Each chunk is prepended with a small textual header describing its location and role:

```
# File: src/retry/handler.py
# Module: webhook retry queue
# Symbol: retry_webhook_with_backoff (function)

def retry_webhook_with_backoff(url, payload):
    ...
```

The header is **part of the embedded text**, not just metadata — so a query like "retry queue" matches the chunk via the header even when the function body doesn't contain that exact phrase.

**Why headers are part of the embedded text:** code chunks split by function lose their file-level context. Without the header, the chunk for `retry_webhook_with_backoff` has no signal about which module it belongs to or what the surrounding system does. The header restores that context cheaply and makes function chunks behave like miniature documents.

**Alternatives considered:**

- *Line-based splits* — would cut functions in half. Rejected.
- *Pure AST splits without headers* — clean boundaries but loses file context.
- *AST splits + LLM-generated capability descriptions in a parallel collection* — the eventual target for the silo detector (see §11), but premature to build before the simpler approach has been validated. The headers chosen here are precisely the raw material a future description-generator would consume.

**Edge cases:**

- Long functions exceeding the token budget are sub-split into `_part1`, `_part2`, etc. (see ID scheme §5.3).
- Module-level content (imports, top-level docstrings) becomes a single `__module_header__` chunk per file.

### 6.3 Structured Chunker

**Used for:** `github_commit`. (Generally: any source where one record is small enough to be one chunk.)

**Strategy:** identity / pass-through. One source record in, one chunk out. No splitting.

**Why this exists at all:** to keep the dispatcher pattern uniform. Every source type goes through the chunker; some chunkers happen to be no-ops. This is cleaner than special-casing "skip chunking for these sources" in the orchestrator.

---

## 7. Pipeline Stages — Detailed

### 7.1 Extract (Stage 1)

**Module:** `extractors/`. One file per source type, e.g. `github_extractor.py`, `local_file_extractor.py`.

**Output:** `list[Document]`. One `Document` per source artifact (one PR, one file, one ADR, one commit).

**Responsibilities:**

- Authenticate to the source (API tokens, file system access).
- Pull raw content.
- Build the initial metadata dict (`source_type`, `source_id`, `url`, `author`, `date`, `title`).

**Non-responsibilities (delegated to later stages):**

- Splitting / chunking.
- ID generation (extractors do not set `id_` — that happens in enrichment).
- Content hashing.
- Database writes.

### 7.2 Chunk (Stage 2)

**Module:** `chunkers/`. The package exposes a single public function via `chunkers/__init__.py`:

```
chunk(document: Document) -> list[Document]
```

Internally, `chunk()` reads `document.metadata["source_type"]` and looks up the strategy in a registry dict:

```
CHUNKERS = {
    "github_code":   chunk_code,
    "github_pr":     chunk_prose,
    "github_issue":  chunk_prose,
    "github_commit": chunk_structured,
    "local_doc":     chunk_prose,
}
```

**Why a registry over an `if`/`elif` chain:** O(1) lookup, declarative, easy to extend. Adding a new source type is one new row in the dict. Adding a new strategy is one new function plus one new entry.

**Why a registry over strategy classes:** strategy classes are useful when each strategy carries significant per-instance configuration. At this stage, all chunkers are simple functions; the OO machinery would be ceremony.

**Alternatives considered for stage organization:**

- *Extractor-owned chunking* — each extractor emits chunks directly. Rejected because chunking logic would drift across extractors and fixing a chunking bug would mean editing every extractor.
- *Hint-based hybrid* — extractors emit Documents plus a `metadata["chunk_strategy"]` hint. Rejected as unnecessary indirection: source type already determines strategy.

### 7.3 Enrich (Stage 3)

**Module:** `enrichment/`. Three small modules:

- `hashing.py` — `content_hash(text) -> str`. SHA-256 truncated to a fixed length.
- `ids.py` — builds the structured chunk ID from `source_type`, `source_id`, and the chunk descriptor.
- `normalize.py` — coerces dates to ISO 8601, ensures consistent field names, fills defaults for optional metadata fields.

All enrichment functions are **pure** (no I/O, no DB, no network). This is deliberate — pure functions are trivially testable in isolation, and keeping them separate from the writer means tests don't need a Chroma instance.

### 7.4 Write (Stage 4)

**Module:** `storage/chroma_writer.py`.

**Responsibility:** take a list of fully enriched chunks and `upsert` them into a ChromaDB collection. Nothing else.

**Why `upsert` and not `add`:** `add` errors on duplicate IDs and accumulates duplicates across runs. `upsert` overwrites existing rows with matching IDs, making the pipeline idempotent — running it twice produces the same database state as running it once. See §8.

---

## 8. Re-ingestion Strategy

**Decision: rebuild-with-upsert.** Every pipeline run iterates all configured sources from scratch and writes via `upsert`.

| Strategy | Behavior | Tradeoff |
|----------|----------|----------|
| Drop-and-rebuild | Delete the collection, ingest from scratch every run. | Simple, wasteful, slow as data grows. |
| Incremental | Track what's been ingested; process only new/changed. Diff against source list to handle deletions. | Fast, but requires state tracking and careful deletion logic. |
| **Rebuild-with-upsert (chosen)** | Iterate everything fresh; write with `upsert`. Same source → same ID → overwritten in place. | Idempotent without state tracking. Doesn't handle deletions of source artifacts. |

### 8.1 Deletion Sweeper (Deferred)

Rebuild-with-upsert leaves one gap: if a source artifact is deleted between runs (a file is removed from the repo, an ADR is deleted from the docs folder), its old chunks remain in the database as orphans.

This problem applies *only* to current-state sources (`github_code`, `local_doc`). Append-only sources (`github_pr`, `github_commit`, `github_issue`) are immune by definition — closed and merged PRs stay in GitHub forever, commits are immutable.

**Future implementation:** add `last_ingested_at` to chunk metadata. After each pipeline run, delete any chunk with `source_type` in `{github_code, local_doc}` whose `last_ingested_at` is older than the current run's start time. ~10 lines.

**Deferred because:** at current data volumes, ghost chunks are rare and not noticeably hurting retrieval. Easy to add when needed.

---

## 9. Orchestration

**Module:** `pipeline.py` at the project root. The only file aware of all four stages.

### 9.1 Sequencing: Per-Source Loop

The orchestrator iterates sources sequentially, running all four stages to completion for each source before moving to the next:

```
for source in config.SOURCES:
    documents      = extract(source)
    chunks         = [c for d in documents for c in chunk(d)]
    enriched       = [enrich(c) for c in chunks]
    write(enriched)
```

**Alternatives considered:**

- *All-at-once (stage-major)* — extract everything, then chunk everything, then enrich, then write. Cleaner conceptually, but a Stage 4 failure wastes all earlier work and a Stage 1 failure leaves the system in an unclear state.
- *Parallel across sources* — runs sources concurrently. Rejected for now; see §9.4.

### 9.2 Error Handling: Skip-and-Log

When a single document or chunk fails (corrupt PDF, AST parser error, malformed metadata), the failing item is logged with enough context to debug, and the pipeline continues with the next item.

**Why not halt on error:** halting on the first malformed file is miserable when there are dozens to ingest, and the failure is usually item-specific rather than systemic.

**Why not quarantine** (write failures to a side file for replay): overengineered for current scale. Add later if replay becomes a real workflow.

### 9.3 Observability

Each stage emits simple counter prints:

```
[github] extracted 47 documents
[github] chunked into 234 chunks
[github] enriched 234 chunks (skipped: 2)
[github] wrote 234 chunks to chroma_db_v2
```

This is non-negotiable from day one. Without per-stage counters, debugging "why are no Slack messages showing up in retrieval?" becomes a guessing game. Counters reveal at which stage data is being lost.

### 9.4 Parallelism (Deferred)

Parallel execution is faster in principle, but at current scale (one repo, a small folder of docs) sequential execution runs the full pipeline in well under a minute. The complexity costs of parallelizing — interleaved logs, write contention on Chroma, GitHub API rate-limit pressure, harder error handling — outweigh the wall-clock gain.

When performance starts to matter, the order of operations should be:

1. **Batch embeddings** — most embedding models are dramatically faster on batches of 32–64 than one-at-a-time. Highest-leverage win, and not really "parallelism" — just batching.
2. **Concurrency within an extractor** — fetching 30 PRs concurrently from the GitHub API. Where the real I/O speedup lives.
3. **Parallelism across sources** — the original question. Reach for last.

The principle: profile before parallelizing. Apply concurrency to the actual bottleneck, not by default.

---

## 10. Configuration

**Module:** `config.py` at the project root. A plain Python module exporting constants.

**What lives in config:**

- The source list (which repos to ingest, which folders to scan).
- Chunk size and overlap parameters.
- ChromaDB path and collection name.
- Embedding model identifier (parameterized for future swaps; defaulted to Chroma's built-in for now).
- Header template strings for code chunks.

**What does not live in config:** API keys (those go in `.env` and are read via `python-dotenv`).

**Why plain Python over YAML or Pydantic:** simplest thing that works. `from config import SOURCES, CHUNK_SIZE` is dead-obvious to read. YAML adds a parsing layer; Pydantic adds dependency weight and a class hierarchy. Migrate when there's a real reason — non-developer editors, multi-environment configs, or runtime validation needs.

---

## 11. Module / Folder Structure

```
engineering-knowledge-agent/
├── extractors/                    # Stage 1 — already exists
│   ├── github_extractor.py
│   ├── local_file_extractor.py
│   └── (future: slack_extractor.py, image_extractor.py, ...)
├── chunkers/                      # Stage 2
│   ├── __init__.py                # public dispatcher + registry
│   ├── prose_chunker.py
│   ├── code_chunker.py
│   └── structured_chunker.py
├── enrichment/                    # Stage 3
│   ├── ids.py
│   ├── hashing.py
│   └── normalize.py
├── storage/                       # Stage 4
│   └── chroma_writer.py
├── pipeline.py                    # orchestrator
├── config.py                      # source list, chunk sizes, paths
├── data/                          # source data (already exists)
├── chroma_db_v2/                  # vector store (already exists)
└── DESIGN.md                      # this document
```

**Why `enrichment/` is separate from `storage/`:** enrichment is pure (no I/O), storage is not. Mixing them creates fixture-and-mock pain in tests. Keeping them separate means enrichment can be unit-tested with literal inputs, and storage tests can be the only ones that need a real Chroma instance.

**Why the chunkers package exposes a single public function:** downstream code never imports a specific strategy. `from chunkers import chunk` is the only line anyone outside the package writes. This means swapping chunking strategies is a one-file change with no ripple effect.

---

## 12. Recommended Build Order

Build bottom-up, from pure functions outward. Verify each piece before writing the next.

1. `enrichment/hashing.py` — `content_hash(text)`. ~5 lines. Test by calling twice with the same input.
2. `enrichment/ids.py` — structured ID builder. Test on synthetic inputs covering each source type and the edge cases in §5.3.
3. `enrichment/normalize.py` — date and field normalization.
4. `chunkers/prose_chunker.py` — section-level + recursive fallback. Test on `data/confluence/architecture_decision_001.md`.
5. `chunkers/code_chunker.py` — AST split + header. Test on a single Python file from the project itself.
6. `chunkers/structured_chunker.py` — pass-through (~2 lines).
7. `chunkers/__init__.py` — registry + dispatcher.
8. `storage/chroma_writer.py` — `upsert` wrapper.
9. `config.py` — declare sources, chunk sizes, paths.
10. `pipeline.py` — orchestrator.
11. End-to-end run on existing data. Inspect retrieval quality; tune.

---

## 13. Phase 4 Roadmap

Items deliberately deferred from the current phase:

### 13.1 Image Ingestion

Two strategies on the table, with a recommendation:

- **Describe-then-embed (recommended).** Run each image through Gemini's vision model with a structured prompt; embed the resulting description as a regular text chunk. Original image stored as a metadata reference for citation. Plays well with the silo detector — diagram descriptions are functionally equivalent to capability descriptions.
- **Multimodal embeddings.** Use a CLIP-style model that embeds images directly into the same space as text. Preserves visual detail but harder to debug and forces the whole stack onto one embedding model.

Open question: image extraction from inside `.docx` and `.pdf` files. `SimpleDirectoryReader` silently strips embedded images. Will need explicit extraction via `python-docx` or `pdfplumber` / `PyMuPDF`.

### 13.2 Meeting Transcript Ingestion

Whisper or Gemini for transcription. Chunk transcripts by speaker turn with `start_ts` and `end_ts` in metadata so citations can deep-link to the relevant moment in the original recording.

### 13.3 Silo Detector

The two-collection architecture previewed in §1 and §6.2:

- **`engineering_docs`** (current collection) — for "what does the system do today?" and "why was this built this way?" questions.
- **`code_capabilities`** (new) — one entry per function/class, where the entry text is an LLM-generated paragraph describing what the function *does* and what problem it *solves*. Built once at ingest time.

The silo detector is a two-stage retrieval:

1. Semantic search over `code_capabilities` finds existing functions whose described purpose overlaps with a proposed new feature.
2. For each candidate, the LLM judges overlap (none / partial / substantial) and surfaces related PRs and ADRs as supporting evidence.

The headers chosen for code chunks in §6.2 are explicitly designed to be the input to the description-generator that builds this collection.

### 13.4 Staleness Warnings

Made possible by the `date` and `content_hash` fields in metadata. UI flags chunks older than a threshold (say, 18 months for ADRs) as potentially outdated, especially when retrieved alongside newer chunks that contradict them.

### 13.5 Reranking

Section-level prose chunks score noisier than paragraph-level by design. When retrieval feels imprecise, add a reranking stage: pull the top 20 candidates by vector similarity, then run a cross-encoder (or the LLM itself) to re-score them against the query. Standard pattern; cheap to add when needed.

### 13.6 Deletion Sweeper

See §8.1. ~10 lines of code keyed off a `last_ingested_at` timestamp on each chunk.

### 13.7 Evaluation Harness

A small YAML or JSON file of (question, expected-source) pairs that can be replayed before and after every change. Without it, "is this change actually helping?" becomes subjective. Aim for 15–20 representative queries covering both question types (history and silo).

---

## 14. Decision Index

A flat reference of every decision locked during the design phase.

| # | Decision | Choice | Rationale (short) |
|---|----------|--------|-------------------|
| 1 | Prose chunking | Section-level + recursive fallback | Preserves "why" reasoning that spans paragraphs. |
| 2 | Code chunking | AST + enriched textual header | Restores file-level context that pure AST splits lose. Seeds future capability descriptions. |
| 3 | `source_type` vocabulary | Flat Style 1 — five active values | Simpler filtering; `$in` covers grouping needs. |
| 4 | Image ingestion | Deferred to Phase 4 | Out of scope until text pipeline is solid. |
| 5 | ID scheme | Structured + `content_hash` metadata field | Readable IDs, clean upserts, content-change detection. |
| 6 | Re-ingestion | Rebuild with `upsert` | Idempotent without state tracking. |
| 7 | Deletion sweeper | Deferred | Negligible impact at current scale. |
| 8 | Extract/chunk separation | Strict (Option A) | One place to change chunking; extractors don't drift. |
| 9 | Dispatcher pattern | Registry dict (Style 2) | O(1) lookup, declarative, trivially extensible. |
| 10 | Folder structure | Four-stage layout | Maps cleanly to pipeline shape. |
| 11 | Inter-stage data shape | LlamaIndex `Document` | Already used by extractors; no benefit to a custom class. |
| 12 | Orchestration | Per-source sequential | Debuggable, partial-progress-friendly, parallelism deferred. |
| 13 | Error handling | Skip-and-log | Continue past per-item failures during ingest. |
| 14 | Observability | Per-stage counter prints | Non-negotiable for debugging retrieval gaps. |
| 15 | Configuration | Plain Python module | Simplest thing that works at this scale. |

---

*Last updated: design phase complete; implementation begins with `enrichment/hashing.py`.*
