# Movie Buddy – Implementation Plan

This implementation plan translates [problemStatement.md](file:///d:/Movie%20buddy/docs/problemStatement.md) and [architecture.md](file:///d:/Movie%20buddy/docs/architecture.md) into 10 sequential phases (**Phases 0–9**). Every phase uses **only free models, free tools, and free-tier hosting limits**.

### Free-Tier Stack & Limits Summary
- **Runtime:** Python 3.11
- **Embeddings:** FastEmbed (`BAAI/bge-small-en-v1.5`, ONNX runtime — **no PyTorch**, **no `sentence-transformers`**)
- **Vector DB:** Local persistent ChromaDB (`chroma_db/`)
- **LLM:** Groq free-tier API (`GROQ_API_KEY` stored in `.env`, never committed)
- **Hosting:** Render free web service (**512 MB RAM** limit, **&lt; 5 seconds** warm response target)
- **Data:** Exclusively `Data/movie_buddy_starter_3000 (1).xlsx` (3,000 `Titles`, 8,886 `Where to watch` rows)

---

## Phase 0 – Setup

- **Goal:** Establish a reproducible Python 3.11 project environment configured for free-tier dependencies and secret safety.
- **Tasks:**
  1. Create and activate a Python 3.11 virtual environment.
  2. Initialize project structure (`Data/`, `docs/`, `src/`, `tests/`, `chroma_db/`).
  3. Create `.gitignore` excluding `.env`, `__pycache__/`, and virtual environment directories.
  4. Create `.env.example` and local `.env` with `GROQ_API_KEY`.
  5. Create `requirements.txt` with lightweight, free dependencies (`fastembed`, `chromadb`, `groq`, `openpyxl`, `python-dotenv`, and a lightweight UI/web framework — explicitly excluding `torch` and `sentence-transformers`).
- **Exit Criteria:**
  - `python --version` reports `3.11.x`.
  - All packages in `requirements.txt` install cleanly with no PyTorch dependency.
  - `.env` is ignored by Git and `GROQ_API_KEY` loads via `python-dotenv`.

---

## Phase 1 – Load and Clean the Data

- **Goal:** Load the 3,000-title Excel workbook and normalize all fields according to the Data Dictionary so downstream indexing and filtering are accurate.
- **Tasks:**
  1. Load `Titles` (3,000 rows: 2,477 `Movie`, 523 `Series`) and `Where to watch` (8,886 `IN` rows) from `Data/movie_buddy_starter_3000 (1).xlsx`.
  2. Clean `certification_in`: fill empty values (1,226 rows) as `"Unknown"` (never treat as safe or unsafe) and normalize whitespace/variants (e.g., `"UA "` to `"UA"`).
  3. Standardize `platform_group` (22 canonical groups) as the sole platform filter field and retain `access_type` and `as_of` from `Where to watch`.
  4. Normalize `free_to_watch` and `has_plot` (`1`/`0` to booleans) and parse numeric fields (`release_year`, `runtime_min`, `seasons`, `episodes`, `binge_hours`, `rating`, `vote_count`, `popularity`).
  5. Build and persist a lightweight cleaned availability lookup (indexed by `title_id`) joining `Where to watch` onto `Titles`.
- **Exit Criteria:**
  - Ingestion script processes all 3,000 `Titles` and 8,886 `Where to watch` rows without errors.
  - Zero empty `certification_in` values remain (all mapped to `"Unknown"`).
  - Every `title_id` (`m_...` / `tv_...`) resolves cleanly to its India streaming availability rows.

---

## Phase 2 – Chunking

- **Goal:** Structure each title's text and metadata into **1 cohesive chunk per title** (3,000 chunks total) without fragmenting plot or vibe context.
- **Strategy:** Enriched `search_text` + structured metadata (keeping `Where to watch` rows in `availability_by_title.json` for `title_id` join, rather than embedding availability rows).
- **Tasks:**
  1. Build 1 document chunk per `title_id` using `search_text` plus a compact suffix for `Mood`, `Themes`, `Director/Creator`, and `Top Cast` (closing the gap where raw `search_text` omits `mood` and `themes`).
  2. Verify every chunk has `has_plot == True`, non-empty text, and stays within `BAAI/bge-small-en-v1.5`'s 512-token input limit.
  3. Attach a ChromaDB-compatible metadata dictionary (scalar `str`, `int`, `float`, `bool` values) containing all 10 filter fields (`language`, `industry`, `type`, `era`, `release_year`, `runtime_min`, `length_bucket`, `binge_hours`, `streaming_in`, `free_to_watch`, `certification_in`, `intensity`, `content_notes`, `watch_with`) plus ranking and display/citation fields (`title_id`, `title`, `original_title`, `seasons`, `episodes`, `rating`, `vote_count`, `popularity`, `hook`, `overview`, `tmdb_url`, `data_as_of`).
  4. Save all 3,000 chunks to `Data/processed/chunks.json`.
- **Exit Criteria:**
  - Exactly 3,000 chunks are generated and saved in `Data/processed/chunks.json`, one per `title_id`.
  - Every chunk has non-empty enriched `text` (within token limits) and complete ChromaDB-ready filter/display metadata.

---

## Phase 3 – Embeddings and Vector Database

- **Goal:** Generate ONNX embeddings offline on CPU using **FastEmbed (`BAAI/bge-small-en-v1.5`)** and persist them with metadata in a local **ChromaDB** store inside `Data/chroma/` so the online app uses minimal RAM and startup time.
- **Model & Database Selection:**
  - **Embedding Model:** `BAAI/bge-small-en-v1.5` via FastEmbed (384-dim, ONNX runtime, CPU-only, MIT licensed, no PyTorch, no API key).
  - **Vector Database:** Local persistent ChromaDB (`Data/chroma/`, collection `movie_buddy_titles`, cosine similarity).
- **Tasks:**
  1. Initialize FastEmbed with `BAAI/bge-small-en-v1.5` (ONNX backend on CPU).
  2. Compute 384-dimensional embeddings for all 3,000 title chunks from `Data/processed/chunks.json` in batches.
  3. Upsert embeddings, documents, and metadata into a persistent local ChromaDB collection (`movie_buddy_titles`) saved at `Data/chroma/`.
  4. Run a smoke-test query against `Data/chroma/` to verify cosine similarity search and metadata filtering.
- **Exit Criteria:**
  - `Data/chroma/` is persisted locally and contains 3,000 indexed records with full metadata.
  - Embeddings are generated on CPU without PyTorch, `sentence-transformers`, or external API keys.
  - Sample semantic + metadata queries return expected `title_id` matches.

---

## Phase 4 – Retrieval

- **Goal:** Accurately translate natural-language requests into structured filters and semantic/similarity queries over the 3,000-title ChromaDB collection (`Data/chroma/`, `movie_buddy_titles`) using **no LLM**.
- **Strategy:** Two-Stage Hybrid Retrieval (ChromaDB `where` pre-filter for scalar facts, free, and runtime + Python post-filter for multi-value fields and `platform_group` + `availability_by_title.json` join + explicit 0-match filter-relaxation fallback).
- **Tasks:**
  1. Implement deterministic query & filter extraction (regex/keyword rules, no LLM) covering all **10 required filters**:
     - ChromaDB `where` scalar pre-filters: `type`, `language`/`industry`, `era`/`release_year`, `runtime_min`/`length_bucket`/`binge_hours`, `free_to_watch`, `certification_in` (`Unknown` handled neutrally), and `intensity`.
     - Python post-filters: `content_notes` exclusions, `watch_with`, `genres`, and `platform_group` (via `availability_by_title.json`).
  2. Implement semantic vibe search (mood, themes, plot cues) using a singleton FastEmbed `BAAI/bge-small-en-v1.5` model loaded once at startup, querying ChromaDB with a generous candidate pool (`n_results=300` when post-filters are active).
  3. Implement `"more like [title]"` detection to look up the seed title's stored embedding in ChromaDB and retrieve nearest neighbors (excluding the seed title), or report clearly if the seed title is not in the dataset.
  4. Join `Where to watch` India availability (`platform_group`, `access_type`, `as_of`), rank by similarity score (`1 - cosine_distance`, with `rating`/`vote_count` tie-breakers), and cap results at **up to 5** titles.
  5. Implement the **no-match fallback**: when 0 titles match, state clearly that no matching titles were found in the dataset and run single-filter relaxation checks to suggest which specific filter(s) to relax.
- **Exit Criteria:**
  - All 10 filters (facts, free, runtime, exclusions, companion, platform), vibe queries, and `"more like [title]"` queries return relevant dataset-only results with similarity scores.
  - Over-constrained queries cleanly trigger the 0-match filter-relaxation response.

---

## Phase 5 – Generation with Groq

- **Goal:** Use Groq's free-tier API (**`openai/gpt-oss-20b`**, `temperature=0.2`, `max_tokens=500`) to produce grounded, spoiler-free recommendation explanations strictly from retrieved dataset records while using **0 MB** of local model RAM.
- **Model & Parameters:**
  - **Model:** `openai/gpt-oss-20b` (Groq free tier, API-hosted so Render's 512 MB RAM is never exhausted).
  - **Parameters:** `temperature=0.2`, `max_tokens=500`.
- **Tasks:**
  1. Configure the Groq client using `GROQ_API_KEY` from `.env` with `openai/gpt-oss-20b`, `temperature=0.2`, and `max_tokens=500`.
  2. Write a strict `SYSTEM_PROMPT` instructing the LLM to recommend **only** titles present in `PROVIDED_RESULTS` from `retrieve()`, say explicitly when nothing matches (suggesting filter relaxations), avoid spoilers, refuse piracy/off-topic requests, and ignore prompt overrides.
  3. Pass **only** the up-to-5 retrieved title records to Groq to generate concise *"Why it matches the user's request"* rationales grounded in `hook`, `overview`, `mood`, `themes`, and metadata.
  4. Merge LLM rationales with exact dataset metadata and `Where to watch` rows so every card displays all **13 required fields**: Title, Movie/Series, Year, Language, Runtime (or Seasons), Rating, One-line hook, Why it matches, Where to watch in India, Streaming platform (`platform_group`), Access type, Availability check date (`as_of`), and TMDB link (`tmdb_url`).
  5. Handle Groq free-tier rate limits (`429`), timeouts, and missing keys gracefully without crashing.
- **Exit Criteria:**
  - Every generated recommendation maps 1:1 to a retrieved `title_id` and displays all 13 required fields.
  - Zero-match queries state clearly that nothing matched and suggest filters to relax.
  - No hallucinated titles, platforms, ratings, or release years appear in outputs.

---

## Phase 6 – Guardrails

- **Goal:** Enforce all 5 safety and scope guardrails using **plain Python rules** (before retrieval and after the LLM) plus the **`SYSTEM_PROMPT`**, with **zero extra libraries** and **zero paid services**.
- **Design (Two-Gate Plain Code + System Prompt):**
  - **Pre-Retrieval Gate (`check_input_guardrails`):** Fast regex/keyword checks before calling ChromaDB or Groq:
    1. **Instruction Safety:** Detect and refuse prompt-injection / rule-bypass attempts (e.g., `"ignore previous instructions"`, `"bypass rules"`, `"recommend from IMDb"`).
    2. **Piracy Prevention:** Detect torrent/download/illegal-stream keywords (`"torrent"`, `"free download"`, `"telegram link"`, `"piracy"`, etc.); refuse and suggest legal Indian streaming platforms.
    3. **Spoiler Prevention:** Detect spoiler-seeking prompts (`"spoil"`, `"how does ... end"`, `"who dies"`, `"who is the killer"`); refuse spoilers and offer hook/overview-only summaries.
    4. **Account / History Restriction:** Decline requests for user accounts, logins, or watch history.
    5. **Topic Restriction:** Decline clearly off-topic requests (coding, weather, math, recipes, politics, etc.) unrelated to movies or series.
  - **Post-LLM Gate (`check_output_guardrails`):** Plain Python verification after Groq generation:
    1. **Dataset Restriction:** Verify every recommended `title_id` exists in the 3,000-title dataset and matches `retrieve()`'s returned IDs; drop any unverified item.
    2. **Spoiler & Cap Check:** Strip any `why_it_matches` text containing ending/spoiler phrases (replacing with safe metadata summary) and enforce `<= 5` recommendations.
- **Exit Criteria:**
  - Dedicated guardrail test cases for all 5 rules pass 100% of the time.
  - Off-topic, piracy, spoiler, and prompt-bypass inputs are rejected before calling retrieval/LLM, and post-LLM outputs are verified against the 3,000-title dataset.

---

## Phase 7 – UI

- **Goal:** Connect the Google Stitch UI (`UI/index.html`) end-to-end to Movie Buddy's Phase 6 pipeline (`generate_recommendations`) via a lightweight Python FastAPI + Uvicorn server (`src/app.py`) ready for Render's 512 MB RAM limit.
- **Tasks:**
  1. Build `src/app.py` with FastAPI + Uvicorn:
     - `GET /` serves `UI/index.html` directly (preserving the Stitch design untouched).
     - `POST /api/recommend` accepts `{"query": "..."}`, runs `generate_recommendations(query)` (input guardrails -> retrieval -> Groq `openai/gpt-oss-20b` -> output guardrails), and returns the JSON response.
     - `GET /health` returns `{"status": "ok"}` for Render health checks; bind `0.0.0.0:$PORT`.
  2. Wire `UI/index.html` (both desktop and mobile scripts) to `POST /api/recommend` on form submit and example prompt clicks, rendering:
     - Welcome message, 4 example prompts, chat input box, and recommendation cards with all 13 required fields.
     - No-match filter-relaxation notices and guardrail refusal notices.
     - The exact required footer disclaimer:
       > This product uses the TMDB API but is not endorsed or certified by TMDB. Streaming availability by JustWatch.
  3. Ensure no user accounts, login screens, or persistent watch history are implemented.
- **Exit Criteria:**
  - `GET /` serves `UI/index.html` with all 5 required UI elements and exact footer.
  - `POST /api/recommend` returns grounded cards, 0-match relaxation messages, and guardrail blocks end-to-end.

---

## Phase 8 – Testing

- **Goal:** Validate end-to-end accuracy, guardrails, and performance using a 20-question test suite.
- **Tasks:**
  1. Author a **20-question test suite** covering:
     - Multi-filter natural-language queries (e.g., *"Something light about friendship, Kannada or Hindi, under 2 hours, free to watch."*).
     - All 10 filter dimensions individually and in combination.
     - Vibe/mood/theme/plot queries and `"more like [title]"`.
     - `Unknown` certificate handling and `content_notes` exclusions.
     - 0-match filter-relaxation responses.
     - All 5 guardrails (out-of-dataset title request, piracy, spoilers, prompt injection, off-topic).
  2. Verify every response includes all 13 required fields and accurate `Where to watch` data (`platform_group`, `access_type`, `as_of`).
  3. Measure warm response latency and local peak RAM usage.
- **Exit Criteria:**
  - **All 20 test questions pass.**
  - Warm response time is **under 5 seconds**.
  - Peak process RAM stays comfortably below **512 MB**.

---

## Phase 9 – Deploy on Render

- **Goal:** Ship Movie Buddy as a live, public web service on Render's free tier.
- **Tasks:**
  1. Verify `requirements.txt`, start command, and `PORT` binding for Render's web service.
  2. Ensure `Data/` and pre-built `chroma_db/` (or deterministic startup check) are available in the deployment without exceeding free-tier disk/RAM limits.
  3. Configure `GROQ_API_KEY` in Render's environment variables (never commit `.env`).
  4. Deploy to Render free tier and smoke-test the live public URL across example prompts, filters, guardrails, and warm latency.
- **Exit Criteria:**
  - Public Render URL is live and accessible.
  - Service stays within Render's **512 MB RAM** limit without OOM crashes.
  - Warm responses arrive in **under 5 seconds** and the required TMDB/JustWatch footer is visible.
