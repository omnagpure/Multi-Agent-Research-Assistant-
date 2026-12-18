"use client";

import { useState } from "react";

import type { AgentName, Source } from "@/lib/api";
import { clock, domain, plural, slug } from "@/lib/format";
import type { Result, StationState } from "@/lib/useResearch";

import ReportView from "./ReportView";
import SourceList from "./SourceList";

const meta = "text-[13.5px] text-muted";
const plainHeading = "mt-9 mb-3 text-[15px] font-semibold";
const title = "mt-2 text-[28px] leading-[1.15] font-semibold tracking-[-0.025em] text-balance sm:text-[36px]";

/** Before any run: what the tool does, said plainly. */
export function Intro() {
  return (
    <div className="max-w-[60ch]">
      <h2 className={title}>Type a topic and get a short report with sources.</h2>
      <div className="mt-5 space-y-4 text-[16.5px] leading-[1.75] text-ink/80">
        <p>
          Four AI agents split the work. One plans the questions, one searches the web and reads the pages, one writes
          the report, and one checks it.
        </p>
        <p>
          If the checker finds a claim that doesn&apos;t match its source, the report goes back to be fixed. Every fact
          links to the page it came from, so you can check it yourself.
        </p>
      </div>
      <figure className="mt-9 border-t border-rule pt-6">
        <figcaption className="mb-3 font-mono text-[11px] tracking-[0.12em] text-muted uppercase">
          From a real report
        </figcaption>
        <blockquote className="rounded-r-lg border-l-2 border-accent bg-paper/50 py-3 pr-4 pl-5 text-[15.5px] leading-[1.7] text-ink/90">
          Inc42&apos;s DataLabs estimate that EVs could require about 100 TWh of electricity by 2030, representing
          roughly 5% of India&apos;s total electricity demand, assuming 80% EV penetration
          <a
            href={EXAMPLE_SOURCE.url}
            target="_blank"
            rel="noopener noreferrer"
            className="mx-[1px] align-super font-mono text-[0.6em] font-medium text-accent no-underline hover:underline"
          >
            [1]
          </a>
          .
        </blockquote>
        <p className="mt-3 pl-5 text-[13px] leading-snug text-muted">
          <span className="font-mono text-accent">[1]</span>{" "}
          <a href={EXAMPLE_SOURCE.url} target="_blank" rel="noopener noreferrer" className="underline decoration-rule underline-offset-2 hover:text-ink hover:decoration-ink">
            {EXAMPLE_SOURCE.title}
          </a>{" "}
          <span className="font-mono text-[11.5px] text-faint">{domain(EXAMPLE_SOURCE.url)}</span>
        </p>
      </figure>

      <p className="mt-8 text-[14px] text-muted">
        Pick one of the examples above to see it in action. A run usually takes 1 to 3 minutes.
      </p>
    </div>
  );
}

// A sentence from a real run ("Impact of electric vehicles on India's power grid"), quoted word for word.
const EXAMPLE_SOURCE = {
  title: "How Electric Vehicles Will Impact Electricity Demand, India's Grid Capacity",
  url: "https://inc42.com/features/how-electric-vehicles-will-impact-electricity-demand-indias-grid-capacity",
};

/** During a run: the report takes shape as each agent finishes. */
export function WorkingDraft(props: {
  topic: string;
  elapsed: number;
  outline: string[];
  gathered: Source[];
  stations: Record<AgentName, StationState>;
  revisions: number;
}) {
  const { topic, elapsed, outline, gathered, stations, revisions } = props;
  const writing = stations.writer === "running";
  const checking = stations.critic === "running";

  return (
    <div>
      <p className={meta}>
        Working on it · <span className="font-mono text-[12.5px] tabular-nums">{clock(elapsed)}</span>
      </p>
      <h2 className={title}>{topic}</h2>

      <h3 className={`${plainHeading} mt-10`}>Questions to answer</h3>
      {outline.length > 0 ? (
        <ol className="space-y-2 text-[15.5px] leading-snug">
          {outline.map((question, i) => (
            <li key={i} className="grid grid-cols-[2rem_1fr]">
              <span className="font-mono text-[12px] leading-[1.9] text-faint">{String(i + 1).padStart(2, "0")}</span>
              {question}
            </li>
          ))}
        </ol>
      ) : (
        <Placeholder lines={3} caption="Breaking the topic into smaller questions…" />
      )}

      {stations.researcher !== "idle" && (
        <>
          <h3 className={plainHeading}>Sources found{gathered.length > 0 && ` (${gathered.length})`}</h3>
          {gathered.length > 0 ? (
            <ul className="flex flex-wrap gap-2">
              {gathered.map((s) => (
                <li key={s.id} className="rounded-md border border-rule px-2 py-1 font-mono text-[11.5px] text-muted">
                  <span className="text-accent">[{s.id}]</span> {domain(s.url)}
                </li>
              ))}
            </ul>
          ) : (
            <Placeholder lines={2} caption="Searching the web and reading pages…" />
          )}
        </>
      )}

      {(writing || checking) && (
        <>
          <h3 className={plainHeading}>Draft</h3>
          <Placeholder
            lines={5}
            caption={
              checking
                ? "Checking each claim against the page it came from…"
                : revisions > 0 || stations.critic === "issues"
                  ? "Fixing the problems the checker found…"
                  : "Writing the first draft…"
            }
          />
        </>
      )}
    </div>
  );
}

function Placeholder({ lines, caption }: { lines: number; caption: string }) {
  return (
    <div>
      <div className="space-y-2.5" aria-hidden>
        {Array.from({ length: lines }, (_, i) => (
          <div key={i} className="h-[11px] animate-pulse bg-rule/70 motion-reduce:animate-none" style={{ width: `${92 - ((i * 17) % 35)}%` }} />
        ))}
      </div>
      <p className="mt-3 text-[14px] text-muted">{caption}</p>
    </div>
  );
}

/** After a run: the finished report, its verdict and references. */
export function FinalReport({ topic, result, elapsed, criticNotes }: { topic: string; result: Result; elapsed: number; criticNotes: string[] }) {
  const [copied, setCopied] = useState(false);
  const words = result.report.split(/\s+/).filter(Boolean).length;
  const today = new Date().toLocaleDateString("en-GB", { day: "numeric", month: "long", year: "numeric" });

  function download() {
    const blob = new Blob([result.markdown], { type: "text/markdown" });
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = `${slug(topic)}.md`;
    link.click();
    URL.revokeObjectURL(url);
  }

  async function copy() {
    await navigator.clipboard.writeText(result.markdown);
    setCopied(true);
    setTimeout(() => setCopied(false), 1800);
  }

  return (
    <div>
      <div className="flex flex-wrap items-center justify-between gap-3">
        <p className={meta}>{today}</p>
        <span className="flex gap-2">
          <button onClick={copy} className="rounded-lg border border-rule px-3 py-1.5 text-[13px] font-medium transition-colors hover:border-ink">
            {copied ? "Copied" : "Copy Markdown"}
          </button>
          <button onClick={download} className="rounded-lg bg-accent px-3 py-1.5 text-[13px] font-semibold text-paper transition-colors hover:bg-ink">
            Download .md
          </button>
        </span>
      </div>
      <h2 className={title}>{topic}</h2>

      <div className="mt-5 flex flex-wrap items-center gap-x-4 gap-y-2 border-y border-rule py-3">
        <Verdict approved={result.approved} open={criticNotes.length} />
        <span className="font-mono text-[12px] text-muted">
          {plural(result.sources.length, "source")} · {plural(result.revisions, "revision")} · {words} words · {clock(elapsed)}
        </span>
      </div>

      <div className="mt-8 max-w-[68ch]">
        <ReportView report={result.report} sources={result.sources} />

        {!result.approved && criticNotes.length > 0 && (
          <aside className="mt-10 rounded-r-lg border-l-2 border-warn bg-paper/60 px-5 py-4">
            <p className="text-[15px] font-semibold text-warn">Still not fully checked</p>
            <p className="mt-1 text-[13.5px] text-muted">
              The checker still had these concerns after the last rewrite, so double-check these parts yourself.
            </p>
            <ul className="mt-3 list-disc space-y-1.5 pl-5 text-[14px] leading-snug">
              {criticNotes.map((note, i) => (
                <li key={i}>{note}</li>
              ))}
            </ul>
          </aside>
        )}

        <SourceList sources={result.sources} />
      </div>
    </div>
  );
}

function Verdict({ approved, open }: { approved: boolean; open: number }) {
  const look = approved ? "border-good text-good" : "border-warn text-warn";
  return (
    <span className={`rounded-md border px-2 py-1 font-mono text-[11px] font-medium tracking-[0.12em] uppercase ${look}`}>
      {approved ? "✓ Passed fact-check" : `${plural(open, "open issue")}`}
    </span>
  );
}
