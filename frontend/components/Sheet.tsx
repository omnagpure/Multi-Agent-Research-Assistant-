"use client";

import { useState } from "react";

import type { AgentName, Source } from "@/lib/api";
import { clock, domain, plural, slug } from "@/lib/format";
import type { Result, StationState } from "@/lib/useResearch";

import ReportView, { sectionHeading } from "./ReportView";
import SourceList from "./SourceList";

const kicker = "font-mono text-[11.5px] uppercase tracking-[0.16em] text-muted";
const title = "mt-3 font-serif text-[30px] leading-[1.15] font-medium tracking-[-0.01em] text-balance sm:text-[38px]";

/** Before any run: what the tool does, in a few lines. */
export function Intro() {
  const points = [
    ["Cited claims", "Every factual sentence links to the web page it came from. Hover a citation to see the source."],
    ["Checked drafts", "A Critic agent checks each citation by rule and with the LLM, and sends weak drafts back."],
    ["Plain Markdown", "Download the finished report with its numbered references, ready to edit."],
  ];
  return (
    <div>
      <p className={kicker}>How it works</p>
      <h2 className={title}>A small research team, made of four agents.</h2>
      <p className="mt-5 max-w-[60ch] font-serif text-[18px] leading-[1.7] text-ink/85">
        Ask a question. The <em>Planner</em> splits it into sub-questions, the <em>Researcher</em> searches the web and
        keeps the passages that match best, the <em>Writer</em> drafts a report from those passages only, and the{" "}
        <em>Critic</em> fact-checks the draft against them — sending it back for revision when a claim doesn&apos;t hold up.
      </p>
      <ol className="mt-10 grid gap-6 border-t border-rule pt-6 sm:grid-cols-3">
        {points.map(([head, body], i) => (
          <li key={head}>
            <span className="font-mono text-[11px] text-accent">0{i + 1}</span>
            <h3 className="mt-1 text-[15px] font-semibold">{head}</h3>
            <p className="mt-1 text-[14px] leading-relaxed text-muted">{body}</p>
          </li>
        ))}
      </ol>
    </div>
  );
}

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
      <p className={kicker}>
        Working draft · <span className="tabular-nums">{clock(elapsed)}</span>
      </p>
      <h2 className={title}>{topic}</h2>

      <h3 className={`${sectionHeading} mt-10`}>Outline</h3>
      {outline.length > 0 ? (
        <ol className="space-y-2 font-serif text-[17px] leading-snug">
          {outline.map((question, i) => (
            <li key={i} className="grid grid-cols-[2rem_1fr]">
              <span className="font-mono text-[12px] leading-[1.9] text-faint">{String(i + 1).padStart(2, "0")}</span>
              {question}
            </li>
          ))}
        </ol>
      ) : (
        <Placeholder lines={3} caption="The Planner is breaking the topic into sub-questions…" />
      )}

      {stations.researcher !== "idle" && (
        <>
          <h3 className={sectionHeading}>Sources gathered{gathered.length > 0 && ` · ${gathered.length}`}</h3>
          {gathered.length > 0 ? (
            <ul className="flex flex-wrap gap-2">
              {gathered.map((s) => (
                <li key={s.id} className="border border-rule px-2 py-1 font-mono text-[11.5px] text-muted">
                  <span className="text-accent">[{s.id}]</span> {domain(s.url)}
                </li>
              ))}
            </ul>
          ) : (
            <Placeholder lines={2} caption="The Researcher is searching the web and reading pages…" />
          )}
        </>
      )}

      {(writing || checking) && (
        <>
          <h3 className={sectionHeading}>Draft</h3>
          <Placeholder
            lines={5}
            caption={
              checking
                ? "The Critic is checking every claim against its source…"
                : revisions > 0 || stations.critic === "issues"
                  ? "The Writer is revising the draft to fix the Critic's notes…"
                  : "The Writer is drafting from the selected passages…"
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
      <p className="mt-3 font-serif text-[15px] text-muted italic">{caption}</p>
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
        <p className={kicker}>Research report · {today}</p>
        <span className="flex gap-2">
          <button onClick={copy} className="border border-ink px-3 py-1.5 text-[13px] font-medium hover:bg-ink hover:text-paper">
            {copied ? "Copied" : "Copy Markdown"}
          </button>
          <button onClick={download} className="bg-ink px-3 py-1.5 text-[13px] font-medium text-paper hover:bg-accent">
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
          <aside className="mt-10 border-l-2 border-warn bg-paper/60 px-5 py-4">
            <p className="font-mono text-[11.5px] tracking-[0.14em] text-warn uppercase">Critic&apos;s open notes</p>
            <p className="mt-1 text-[13.5px] text-muted">
              The revision limit was reached before these were resolved. Read the related claims with care.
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
    <span className={`border-[1.5px] px-2 py-1 font-mono text-[11px] font-medium tracking-[0.12em] uppercase ${look}`}>
      {approved ? "✓ Verified by Critic" : `${plural(open, "open issue")}`}
    </span>
  );
}
