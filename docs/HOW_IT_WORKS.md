# How it works: one full run, step by step

This follows a single run from the moment you click **Research** to the finished report.
The values shown for the state are **examples, shortened** so they fit on screen.

## 0. The browser sends the topic

**File:** `frontend/lib/api.ts` → `streamResearch()`

The page sends `POST /api/research` with `{"topic": "Future of solar energy in India"}`.

The browser's built-in `EventSource` can only send GET requests, so we use `fetch()` and read the
response body as a stream. The server sends text like this:

```
data: {"type": "status", "agent": "planner", "message": "Splitting the topic into sub-questions…"}

data: {"type": "agent", "agent": "planner", "message": "Created 4 sub-questions", "data": {...}}

```

Each message ends with a blank line. A network chunk can stop in the middle of a message, so the
code keeps the unfinished part in a buffer and waits for the next chunk.

## 1. FastAPI checks the request and starts the graph

**File:** `backend/app/main.py`

1. **Validation.** Pydantic checks the topic is 5 to 200 characters (spaces trimmed). Otherwise the
   request is rejected with 422 before any agent runs.
2. **Rate limit.** `RateLimiter` keeps a list of recent run times per IP address. More than 5 runs in
   10 minutes gets a 429 with a `Retry-After` header. This protects the Groq free quota
   (100 requests a day).
3. **Streaming.** The response is an `EventSourceResponse`. `research_events()` runs
   `graph.stream(...)` in a worker thread (`iterate_in_threadpool`), because the agents do slow,
   blocking work (waiting on Groq and websites) and the server must stay free for other requests.
4. After each agent finishes, it sends that agent's event, then a `status` event naming the next
   agent so the UI can show it as "working".

The graph starts from this state (`backend/app/state.py`):

```python
{
  "topic": "Future of solar energy in India",
  "sub_questions": [], "sources": [], "notes": [],
  "draft": "", "critique": {}, "revision_count": 0, "events": [],
}
```

`events` is special: it's declared with `Annotated[list, operator.add]`. That tells LangGraph to
**append** each agent's new events to the list instead of replacing it.

## 2. The graph

**File:** `backend/app/graph.py`

```
START → planner → researcher → writer → critic ─┬─ approved ──────────────→ END
                                   ↑            ├─ revision limit reached → END
                                   └─ revise ───┘
```

Each node is a plain function: it gets the state and returns only the keys it changed. The
lambdas in `build_graph()` hand each agent its tools (LLM, search, fetch), which is also how tests
plug in fakes. `route_after_critic()` is the conditional edge, covered in step 6.

## 3. Planner

**File:** `backend/app/agents/planner.py` · **Prompt:** `PLANNER_SYSTEM` in `prompts.py`

Calls `llm.chat_json()`, which turns on Groq's JSON mode so the reply must be a JSON object, and
expects `{"sub_questions": [...]}`.

- Cleans the list: strips spaces, drops empty items, keeps at most 5.
- If the JSON is broken or has the wrong shape, it **asks once more**. If that fails too, it uses
  `[topic]` (the whole topic as one question) so the run still finishes.

State after:

```python
"sub_questions": [
  "What is India's current installed solar capacity and growth rate?",
  "Which government policies support solar expansion?",
  "What challenges limit solar adoption in India?",
  "How is solar affecting India's power grid?",
]
"events": [{"agent": "planner", "message": "Created 4 sub-questions", ...}]
```

## 4. Researcher (no LLM)

**File:** `backend/app/agents/researcher.py` · **Tools:** `backend/app/tools/`

For each sub-question:

1. **Search** (`tools/search.py`): `web_search(question, k=3)` asks DuckDuckGo. If DuckDuckGo
   fails and a Tavily key is set, Tavily answers instead, and DuckDuckGo is **paused for
   10 minutes** so later searches don't waste time on it (a simple circuit breaker).
2. **Skip what we've seen.** A URL already tried for an earlier sub-question isn't downloaded
   again, and keeps the same source number.
3. **Fetch** (`tools/fetch.py`): up to 3 pages at once (a thread pool), 10-second timeout,
   at most `MAX_PAGES` (10) per run. `trafilatura` pulls out the article text. PDFs, non-HTML
   pages, errors and pages under 100 words are skipped.
4. **Chunk** (`tools/retrieval.py` → `chunk_text`): split each page into 120-word passages that
   overlap by 20 words, so a sentence cut at a boundary still appears whole in one passage.
5. **Rank** (`rank_passages`): fit a `TfidfVectorizer` on the passages, turn the question into
   the same kind of vector, and score each passage by cosine similarity (0 = no shared words,
   1 = same words in the same proportions). TF-IDF gives high weight to words that are common in
   one passage but rare across the others.
6. **Spread the sources** (`limit_per_source`): keep the top 3, but at most 2 from the same page,
   so one long page can't fill every slot.
7. **Fallback:** if no page could be read, the search snippets become the passages.

A page gets its source number the first time one of its passages is kept.

State after:

```python
"sources": [
  {"id": 1, "url": "https://example.org/solar-report", "title": "India Solar Report 2026"},
  {"id": 2, "url": "https://example.com/policy",       "title": "Solar policy explained"},
  ...
]
"notes": [
  {"sub_question": "What is India's current installed solar capacity...?",
   "passages": [{"source_id": 1, "text": "…120 words…", "score": 0.31}, ...]},
  ...
]
```

## 5. Writer

**File:** `backend/app/agents/writer.py` · **Prompt:** `WRITER_SYSTEM`, `writer_user()`

The prompt contains the topic, the sub-questions and the passages labelled with their source
number (`format_passages()` in `prompts.py` prints a passage only once even if it ranked for
several sub-questions, to save tokens). The rules: use only these passages, put `[n]` after
every factual sentence, use the sections `## Summary`, one per sub-question, `## Conclusion`,
and no sources list (the app adds that itself).

On a **revision**, the prompt also contains the previous draft and the Critic's issues, and
`revision_count` goes up by one.

State after: `"draft": "## Summary\nIndia's solar capacity has grown quickly [1]. ..."`

## 6. Critic, and the loop

**File:** `backend/app/agents/critic.py` · **Prompt:** `CRITIC_SYSTEM`

Two layers:

1. **Rules, in plain Python** (`rule_check`). Exact and free:
   - a `[n]` whose number isn't a real source (e.g. `[9]` when there are 4 sources)
   - a sentence with a number in it but no citation (it skips names like "V2G" and sentences
     that talk about the sources themselves, like "the sources don't give a forecast")
   - missing `## Summary` / `## Conclusion` / body sections, or no citations at all
2. **LLM fact-check** (`llm_check`): the LLM gets the passages and the draft and lists claims
   that their cited passage doesn't support. It runs with `reasoning_effort="medium"` because
   this is the hardest job in the pipeline. If its JSON reply is broken, only the rules count
   for that round.

The draft is **approved only if both layers find nothing**. At most 5 issues are passed on,
so the Writer's next prompt stays small.

Then `route_after_critic()` decides:

```python
if approved:                          → END
elif revision_count >= MAX_REVISIONS: → END   # this is what stops endless looping
else:                                 → writer (revise)
```

State after (rejected example):

```python
"critique": {"approved": False, "issues": [
  "Citation [9] does not match any source; only use the numbers given.",
  "The claim that capacity doubled in 2024 is not supported by [2].",
]}
```

## 7. The result goes back to the browser

**File:** `backend/app/main.py` → `research_events()`

When the graph ends, the server sends one `result` event with:

- `report`: the final draft
- `sources`: only the sources the report actually cites (numbers unchanged, so `[n]` still matches)
- `markdown`: title + report + numbered sources list, for the download button
- `revisions` and `approved`

If anything crashes, the user gets an `error` event with a safe message, and the full error goes
to the server log. If Groq's daily quota is used up (Groq asks us to wait more than 60 seconds),
the run stops at once with "The free AI quota is used up for now" instead of retrying for minutes.

## 8. The page shows it

**Files:** `frontend/lib/useResearch.ts`, `frontend/components/`

- `useResearch` turns each event into state: which agent is working, the activity log, the
  sub-questions, the sources found, the revision count, the Critic's latest notes.
- `Pipeline.tsx` draws the four agents and the Writer ⇄ Critic loop with a revision counter.
- `ReportView.tsx` renders the Markdown with `react-markdown`, which **does not render raw HTML**.
  That matters because the text comes from an LLM that read random web pages. Each valid `[n]`
  becomes a link to `#source-n`, with a hover card showing the page title and website.
- If the Critic never approved, the open issues are listed under the report so the reader knows
  which parts to double-check.

## Where the LLM is called

| Step | Calls | Notes |
|---|---|---|
| Planner | 1 (2 if the JSON is broken) | JSON mode, low reasoning |
| Researcher | 0 | search + TF-IDF only |
| Writer | 1 per draft | low reasoning |
| Critic | 1 per draft | JSON mode, medium reasoning |

So a run uses 3 calls (approved first time) to 7 calls (two revisions).

## The supporting files

- `backend/app/llm.py`: `chat()` and `chat_json()`. Retries rate limits and network errors with
  exponential backoff (2, 4, 8, 16 s), or exactly as long as Groq's `retry-after` header says.
- `backend/app/config.py`: reads all settings from environment variables / `backend/.env`.
- `backend/app/http.py`: makes every outgoing request use IPv4, which avoids a 21-second stall
  per connection on networks where IPv6 is advertised but broken (`FORCE_IPV4`).
- `backend/tests/`: 63 offline tests. `fakes.py` has a `FakeLLM` that returns scripted replies,
  plus fake search and fetch, so the whole graph (including the revision loop) runs without
  internet or an API key.
