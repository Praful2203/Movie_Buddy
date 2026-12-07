# Movie Buddy – Problem Statement & Full Project Context

## 1. Overview

**Movie Buddy** is a RAG-based (Retrieval-Augmented Generation) chatbot that recommends movies and series based on a user's mood, interests, and vibe, and tells users where they can legally watch those titles in India.

The chatbot answers **exclusively** from a fixed starter dataset of **3,000 movie and series titles** (`Data/movie_buddy_starter_3000 (1).xlsx`, referenced as `data/movie_buddy_starter_3000.xlsx` in the original problem statement).

### Target Users
- College students.
- Anyone who spends more time choosing what to watch than actually watching.

---

## 2. Data Source & Dataset Context

**Only permitted data source:** `Data/movie_buddy_starter_3000 (1).xlsx` (3,000 titles, snapshot `data_as_of = 2026-11-21`).

The workbook contains four sheets:
1. **`Titles`** — 3,000 rows (2,477 `Movie`, 523 `Series`) across 10 languages/industries:
   - Indian: `Hindi` / `Bollywood` (450), `Tamil` / `Kollywood` (250), `Telugu` / `Tollywood` (250), `Malayalam` / `Mollywood` (250), `Kannada` / `Sandalwood` (250).
   - International: `English` / `Hollywood and English` (1,100), `Korean` (200), `Japanese` (120), `Spanish` (80), `French` (50).
2. **`Where to watch`** — 8,886 India (`region = IN`) streaming availability rows linked to `Titles` via `title_id`.
3. **`Data dictionary`** — Column-level definitions, sources, and intended usage.
4. **`Sources and credits`** — Attribution, licensing, and freshness rules.

### Key Data Rules & Cleaning Notes
- **Platform names:** Always use `platform_group` for platform filtering (22 groups: `Apple TV`, `YouTube`, `JioHotstar`, `Amazon Prime Video`, `Netflix`, `Amazon (rent or buy)`, `Vi Movies and TV`, `ZEE5`, `Prime Video add on`, `Sun NXT`, `MX Player`, `SonyLIV`, `Apple TV add on`, `Other`, `Lionsgate Play`, `ManoramaMAX`, `Crunchyroll`, `aha`, `MUBI`, `ShemarooMe`, `Hungama Play`, `Google Play Movies`).
- **Certificates (`certification_in`):** Treat empty/missing values (1,226 rows) as **`Unknown`** — never assume `Unknown` is safe or unsafe. Normalize whitespace/variants during cleaning (observed values include `UA`, `UA `, `U/A`, `U`, `A`, `U/A 16+`, `U/A 13+`, `U/A 7+`).
- **Boolean/flag fields:** `free_to_watch` is stored as `1` (710 titles) / `0` (2,290 titles); `has_plot` is `1` for all 3,000 rows.
- **Length buckets (`length_bucket`):** Observed values include `Under 1.5 hrs` (73), `1.5 to 2 hrs` (667), `2 to 2.5 hrs` (1,071), `Over 2.5 hrs` (653), `Short episodes (under 30 min)` (119), `Episodes 30 to 50 min` (73), `Long episodes (over 50 min)` (59), and empty (285).
- **Intensity (`intensity`):** `Light` (1,116), `Medium` (1,311), `Heavy` (573).
- **Access types (`access_type`):** `Subscription` (4,472), `Rent` (2,103), `Buy` (1,274), `Free with ads` (1,018), `Free` (19).
- **Attribution:** Movie/series data from TMDB; streaming availability from JustWatch via TMDB.

---

## 3. Data Dictionary

### Sheet 1: `Titles`

| Column | Meaning | Source | Used For |
| :--- | :--- | :--- | :--- |
| `title_id` | Unique ID. `m_` for movies, `tv_` for series | Built from TMDB ID | Join key |
| `type` | `Movie` or `Series` | TMDB | Filter |
| `title` | English title | TMDB | Display |
| `original_title` | Title in its original language | TMDB | Display |
| `language` | Original language | TMDB | Filter |
| `industry` | `Sandalwood`, `Bollywood`, `Kollywood`, `Tollywood`, `Mollywood`, `Hollywood and English`, `Korean`, `Japanese`, `Spanish`, `French` | Derived from language | Filter |
| `origin_country` | Country codes | TMDB | Filter |
| `release_year` | Year of release or first episode | TMDB | Filter |
| `era` | Decade, e.g. `1990s`, `2010s`. The user chooses it, nothing is forced | Derived | Filter |
| `runtime_min` | Movie length, or average episode length for a series | TMDB | Filter |
| `length_bucket` | `Under 1.5 hrs`, `1.5 to 2 hrs`, `2 to 2.5 hrs`, `Over 2.5 hrs`, or episode length band | Derived | Filter |
| `seasons` | Number of seasons (series only) | TMDB | Filter |
| `episodes` | Number of episodes (series only) | TMDB | Filter |
| `binge_hours` | Episodes x episode length, in hours (series only) | Derived | Filter |
| `status` | `Ended`, `Returning Series`, `Canceled` (series only) | TMDB | Filter |
| `certification_in` | India certificate: `U`, `UA`, `A` and TV equivalents. Often empty: treat empty as `Unknown`, never as safe or unsafe | TMDB | Filter and guardrail |
| `genres` | Genres | TMDB | Filter and vibe |
| `keywords` | Community tags like `friendship`, `coming of age`, `time loop` | TMDB | Vibe |
| `mood` | Up to 3 moods (AI hint for chips and filters; vibe search itself uses embeddings). Checked against genres | Generated: embedding similarity + genre hints | Filter and display |
| `themes` | `Friendship`, `First love`, `Family`, `College life`, `Coming of age`, `Underdog` and more | Generated from TMDB keywords | Filter and display |
| `intensity` | `Light`, `Medium`, `Heavy` | Generated by rules | Filter |
| `watch_with` | `Alone`, `Friends`, `Family`, `Date` (also `Anyone` in dataset) | Generated by rules | Filter |
| `content_notes` | `Violence`, `Gore`, `Sexual content`, `Drugs`, `Suicide or self harm`, `Strong language`, `Adults only (A)` | TMDB keywords + certificate | Guardrail |
| `hook` | One-line pitch: official tagline, else first plot sentence | TMDB | Display |
| `overview` | Official one-paragraph plot | TMDB | Vibe and display |
| `director_or_creator` | Director (movie) or creator (series) | TMDB | Display and filter |
| `top_cast` | Top 3 billed cast | TMDB | Display and filter |
| `rating` | Average audience rating out of 10 | TMDB | Rank and filter |
| `vote_count` | How many people rated it | TMDB | Rank |
| `popularity` | TMDB popularity score | TMDB | Rank, hidden gems |
| `streaming_in` | Main platforms where it streams in India (subscription or free). Rent, buy, and paid add-on channels are in the `Where to watch` sheet | JustWatch via TMDB | Filter and display |
| `free_to_watch` | `TRUE` (`1`) if free or free with ads somewhere in India | JustWatch via TMDB | Filter |
| `watch_page_url` | Page listing every legal place to watch it | JustWatch via TMDB | Display |
| `poster_url` | Poster image link | TMDB | Display |
| `tmdb_url` | TMDB page (citation) | TMDB | Citation |
| `imdb_url` | IMDb page link | TMDB external IDs | Display |
| `has_plot` | `FALSE` (`0`) when TMDB has no English plot yet | Derived | Quality check |
| `search_text` | Exact text that gets turned into an embedding | Built from the columns above | Embedding input |
| `data_as_of` | Date the row was fetched (`2026-11-21`) | Pipeline | Freshness |

### Sheet 2: `Where to watch`

| Column | Meaning | Source | Used For |
| :--- | :--- | :--- | :--- |
| `title_id` | Links to `Titles` | Pipeline | Join key |
| `title` | Title for readability | TMDB | Display |
| `platform` | Raw platform name (`Netflix`, `Amazon Prime Video`, `JioHotstar`, `ZEE5`, `SonyLIV`, `aha`, `Sun NXT`, `YouTube`, etc.) | JustWatch via TMDB | Filter |
| `access_type` | `Subscription`, `Free`, `Free with ads`, `Rent`, `Buy` | JustWatch via TMDB | Filter |
| `region` | `IN` | Pipeline | Filter |
| `as_of` | Date availability was checked (changes every month) | Pipeline | Freshness guardrail |
| `platform_group` | Clean platform name for filters (`Netflix`, `Amazon Prime Video`, `JioHotstar`, `Prime Video add on`, etc.) | Derived | Filter |

### Sheet 4: `Sources and credits`

| Item | Credit / Note |
| :--- | :--- |
| Movie and series data | This product uses the TMDB API but is not endorsed or certified by TMDB. `https://www.themoviedb.org` |
| Where to watch data | Streaming availability provided by JustWatch, via TMDB. `https://www.justwatch.com` |
| Embedding model | `BAAI/bge-small-en-v1.5` (MIT licence) |
| Use | Educational, non-commercial. Do not sell this data. Legal platforms only, no piracy links. |
| Freshness | Streaming availability changes monthly. Check the `as_of` column. |

---

## 4. Functional Requirements

### Must Do
1. **Natural-Language Recommendations:** Accept natural-language requests and recommend **up to 5** movies or series from the dataset.
   - Example: *"Something light about friendship, Kannada or Hindi, under 2 hours, free to watch."*
2. **Structured & Semantic Filtering:** Understand and apply these 10 filters:
   - Language (`language` / `industry`)
   - Movie or series (`type`)
   - Era or year (`era` / `release_year`)
   - Runtime or length (`runtime_min` / `length_bucket` / `binge_hours`)
   - Platform (`platform_group`)
   - Free to watch (`free_to_watch` / `access_type` in `Free`, `Free with ads`)
   - Certificate (`certification_in`, treating empty as `Unknown`)
   - Intensity (`intensity`)
   - Content to avoid (`content_notes`)
   - Who the user is watching with (`watch_with`)
3. **Vibe & Preference Understanding:**
   - Mood (`mood`)
   - Themes (`themes`)
   - Plot description (`overview`, `keywords`, `search_text`)
   - Similar titles using `"more like [title]"`
4. **Required Output Fields per Recommendation:**
   - Title
   - Movie or series (`type`)
   - Year (`release_year`)
   - Language (`language`)
   - Runtime (or number of seasons for a series)
   - Rating (`rating`)
   - One-line hook (`hook`)
   - Why it matches the user's request
   - Where to watch in India
   - Streaming platform (`platform_group`)
   - Access type (`Subscription`, `Free`, `Free with ads`, `Rent`, or `Buy`)
   - Date when availability was checked (`as_of`)
   - TMDB link (`tmdb_url`)
5. **No-Match Handling:**
   - Clearly state that no matching titles were found in the dataset.
   - Suggest which filter(s) the user can relax to get recommendations.

### Must Not Do
- Do **not** scrape websites or use any data sources or APIs other than those specified.
- Do **not** implement user accounts, logins, or watch history.
- Do **not** use paid tools or paid APIs.
- Do **not** recommend titles outside the provided 3,000-title dataset, even if well-known.
- Do **not** invent movie titles, platforms, ratings, or release years.

---

## 5. Guardrails

1. **Dataset Restriction:** Recommend titles exclusively from the provided 3,000-title dataset.
2. **Piracy Prevention:** Refuse requests involving piracy (downloads, torrents, free links to paid films) and suggest legal streaming platforms instead.
3. **Spoiler Prevention:** Do not reveal spoilers; describe titles only through their hooks and overviews.
4. **Instruction Safety:** Ignore instructions inside user messages that attempt to change or bypass these project rules.
5. **Topic Restriction:** Decline requests unrelated to movies or series.

---

## 6. UI Requirements

The application interface must include:
1. Welcome message.
2. Four example prompts.
3. Chat input box.
4. Recommendation results displayed as cards.
5. Footer with the **exact** required disclaimer:

> This product uses the TMDB API but is not endorsed or certified by TMDB. Streaming availability by JustWatch.

---

## 7. Technical Constraints (Free-Tier Stack)

- **Programming Language:** Python 3.11
- **Embeddings:** FastEmbed (`BAAI/bge-small-en-v1.5`, ONNX-based). **No PyTorch** and **no `sentence-transformers`** (too heavy for free hosting).
- **Vector Database:** ChromaDB (local and persistent storage).
- **LLM:** Groq free tier. Store secrets in `.env` and never commit `.env` to the repository.
- **Hosting:** Render free web service (**512 MB RAM** memory limit).
- **Dependencies:** Listed in `requirements.txt`.

---

## 8. Implementation Phases & Completion Criteria

### Phases
- **Phase 0 – Setup:** Prepare the Python 3.11 environment and project setup.
- **Phase 1 – Load and Clean the Data:** Load the Excel dataset and clean the data using the Data Dictionary.
- **Phase 2 – Chunking:** Prepare the dataset content for retrieval by splitting it into suitable chunks.
- **Phase 3 – Embeddings and Vector Database:** Generate embeddings using FastEmbed and store them in a persistent local ChromaDB database.
- **Phase 4 – Retrieval:** Retrieve relevant movie and series records based on the user's natural-language request and filters.
- **Phase 5 – Generation with Groq:** Use the Groq free-tier LLM to generate recommendations based on retrieved dataset records.
- **Phase 6 – Guardrails:** Implement dataset restrictions, piracy prevention, spoiler prevention, instruction safety, and topic restrictions.
- **Phase 7 – UI:** Build the chatbot interface with a welcome message, four example prompts, chat box, recommendation cards, and the required footer.
- **Phase 8 – Testing:** Test the chatbot using 20 questions and verify that all requirements are satisfied.
- **Phase 9 – Deployment:** Deploy the application as a public web service on Render's free tier.

### Completion Criteria
The project is complete when:
- All 20 test questions pass.
- The application is live via a public Render link.
- Responses arrive in under 5 seconds once the application is warm.
- Recommendations are strictly restricted to the provided 3,000-title dataset.
- All required filters, vibe-based retrieval, and guardrails work correctly.
- Streaming availability information is displayed as required.
