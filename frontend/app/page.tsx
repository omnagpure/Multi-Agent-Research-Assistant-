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
          <p className="font-mono text-[11.5px] tracking-[0.16em] text-muted uppercase">Research question</p>

          <form onSubmit={submit} className="mt-3 flex flex-col gap-3 border-b-2 border-ink pb-3 sm:flex-row sm:items-end">
            <input
              value={topic}
              onChange={(e) => setTopic(e.target.value)}
              maxLength={200}
              disabled={research.running}
              placeholder="What should the agents investigate?"
              aria-label="Research question"
              className="min-w-0 flex-1 bg-transparent font-serif text-[23px] leading-tight outline-none placeholder:text-faint placeholder:italic disabled:text-muted sm:text-[34px]"
            />
            {research.running ? (
              <button type="button" onClick={research.cancel} className="shrink-0 border border-ink px-5 py-2.5 text-[14px] font-medium hover:bg-ink hover:text-paper">
                Stop
              </button>
            ) : (
              <button type="submit" className="shrink-0 bg-ink px-5 py-2.5 text-[14px] font-medium text-paper transition-colors hover:bg-accent">
                Run research →
              </button>
            )}
          </form>

          <div className="mt-3 flex flex-wrap items-baseline gap-x-1.5 gap-y-1 text-[14px] text-muted">
            <span className="mr-1">Try</span>
            {EXAMPLES.map((example, i) => (
              <span key={example}>
                <button
                  type="button"
                  disabled={research.running}
                  onClick={() => start(example)}
                  className="underline decoration-rule underline-offset-[3px] hover:text-ink hover:decoration-ink disabled:no-underline disabled:opacity-50"
                >
                  {example}
                </button>
                {i < EXAMPLES.length - 1 && <span className="ml-1.5 text-faint">·</span>}
              </span>
            ))}
          </div>

          {research.server === "waking" && !IS_LOCAL && (
            <p className="mt-5 font-serif text-[15px] text-warn italic">
              The free server is waking up. The first request takes about 30–60 seconds.
            </p>
          )}
          {research.error && (
            <p role="alert" className="mt-5 border-l-2 border-accent bg-sheet px-4 py-3 text-[14px]">
              {research.error}
            </p>
          )}
        </section>

        {/* Phones: pipeline, then the report, then the log. Wide screens: pipeline and log
            in a left column, the report beside them. */}
        <section className="mx-auto grid max-w-[1180px] gap-10 px-5 pb-20 lg:grid-cols-[330px_1fr] lg:grid-rows-[auto_1fr]">
          <div className="lg:col-start-1 lg:row-start-1">
            <Panel title="Pipeline" aside={started ? <span className="tabular-nums">{clock(research.elapsed)}</span> : "LangGraph"}>
              <Pipeline stations={research.stations} revisions={research.revisions} />
            </Panel>
          </div>

          <div className="max-lg:row-start-3 lg:col-start-1 lg:row-start-2">
            <Panel title="Activity">
              <ActivityLog log={research.log} />
              {research.running && research.elapsed > 45 && (
                <p className="mt-4 text-[12.5px] leading-snug text-muted">
                  Runs take 1–3 minutes: the free AI tier limits how many words we can send per minute, so revisions wait
                  their turn.
                </p>
              )}
            </Panel>
          </div>

          <article className="min-h-[560px] border border-rule bg-sheet px-6 py-9 shadow-[0_1px_0_rgba(29,28,25,0.04),0_24px_48px_-32px_rgba(29,28,25,0.3)] max-lg:row-start-2 sm:px-12 sm:py-12 lg:col-start-2 lg:row-span-2 lg:row-start-1 lg:self-start">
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
            Python · LangGraph · FastAPI · Next.js · Groq — built by{" "}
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
    <header className="border-b border-rule">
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
        <span key={agent} className={`h-[7px] w-[7px] transition-colors ${stations[agent] === "running" ? "bg-accent" : "bg-ink"}`} />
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
    <div className="border-t-2 border-ink pt-3">
      <div className="mb-5 flex items-baseline justify-between font-mono text-[11px] tracking-[0.16em] uppercase">
        <span className="font-medium">{title}</span>
        <span className="text-muted">{aside}</span>
      </div>
      {children}
    </div>
  );
}
