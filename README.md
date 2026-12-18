# Multi-Agent Research Assistant

Type a research topic and get a short report where every claim links to the web page it came from.
Four AI agents do the work: one plans, one researches, one writes and one fact-checks.

**Live demo:** [multi-agent-research-assistant.omnagpure111.workers.dev](https://multi-agent-research-assistant.omnagpure111.workers.dev/) · **Backend health:** [research-assistant-api-bnbd.onrender.com/health](https://research-assistant-api-bnbd.onrender.com/health)

The backend runs on Render's free plan and sleeps when idle, so the first visit can take about
a minute to wake it. Runs also share Groq's free-tier quota, so a run may fail if it is used up.

<!-- Screenshot: add docs/screenshot.png after deployment -->

## What it does

1. **Planner** splits the topic into 3 to 5 focused sub-questions.
2. **Researcher** searches the web for each sub-question, downloads the pages, cuts them into
   passages and ranks the passages with **TF-IDF**. It keeps the best few, with their source.
3. **Writer** writes a report using only those passages and puts a numbered citation `[n]`
   after every factual sentence.
4. **Critic** checks the draft. If a citation is fake or a claim isn't supported by its passage,
   the draft goes back to the Writer. This loop runs at most twice.

You watch each step live in the browser, then read the report with clickable citations,
or download it as Markdown.

## Architecture

```mermaid
flowchart LR
    UI["Next.js page<br/>(static, on Cloudflare)"] -- "POST /api/research" --> API["FastAPI<br/>(on Render)"]
    API -- "Server-Sent Events:<br/>one event per agent step" --> UI

    subgraph Graph["LangGraph"]
        direction LR
        P[Planner] --> R[Researcher] --> W[Writer] --> C{Critic}
        C -- "issues found and<br/>revisions < 2" --> W
    end

    API --> Graph
    C -- "approved, or<br/>2 revisions done" --> Done([Report + sources])
    P & W & C -. "LLM calls" .-> Groq[(Groq API)]
    R -. "search" .-> Search[(DuckDuckGo,<br/>Tavily as backup)]
    R -. "fetch pages" .-> Web[(Web pages)]
```

The agents share one state object (topic, sub-questions, sources, passages, draft, critique,
revision count). Each agent is a plain Python function that reads the state and returns the
parts it changed. The only decision point is after the Critic: approve and finish, or send the
draft back. `MAX_REVISIONS` caps the loop so it always ends.

## Tech stack

| Part | What I used | Why |
|---|---|---|
| Agents | **LangGraph** | A graph with a conditional loop (Critic → Writer) is exactly what this needs |
| LLM | **Groq API** (`openai/gpt-oss-120b`) through the `openai` SDK | Free tier and very fast; Groq is OpenAI-compatible |
| Web search | `ddgs` (DuckDuckGo), **Tavily** as backup | DuckDuckGo needs no key but blocks servers sometimes |
| Page text | `httpx` + `trafilatura` | Pulls the article text out of the HTML, without menus and ads |
| Passage ranking | **scikit-learn TF-IDF** + cosine similarity | Fast, free, and easy to explain |
| Backend | **FastAPI** + `sse-starlette` | Streams each agent step to the browser as it happens |
| Frontend | **Next.js** (App Router, TypeScript, Tailwind), static export | Plain files, so it can be hosted anywhere |
| Tests | pytest with a fake LLM and fake search | All tests run offline, no API key needed |

## Evaluation

`backend/eval/run_eval.py` runs 10 topics through the real pipeline and measures:

- **citation coverage**: share of report sentences that have a citation
- **citation validity**: share of citations that point to a real source
- how often the Critic approves the **first draft** vs the **final draft**
- average revisions, sources per report and run time

Results: _to be added after the first full evaluation run_ (see `backend/eval/results.md`).

## Run it locally

You need Python 3.11+ and Node.js 20+, a free [Groq API key](https://console.groq.com/keys),
and optionally a free [Tavily key](https://tavily.com).

**Backend**

```bash
cd backend
python -m venv .venv
.venv\Scripts\activate          # macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
copy .env.example .env          # macOS/Linux: cp .env.example .env, then add your keys
uvicorn app.main:app --reload   # http://localhost:8000/docs
```

Try one topic from the terminal: `python -m app.graph "Future of solar energy in India"`

**Frontend**

```bash
cd frontend
npm install
npm run dev                     # http://localhost:3000
```

**Tests** (offline): `cd backend && pytest`

## Project structure

```
backend/
  app/
    main.py          FastAPI app: /health and the streaming /api/research
    graph.py         builds the LangGraph and the revision loop
    state.py         the shared state the agents pass along
    prompts.py       every prompt in one place
    llm.py           small Groq wrapper with retries
    agents/          planner, researcher, writer, critic
    tools/           search, fetch, TF-IDF retrieval
  tests/             offline tests with a fake LLM and fake web
  eval/              evaluation script and topics
frontend/
  app/page.tsx       the page
  components/        pipeline view, activity log, report, sources
  lib/               API client (reads the event stream) and run state
docs/                how it works, interview notes, deployment
```

## Decisions and trade-offs

- **TF-IDF instead of embeddings.** It runs in milliseconds with no extra API or model, and the
  scores are easy to explain. Its weakness: it matches words, not meaning ("EV" and "electric
  vehicle" don't match). Embeddings or hybrid search would be the next upgrade.
- **Two-layer Critic.** Plain Python rules catch fake citation numbers, uncited numbers and missing
  sections exactly and for free. The LLM check handles what rules can't: does the passage really
  say what the sentence claims?
- **Server-Sent Events instead of WebSockets.** Data only flows from server to browser, and SSE is
  plain HTTP, so it works through Render's proxy with nothing extra.
- **Free-tier limits shaped the design.** Groq's free plan allows 8,000 tokens per minute, so
  prompts are trimmed (each passage shown once, 120-word passages, shorter reports) and the
  Critic gets more reasoning time than the other agents.

## Limitations

- Runs take 1 to 3 minutes, mostly waiting on the free plan's rate limit.
- Report quality depends on which pages can be downloaded; some sites block bots or are PDFs.
- The rate limiter lives in memory, so it resets when the server restarts and doesn't work across
  several servers. At scale it would move to Redis.

## More

- [How it works, file by file](docs/HOW_IT_WORKS.md)
- [Interview questions and answers](docs/INTERVIEW_QA.md)
- [Deployment guide](docs/DEPLOY.md)
