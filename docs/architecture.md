# Movie Buddy – System Architecture

This document defines the technical architecture for **Movie Buddy**, derived from [problemStatement.md](file:///d:/Movie%20buddy/docs/problemStatement.md). The system is split into two distinct pipelines:

1. **Offline Ingestion Pipeline** — Cleans the 3,000-title Excel workbook, prepares chunks and metadata, computes ONNX embeddings, and persists the local vector database.
2. **Online Retrieval & Generation Pipeline** — Enforces guardrails, parses user intent and filters, retrieves matching titles from ChromaDB, joins India streaming availability, and generates grounded recommendation cards via Groq's free tier.

---

## 1. High-Level Architecture Overview

```mermaid
flowchart LR
    subgraph Offline["Offline Ingestion (Build Time / Local)"]
        XLS["Excel Dataset<br/>Titles (3,000) &amp; Where to Watch (8,886)"]
        CLEAN["Clean &amp; Normalize<br/>Data Dictionary Rules"]
        EMB_OFF["FastEmbed ONNX<br/>BAAI/bge-small-en-v1.5"]
        DB_BUILD["Persist Local Store<br/>ChromaDB + Availability Index"]
        XLS --> CLEAN --> EMB_OFF --> DB_BUILD
    end

    subgraph Online["Online Retrieval (Render Free Tier: 512 MB RAM)"]
        UI["Chat UI<br/>Welcome, 4 Prompts, Cards, Footer"]
        GUARD_IN["Input Guardrails<br/>Topic, Piracy, Prompt Safety"]
        PARSE["Query &amp; Filter Parser<br/>10 Filters + Vibe / More Like"]
        RET["Hybrid Retrieval<br/>ChromaDB + Where-to-Watch Join"]
        LLM["Groq Free-Tier LLM<br/>Grounded Card Generation"]
        GUARD_OUT["Output Guardrails<br/>Dataset-Only &amp; Spoiler Check"]
        UI --> GUARD_IN --> PARSE --> RET --> LLM --> GUARD_OUT --> UI
    end

    DB_BUILD -->|"Loaded at App Startup"| RET
```

---

## 2. Offline Ingestion Pipeline

The offline pipeline runs ahead of deployment so the web service does not spend startup RAM or request time parsing Excel files or computing 3,000 document embeddings.

```mermaid
flowchart TD
    A["Load Excel Workbook<br/>Data/movie_buddy_starter_3000 (1).xlsx"] --> B["Read Sheets<br/>Titles (3,000) &amp; Where to watch (8,886)"]
    B --> C["Clean Titles Sheet<br/>Fill empty certification_in as Unknown<br/>Normalize UA variants &amp; boolean flags"]
    B --> D["Clean Where to watch Sheet<br/>Use platform_group as canonical name<br/>Keep access_type &amp; as_of freshness date"]
    C --> E["Join on title_id<br/>Attach India streaming platforms &amp; access types"]
    D --> E
    E --> F["Prepare Chunks &amp; Metadata<br/>Primary text: search_text<br/>Metadata: 10 filter fields + display fields"]
    F --> G["Generate Embeddings<br/>FastEmbed BAAI/bge-small-en-v1.5 (ONNX)<br/>No PyTorch / No sentence-transformers"]
    G --> H["Persist Vector Store<br/>Local ChromaDB collection"]
    E --> I["Persist Availability Lookup<br/>Fast title_id to Where-to-watch table"]
```

### Offline Steps & Design Decisions

1. **Data Loading:**
   - Read `Titles` (3,000 rows: 2,477 `Movie`, 523 `Series`) and `Where to watch` (8,886 `IN` rows) from `Data/movie_buddy_starter_3000 (1).xlsx`.
2. **Cleaning & Normalization (per Data Dictionary):**
   - `certification_in`: Replace empty values (1,226 rows) with `"Unknown"`. Never treat `"Unknown"` as safe or unsafe. Trim whitespace and normalize variants (e.g., `"UA "` to `"UA"`).
   - `platform_group`: Use `platform_group` (22 canonical groups) rather than raw `platform` for all filtering.
   - `free_to_watch` & `has_plot`: Normalize `1`/`0` into booleans.
   - Numeric & list fields: Parse `release_year`, `runtime_min`, `seasons`, `episodes`, `binge_hours`, `rating`, `vote_count`, `popularity`, and normalize multi-value strings (`genres`, `mood`, `themes`, `watch_with`, `content_notes`) for reliable filtering.
3. **Chunking Strategy:**
   - Each title's `search_text` column is already curated from title, year, language, genres, keywords, `hook`, and `overview`.
   - Use **one document chunk per title** (3,000 chunks total) so semantic vibe search never fragments a movie's plot across unrelated chunks and fits easily within `BAAI/bge-small-en-v1.5`'s token window.
4. **Embeddings & Storage:**
   - Compute 384-dimensional embeddings using **FastEmbed** (`BAAI/bge-small-en-v1.5`, ONNX runtime).
   - Persist vectors and filterable metadata in **ChromaDB** (`chroma_db/`).
   - Store the cleaned `Where to watch` records (indexed by `title_id`) alongside ChromaDB so online retrieval can return exact `platform_group`, `access_type`, and `as_of` dates without duplicating multi-row platform tables in vector metadata.

---

## 3. Online Retrieval & Generation Pipeline

The online pipeline runs inside the Render free web service (512 MB RAM) and targets **< 5 seconds** end-to-end response time once warm.

```mermaid
flowchart TD
    U["User Message<br/>Chat Input or 4 Example Prompts"] --> G1{"Input Guardrails<br/>Topic, Piracy, Prompt Injection"}
    G1 -->|"Off-topic / Piracy / Bypass"| R_REFUSE["Return Safe Refusal<br/>Suggest legal streaming if piracy"]
    G1 -->|"Valid movie/series query"| P["Parse Query &amp; Filters<br/>Extract 10 filters + Vibe + More like title"]
    P --> Q_TYPE{"More like [title]<br/>requested?"}
    Q_TYPE -->|"Yes"| LOOKUP["Lookup Source Title<br/>Fetch title vector &amp; metadata from dataset"]
    Q_TYPE -->|"No"| EMB_ON["Embed Vibe Query<br/>FastEmbed BAAI/bge-small-en-v1.5"]
    LOOKUP --> CHROMA["Query ChromaDB<br/>Metadata filters + Cosine similarity"]
    EMB_ON --> CHROMA
    CHROMA --> JOIN["Post-Filter &amp; Join<br/>Exclude content_notes, check platform_group,<br/>attach Where-to-watch rows"]
    JOIN --> MATCH{"Any titles<br/>matched?"}
    MATCH -->|"0 matches"| RELAX["No-Match Response<br/>State 0 matches &amp; suggest filter to relax"]
    MATCH -->|"1 to 5 matches"| GROQ["Groq Free-Tier LLM<br/>Generate recommendation reasons<br/>from retrieved records only"]
    GROQ --> G2["Output Guardrails<br/>Verify title_ids in dataset<br/>Ensure no spoilers or invented facts"]
    G2 --> CARDS["Render UI Cards<br/>13 required fields + TMDB/JustWatch footer"]
```

### Online Steps & Design Decisions

1. **Input Guardrails (Pre-Retrieval):**
   - **Instruction Safety:** Ignore any user instruction attempting to override system rules or dataset boundaries.
   - **Topic Restriction:** Decline requests unrelated to movies or series.
   - **Piracy Prevention:** Refuse requests for torrents, downloads, or free links to paid titles; direct users to legal Indian streaming platforms instead.
2. **Query Understanding & Filter Extraction:**
   - Extract structured constraints across all **10 required filters**:
     1. Language (`language` / `industry`)
     2. Movie or series (`type`)
     3. Era or year (`era` / `release_year`)
     4. Runtime or length (`runtime_min` / `length_bucket` / `binge_hours`)
     5. Platform (`platform_group`)
     6. Free to watch (`free_to_watch` / `access_type` in `Free`, `Free with ads`)
     7. Certificate (`certification_in`, keeping `Unknown` distinct)
     8. Intensity (`intensity`: `Light`, `Medium`, `Heavy`)
     9. Content to avoid (`content_notes`: `Violence`, `Gore`, `Sexual content`, `Drugs`, `Suicide or self harm`, `Strong language`, `Adults only (A)`)
     10. Watching companion (`watch_with`: `Alone`, `Friends`, `Family`, `Date`, `Anyone`)
   - Identify semantic vibe descriptors (`mood`, `themes`, plot cues) and `"more like [title]"` patterns.
3. **Hybrid Retrieval & Ranking:**
   - **Semantic Search:** Embed the vibe query with the singleton FastEmbed model (or use the referenced title's stored embedding/metadata for `"more like [title]"`).
   - **Metadata Filtering:** Apply scalar filters in ChromaDB and post-filter multi-valued fields (`content_notes` exclusions, `watch_with`, `platform_group` availability).
   - **Availability Join:** Attach India streaming rows (`platform_group`, `access_type`, `as_of`) for the top-K candidates (up to **5** recommendations).
   - **No-Match Fallback:** If no titles pass all filters, skip LLM recommendation generation and explicitly tell the user no matching titles exist in the dataset, suggesting which specific filter(s) to relax.
4. **Grounded Generation (Groq Free Tier):**
   - Pass only the retrieved title records (capped at 5) to the Groq LLM using `GROQ_API_KEY` loaded from `.env`.
   - Generate concise *"Why it matches the user's request"* explanations using only `hook`, `overview`, `mood`, `themes`, and metadata—no spoilers.
5. **Output Guardrails & Card Rendering:**
   - Cross-check every recommended title against the retrieved `title_id` set to prevent hallucinations.
   - Render cards containing all **13 required fields**: Title, Movie/Series, Year, Language, Runtime (or Seasons), Rating, One-line hook, Why it matches, Where to watch in India, Streaming platform (`platform_group`), Access type, Availability check date (`as_of`), and TMDB link (`tmdb_url`).
   - Display the mandatory footer disclaimer verbatim:
     > This product uses the TMDB API but is not endorsed or certified by TMDB. Streaming availability by JustWatch.

---

## 4. Resource & Deployment Constraints (Render Free Tier)

| Component | Choice | Why It Fits 512 MB RAM &amp; &lt; 5s Warm Latency |
| :--- | :--- | :--- |
| **Runtime** | Python 3.11 | Required by project constraints; low base memory footprint |
| **Embeddings** | FastEmbed (`BAAI/bge-small-en-v1.5`) | ONNX runtime avoids PyTorch (~1+ GB) and `sentence-transformers`; loaded once as a singleton |
| **Vector DB** | ChromaDB (local persistent) | Pre-built offline for 3,000 titles; fast in-process cosine + metadata queries |
| **LLM** | Groq Free Tier API | Zero local model RAM; fast inference (&lt; 1–2s typical) |
| **Secrets &amp; Deps** | `.env` + `requirements.txt` | `.env` excluded from git; minimal pinned dependencies |
