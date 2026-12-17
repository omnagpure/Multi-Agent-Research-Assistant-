"use client";

import { FormEvent, useEffect, useRef, useState } from "react";

import AgentTimeline, { type Step } from "@/components/AgentTimeline";
import ReportView from "@/components/ReportView";
import SourceList from "@/components/SourceList";
import { API_URL, checkHealth, streamResearch, type StreamEvent } from "@/lib/api";

// Running against a backend on this computer? Then "free hosting is waking up" would be misleading.
const IS_LOCAL = /\/\/(localhost|127\.0\.0\.1)(:|\/|$)/.test(API_URL);

type Result = Extract<StreamEvent, { type: "result" }>;
type ServerState = "checking" | "waking" | "ready" | "down";

const EXAMPLES = [
  "Impact of electric vehicles on India's power grid",
  "How are large language models used in healthcare?",
  "Benefits and risks of microplastics research findings",
  "Future of solar energy in India",
];

export default function Home() {
  const [topic, setTopic] = useState("");
  const [server, setServer] = useState<ServerState>("checking");
  const [running, setRunning] = useState(false);
  const [steps, setSteps] = useState<Step[]>([]);
  const [result, setResult] = useState<Result | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [elapsed, setElapsed] = useState(0);
  const abortRef = useRef<AbortController | null>(null);
  const stepId = useRef(0);

  // Wake the backend as soon as the page opens. Render's free server sleeps after
  // inactivity and takes ~30-60 s to start, so tell the user instead of looking broken.
  useEffect(() => {
    let cancelled = false;
    const slowTimer = setTimeout(() => !cancelled && setServer((s) => (s === "checking" ? "waking" : s)), 3000);
    (async () => {
      for (let attempt = 0; attempt < 4 && !cancelled; attempt++) {
        if (await checkHealth()) {
          if (!cancelled) setServer("ready");
          clearTimeout(slowTimer);
          return;
        }
        await new Promise((r) => setTimeout(r, 5000));
      }
      if (!cancelled) setServer("down");
    })();
    return () => {
      cancelled = true;
      clearTimeout(slowTimer);
    };
  }, []);

  // A running clock, so long waits (Groq's free-tier rate limit) don't look frozen.
  useEffect(() => {
    if (!running) return;
    const start = Date.now();
    const timer = setInterval(() => setElapsed(Math.round((Date.now() - start) / 1000)), 1000);
    return () => clearInterval(timer);
  }, [running]);

  function handleEvent(event: StreamEvent) {
    if (event.type === "status") {
      // An agent started: add a "working" step.
      const step: Step = { id: stepId.current++, agent: event.agent, state: "running", message: event.message };
      setSteps((prev) => [...prev, step]);
    } else if (event.type === "agent") {
      // An agent finished: update its running step with what it did.
      const data = event.data;
      const details = (event.agent === "planner" ? data.sub_questions : data.issues) as string[] | undefined;
      const tone = event.agent === "critic" ? (data.approved ? "good" : "warn") : undefined;
      setSteps((prev) =>
        prev.map((s) =>
          s.agent === event.agent && s.state === "running"
            ? { ...s, state: "done", message: event.message, details, tone }
            : s,
        ),
      );
    } else if (event.type === "result") {
      setResult(event);
    } else if (event.type === "error") {
      setError(event.message);
    }
  }

  async function runResearch(e?: FormEvent, chosen?: string) {
    e?.preventDefault();
    const text = (chosen ?? topic).trim();
    if (text.length < 5 || text.length > 200) {
      setError("Please enter a topic between 5 and 200 characters.");
      return;
    }
    if (chosen) setTopic(chosen);

    // The backend may have come back (or woken up) since the page loaded: check again
    // instead of making the user refresh.
    if (server !== "ready") {
      if (await checkHealth()) {
        setServer("ready");
      } else {
        setServer("down");
        setError(IS_LOCAL ? `Can't reach the backend at ${API_URL}. Is it running?` : "The server isn't responding. Please try again in a minute.");
        return;
      }
    }

    setSteps([]);
    setResult(null);
    setError(null);
    setElapsed(0);
    setRunning(true);
    const controller = new AbortController();
    abortRef.current = controller;

    let finished = false;
    try {
      await streamResearch(
        text,
        (event) => {
          if (event.type === "result" || event.type === "error") finished = true;
          handleEvent(event);
        },
        controller.signal,
      );
      if (!finished) setError("The connection was lost before the report was finished. Please try again.");
    } catch (err) {
      if (controller.signal.aborted) setError("Research cancelled.");
      else setError(err instanceof Error && err.message !== "Failed to fetch" ? err.message : "Could not reach the server. Please try again.");
    } finally {
      setRunning(false);
      // Any step still "working" didn't finish.
      setSteps((prev) => prev.map((s) => (s.state === "running" ? { ...s, state: "failed" } : s)));
    }
  }

  function downloadMarkdown() {
    if (!result) return;
    const blob = new Blob([result.markdown], { type: "text/markdown" });
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = `${topic.trim().toLowerCase().replace(/[^a-z0-9]+/g, "-").slice(0, 60) || "report"}.md`;
    link.click();
    URL.revokeObjectURL(url);
  }

  return (
    <main className="mx-auto w-full max-w-6xl px-4 py-8">
      <header className="mb-6">
        <h1 className="text-3xl font-bold tracking-tight">Multi-Agent Research Assistant</h1>
        <p className="mt-1 text-slate-600 dark:text-slate-400">
          Four AI agents plan, research, write and fact-check a short report. Every claim links to its source.
        </p>
      </header>

      <ServerBanner state={server} />

      <form onSubmit={runResearch} className="flex flex-col gap-2 sm:flex-row">
        <input
          value={topic}
          onChange={(e) => setTopic(e.target.value)}
          maxLength={200}
          placeholder="Enter a research topic, e.g. Impact of EVs on India's power grid"
          aria-label="Research topic"
          className="flex-1 rounded-lg border border-slate-300 bg-white px-4 py-3 outline-none focus:border-blue-500 focus:ring-2 focus:ring-blue-200 dark:border-slate-600 dark:bg-slate-900 dark:focus:ring-blue-900"
          disabled={running}
        />
        {running ? (
          <button type="button" onClick={() => abortRef.current?.abort()} className="rounded-lg border border-slate-300 px-6 py-3 font-medium hover:bg-slate-100 dark:border-slate-600 dark:hover:bg-slate-800">
            Cancel
          </button>
        ) : (
          <button type="submit" className="rounded-lg bg-blue-600 px-6 py-3 font-medium text-white hover:bg-blue-700 disabled:opacity-50">
            Research
          </button>
        )}
      </form>

      <div className="mt-3 flex flex-wrap gap-2 text-sm">
        <span className="text-slate-500">Try:</span>
        {EXAMPLES.map((example) => (
          <button
            key={example}
            type="button"
            disabled={running}
            onClick={() => runResearch(undefined, example)}
            className="rounded-full border border-slate-300 px-3 py-1 text-slate-700 hover:bg-slate-100 disabled:opacity-50 dark:border-slate-600 dark:text-slate-300 dark:hover:bg-slate-800"
          >
            {example}
          </button>
        ))}
      </div>

      {error && (
        <p role="alert" className="mt-4 rounded-lg border border-red-200 bg-red-50 p-3 text-red-800 dark:border-red-900 dark:bg-red-950 dark:text-red-200">
          {error}
        </p>
      )}

      {(steps.length > 0 || result) && (
        <div className="mt-8 grid gap-8 lg:grid-cols-[340px_1fr]">
          <aside>
            <h2 className="mb-3 flex items-baseline justify-between text-lg font-semibold">
              Agents
              {(running || elapsed > 0) && <span className="text-sm font-normal text-slate-500">{elapsed}s</span>}
            </h2>
            <AgentTimeline steps={steps} />
            {running && elapsed > 40 && (
              <p className="mt-3 text-xs text-slate-500">
                Runs take 1–3 minutes: the free AI tier limits how fast we can send requests.
              </p>
            )}
          </aside>

          <section className="min-w-0">
            {result ? (
              <div className="space-y-8">
                <div className="flex flex-wrap items-center justify-between gap-3 rounded-lg bg-slate-100 p-3 text-sm dark:bg-slate-800">
                  <span>
                    {result.approved ? "✓ Approved by the Critic" : "⚠ Finished with open Critic issues"} ·{" "}
                    {result.revisions} revision{result.revisions === 1 ? "" : "s"} · {result.sources.length} sources
                  </span>
                  <button onClick={downloadMarkdown} className="rounded-md bg-slate-800 px-3 py-1.5 text-white hover:bg-slate-700 dark:bg-slate-200 dark:text-slate-900">
                    Download .md
                  </button>
                </div>
                <ReportView report={result.report} sources={result.sources} />
                <SourceList sources={result.sources} />
              </div>
            ) : (
              running && <p className="text-slate-500">The report will appear here when the agents finish.</p>
            )}
          </section>
        </div>
      )}
    </main>
  );
}

function ServerBanner({ state }: { state: ServerState }) {
  if (state === "waking") {
    return (
      <p className="mb-4 rounded-lg bg-amber-50 p-3 text-sm text-amber-800 dark:bg-amber-950 dark:text-amber-200">
        {IS_LOCAL ? "Connecting to the local backend…" : "Waking up the server (free hosting), ~30–60 seconds…"}
      </p>
    );
  }
  if (state === "down") {
    return (
      <p className="mb-4 rounded-lg bg-red-50 p-3 text-sm text-red-800 dark:bg-red-950 dark:text-red-200">
        {IS_LOCAL
          ? `Can't reach the backend at ${API_URL}. Start it, then click Research.`
          : "The server isn't responding right now. Click Research to try again."}
      </p>
    );
  }
  return null;
}
