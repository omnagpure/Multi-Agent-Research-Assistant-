# Interview questions and answers

Short answers you can say out loud, with the detail behind them. Read
[HOW_IT_WORKS.md](HOW_IT_WORKS.md) first; these answers point back to the code.

---

## The project in 30 seconds

> It's a research assistant built from four agents in LangGraph. A Planner splits the topic into
> sub-questions, a Researcher searches the web and ranks passages with TF-IDF, a Writer writes a
> report using only those passages with numbered citations, and a Critic fact-checks the draft and
> sends it back if something isn't supported. The backend is FastAPI and streams every step to a
> Next.js page, and the LLM is Groq.

---

## Agents and LangGraph

**What is an agent, and why use several instead of one big prompt?**

> Here an agent is a step with one job, its own prompt and its own tools. Splitting the work makes
> each prompt smaller and more focused, lets me use plain code where an LLM isn't needed (the
> Researcher uses no LLM at all), and lets me check the output of one step before the next one uses
> it. Most importantly, a separate Critic can catch mistakes the Writer made, which one prompt
> can't do to itself reliably.

**What is LangGraph, and how does the revision loop work?**

> LangGraph lets you describe the workflow as a graph: nodes are functions, edges say what runs
> next, and all nodes share one state object. Most of my edges are fixed, but after the Critic
> there's a conditional edge: a function looks at the state and returns "end" or "revise". If the
> Critic found issues, the graph goes back to the Writer with those issues in its prompt.

**What stops it looping forever?**

> A revision counter in the state. The Writer increments it on every rewrite, and the routing
> function ends the run once it reaches `MAX_REVISIONS`, which is 2, even if the Critic still
> isn't happy. I have a test with a Critic that always rejects, and it checks the run stops after
> exactly 2 revisions.

**Why not LangChain agents?**

> I only needed a graph with a loop, and plain Python functions are easier to read, test and
> explain. LangGraph handles the state and the routing; everything else is my own code.

**How do the agents share data?**

> Through one `TypedDict` state. Each agent returns only the keys it changed and LangGraph merges
> them. The event log uses a reducer (`operator.add`), so new events are appended instead of
> replacing the list. Those events are what the UI shows live.

---

## Retrieval

**Why TF-IDF instead of embeddings?**

> It's fast, free, needs no extra model or API call, and I can explain every score: these words
> matched and they're rare in the other passages. For a few dozen passages per question it works
> well enough.

**What are its limits, and what would you upgrade to?**

> It matches words, not meaning. "EV" and "electric vehicle" don't match, and neither do
> synonyms. The next step would be embeddings, or better, hybrid search: combine a keyword score
> like BM25 with embedding similarity, then optionally re-rank the top results with a cross-encoder.

**How do you chunk the pages?**

> 120-word passages with a 20-word overlap, so a sentence cut at a boundary still appears whole in
> one of them. I went down from 150 words because shorter passages are more precise for TF-IDF and
> keep the prompts inside Groq's free token limit.

**One long page kept filling all the slots. How did you fix that?**

> I rank all passages, then pick the top 3 with at most 2 from the same page. If there aren't other
> sources, the remaining slot is filled anyway, so we never return fewer passages than we could.

---

## Hallucinations and quality

**How do you reduce hallucinations?**

> Four ways. One: grounding. The Writer only sees retrieved passages and is told not to use outside
> knowledge. Two: citations. Every factual sentence must point to a numbered passage, so claims can
> be checked. Three: rule checks in Python that catch fake citation numbers and sentences with
> numbers but no citation. Four: the LLM Critic, which checks each claim against its cited passage
> and sends the draft back. And when issues remain after the last revision, the UI shows them
> instead of hiding them.

**Why does the Critic have two layers?**

> Rules are exact, free and can't hallucinate, but they can only check form: is `[9]` a real source,
> does this sentence with a number have a citation. Whether a passage actually supports a claim
> needs language understanding, so that part is the LLM. The draft is approved only if both pass.

**Can the Critic itself be wrong?**

> Yes. It can miss problems or flag things that are fine. That's why the rule layer exists, why
> the revision count is capped, and why I measure approval rates in the evaluation instead of
> assuming it works.

**What did your evaluation show?**

> _Fill in after running `backend/eval/run_eval.py`. Quote citation coverage, citation validity,
> first-draft vs final approval, average revisions and run time from `eval/results.md`. Only use
> numbers the script measured._

---

## Backend and streaming

**How does streaming work, and why SSE instead of WebSockets?**

> The browser POSTs the topic and the server keeps the response open, sending one small JSON event
> per agent step (Server-Sent Events). Data only flows one way, server to browser, so WebSockets'
> two-way channel isn't needed. SSE is plain HTTP, so it works through proxies like Render's
> without extra setup, and the server sends a keep-alive ping every 15 seconds during long waits.

**The browser has `EventSource` for SSE. Why didn't you use it?**

> `EventSource` only does GET requests and I need to POST the topic. So I use `fetch()` and read
> the body as a stream, splitting it into messages at blank lines and keeping incomplete pieces in
> a buffer.

**The agents are blocking code. How does FastAPI stay responsive?**

> The graph runs in a worker thread through `iterate_in_threadpool`, and each step's result is
> handed back to the async generator that streams it. The event loop is never blocked.

**How do you protect the free API quota?**

> Input validation (5 to 200 characters), a per-IP rate limit (5 runs per 10 minutes, sliding
> window), CORS limited to my frontend, and the LLM wrapper gives up immediately when Groq says
> the wait is longer than a minute, which means the daily quota is gone.

**How do you handle errors?**

> A dead website or a bad LLM reply never crashes a run: fetch errors return nothing, broken JSON
> is retried or skipped, searches fall back to Tavily. Anything unexpected becomes an `error`
> event with a safe message, and the details go to the server log only.

---

## Testing

**How do you test an LLM system?**

> I separated the logic from the LLM. Agents receive the LLM, search and fetch functions as
> arguments, so tests pass a `FakeLLM` with scripted replies and fake web functions. That lets me
> test things I can't force with a real model, like a Critic that rejects once and then approves,
> or one that never approves. All tests run offline in about 2 seconds. Quality is measured
> separately by the evaluation script with the real APIs.

---

## Scale and production

**What breaks at scale, and how would you fix it?**

| Problem | Fix |
|---|---|
| LLM rate limits and cost | Paid tier, caching repeated topics, a smaller model for the Planner, a queue so users wait in line instead of failing |
| Search engines blocking the server | A paid search API as the main engine, keeping the circuit breaker and fallback |
| Slow runs (1 to 3 minutes) | Run sub-questions in parallel, stream the report as it's written, cache fetched pages |
| In-memory rate limiter | Redis, so limits survive restarts and work across several servers |
| One server process | Run the graph in background workers, keep run state in a database so a refresh can reconnect |

**What would you do differently next time?**

> Measure the token budget before writing prompts. By my estimate a revision round (Writer +
> Critic) needed about 11,000 tokens against an 8,000-per-minute limit, so every revision waited. I fixed it by showing each
> passage once, shortening passages and reports, and lowering the reasoning effort, but planning
> for it up front would have saved time.

---

## Problems I hit (good stories for "tell me about a challenge")

- **Every connection stalled ~21 seconds.** I timed it: my network advertised IPv6 but it didn't
  work, and each connection waited for the IPv6 attempt to time out (21.7 s vs 0.4 s for the same
  request). After forcing IPv4, the Planner step went from about 23 s to 2 s and the Researcher
  from 125 s to 33 s across my test runs.
- **The model in the plan no longer existed on Groq.** I listed the available models with the API
  and kept the model name in `.env`, so switching was a config change, not a code change.
- **The rule checker flagged "V2G" as an uncited number.** I changed the rule to ignore digits
  inside words and sentences that talk about the sources themselves, and added a test for it.
- **DuckDuckGo started blocking requests.** I added Tavily as a fallback, then a 10-minute pause
  on DuckDuckGo after a failure so runs don't keep waiting on a blocked engine.
