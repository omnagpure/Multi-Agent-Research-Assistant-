"use client";

import { FormEvent, useState } from "react";

import ActivityLog from "@/components/ActivityLog";
import Pipeline from "@/components/Pipeline";
import { FinalReport, Intro, WorkingDraft } from "@/components/Sheet";
import { IS_LOCAL, type AgentName } from "@/lib/api";
import { clock } from "@/lib/format";
import { useResearch, type ServerState, type StationState } from "@/lib/useResearch";

const REPO_URL = "https://github.com/omnagpure/Multi-Agent-Research-Assistant-";

const EXAMPLES = [
  "Impact of electric vehicles on India's power grid",
  "How are large language models used in healthcare?",
  "Health effects of microplastics in drinking water",
  "Future of solar energy in India",
];

export default function Home() {
  const research = useResearch();
  const [topic, setTopic] = useState("");
  const [activeTopic, setActiveTopic] = useState("");

  function start(text: string) {
    setTopic(text);
    setActiveTopic(text.trim());
    research.run(text);
  }

  function submit(e: FormEvent) {
    e.preventDefault();
    start(topic);
  }

  const started = research.running || research.log.length > 0;

  return (
    <>
      <Masthead server={research.server} stations={research.stations} />

      <main className="flex-1">
        <section className="mx-auto max-w-[1180px] px-5 pt-12 pb-10 sm:pt-16">
          <h1 className="sr-only">Multi-Agent Research Assistant</h1>
          <label htmlFor="topic" className="text-[14px] text-muted">
            What do you want to research?
          </label>

          <form onSubmit={submit} className="mt-3 flex flex-col gap-2 rounded-xl border border-rule bg-sheet p-2 shadow-[0_20px_50px_-30px_rgba(0,0,0,0.9)] transition-colors focus-within:border-accent/70 sm:flex-row sm:items-center sm:pl-4">
            <input
              id="topic"
              value={topic}
              onChange={(e) => setTopic(e.target.value)}
              maxLength={200}
              disabled={research.running}
              placeholder="e.g. Is nuclear power safe?"
              className="min-w-0 flex-1 bg-transparent px-2 py-2 text-[19px] leading-tight tracking-tight outline-none placeholder:text-faint disabled:text-muted sm:px-0 sm:text-[22px]"
            />
            {research.running ? (
              <button type="button" onClick={research.cancel} className="shrink-0 rounded-lg border border-rule px-5 py-2.5 text-[14px] font-medium transition-colors hover:border-ink">
                Stop
              </button>
            ) : (
              <button type="submit" className="shrink-0 rounded-lg bg-accent px-5 py-2.5 text-[14px] font-semibold text-paper transition-colors hover:bg-ink">
                Research
              </button>
            )}
          </form>

          <div className="mt-4 flex flex-wrap items-center gap-2 text-[13.5px] text-muted">
            <span className="mr-1">Or try</span>
            {EXAMPLES.map((example) => (
              <button
                key={example}
                type="button"
                disabled={research.running}
                onClick={() => start(example)}
                className="rounded-full border border-rule bg-sheet px-3.5 py-1.5 text-ink/80 transition-colors hover:border-accent/70 hover:text-ink disabled:opacity-50 disabled:hover:border-rule"
              >
                {example}
              </button>
            ))}
          </div>

          {research.server === "waking" && !IS_LOCAL && (
            <p className="mt-5 text-[14.5px] text-warn">
              The server is waking up. It&apos;s on a free plan, so the first visit takes about a minute.
            </p>
          )}
          {research.error && (
            <p role="alert" className="mt-5 rounded-lg border border-accent/40 bg-sheet px-4 py-3 text-[14px]">
              {research.error}
            </p>
          )}
        </section>

        {/* Phones: pipeline, then the report, then the log. Wide screens: pipeline and log
            in a left column, the report beside them. */}
        <section className="mx-auto grid max-w-[1180px] gap-10 px-5 pb-20 lg:grid-cols-[330px_1fr] lg:grid-rows-[auto_1fr]">
          <div className="lg:col-start-1 lg:row-start-1">
            <Panel title="The agents" aside={started ? <span className="tabular-nums">{clock(research.elapsed)}</span> : null}>
              <Pipeline stations={research.stations} revisions={research.revisions} />
            </Panel>
          </div>

          <div className="max-lg:row-start-3 lg:col-start-1 lg:row-start-2">
            <Panel title="What happened">
              <ActivityLog log={research.log} />
              {research.running && research.elapsed > 45 && (
                <p className="mt-4 text-[12.5px] leading-snug text-muted">
                  Still going. The free AI plan only allows so much text per minute, so the agents sometimes have to wait
                  their turn.
                </p>
              )}
            </Panel>
          </div>

          <article className="min-h-[560px] rounded-2xl border border-rule bg-sheet px-6 py-9 shadow-[0_30px_80px_-40px_rgba(0,0,0,0.95)] max-lg:row-start-2 sm:px-12 sm:py-12 lg:col-start-2 lg:row-span-2 lg:row-start-1 lg:self-start">
            {research.result ? (
              <FinalReport topic={activeTopic} result={research.result} elapsed={research.elapsed} criticNotes={research.criticNotes} />
            ) : started ? (
              <WorkingDraft
                topic={activeTopic}
                elapsed={research.elapsed}
                outline={research.outline}
                gathered={research.gathered}
                stations={research.stations}
                revisions={research.revisions}
              />
            ) : (
              <Intro />
            )}
          </article>
        </section>
      </main>

      <footer className="border-t border-rule">
        <div className="mx-auto flex max-w-[1180px] flex-col gap-1 px-5 py-5 font-mono text-[11.5px] text-muted sm:flex-row sm:justify-between">
          <span>Planner → Researcher → Writer ⇄ Critic</span>
          <span>
            Python · LangGraph · FastAPI · Next.js · Groq · built by{" "}
            <a href="https://github.com/omnagpure" className="underline decoration-rule underline-offset-2 hover:text-ink">
              Om Nagpure
            </a>
          </span>
        </div>
      </footer>
    </>
  );
}

function Masthead({ server, stations }: { server: ServerState; stations: Record<AgentName, StationState> }) {
  return (
    <header className="border-b border-rule bg-paper/60 backdrop-blur">
      <div className="mx-auto flex max-w-[1180px] items-center justify-between gap-4 px-5 py-3.5">
        <div className="flex min-w-0 items-center gap-3">
          <Mark stations={stations} />
          <span className="truncate text-[15px] font-semibold tracking-tight">
            <span className="sm:hidden">Research Assistant</span>
            <span className="max-sm:hidden">Multi-Agent Research Assistant</span>
          </span>
        </div>
        <div className="flex shrink-0 items-center gap-5 font-mono text-[11.5px] whitespace-nowrap text-muted">
          <ServerStatus state={server} />
          <a href={REPO_URL} target="_blank" rel="noopener noreferrer" className="hidden hover:text-ink sm:inline">
            Source ↗
          </a>
        </div>
      </div>
    </header>
  );
}

/** The logo is the pipeline: four squares, one per agent; the one working lights up. */
function Mark({ stations }: { stations: Record<AgentName, StationState> }) {
  const order: AgentName[] = ["planner", "researcher", "writer", "critic"];
  return (
    <span aria-hidden className="grid grid-cols-2 gap-[3px]">
      {order.map((agent) => (
        <span key={agent} className={`h-[7px] w-[7px] rounded-[2px] transition-colors ${stations[agent] === "running" ? "bg-accent" : "bg-ink"}`} />
      ))}
    </span>
  );
}

function ServerStatus({ state }: { state: ServerState }) {
  const look: Record<ServerState, [string, string]> = {
    checking: ["bg-faint", "checking backend"],
    waking: ["bg-warn animate-pulse", IS_LOCAL ? "connecting" : "waking server"],
    ready: ["bg-good", "backend online"],
    down: ["bg-accent", "backend offline"],
  };
  const [dot, label] = look[state];
  return (
    <span className="flex items-center gap-2">
      <span className={`h-[7px] w-[7px] rounded-full ${dot}`} />
      {label}
    </span>
  );
}

function Panel({ title, aside, children }: { title: string; aside?: React.ReactNode; children: React.ReactNode }) {
  return (
    <div className="border-t border-rule pt-4">
      <div className="mb-5 flex items-baseline justify-between">
        <h2 className="font-mono text-[12px] tracking-[0.12em] text-muted uppercase">{title}</h2>
        <span className="font-mono text-[12px] text-muted">{aside}</span>
      </div>
      {children}
    </div>
  );
}
