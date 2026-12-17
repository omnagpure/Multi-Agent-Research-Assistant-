"use client";

import { useEffect, useRef } from "react";

import { clock } from "@/lib/format";
import type { LogEntry } from "@/lib/useResearch";

/**
 * A lab-notebook style log of what each agent did, with timestamps.
 * Only finished steps are listed: the Pipeline above already shows who is working.
 */
export default function ActivityLog({ log }: { log: LogEntry[] }) {
  const box = useRef<HTMLDivElement>(null);
  const entries = log.filter((entry) => entry.kind !== "start");

  // Keep the newest entry in view without scrolling the whole page.
  useEffect(() => {
    if (box.current) box.current.scrollTop = box.current.scrollHeight;
  }, [entries.length]);

  if (entries.length === 0) {
    return (
      <p className="font-mono text-[12px] text-faint">
        {log.length > 0 ? "Waiting for the first agent to finish…" : "No activity yet. Ask a question to start."}
      </p>
    );
  }

  return (
    <div ref={box} className="max-h-[360px] overflow-y-auto pr-1">
      <ol className="space-y-3" aria-live="polite">
        {entries.map((entry) => (
          <li key={entry.id} className="border-l border-rule pl-3">
            <div className="flex gap-3 font-mono text-[11px] tracking-wide text-faint uppercase">
              <span className="tabular-nums">{clock(entry.at)}</span>
              <span className="text-muted">{entry.agent}</span>
            </div>
            <p className="mt-0.5 text-[13.5px] leading-snug">{entry.message}</p>
            {entry.details && entry.details.length > 0 && (
              <details className="group mt-1 text-[12.5px]">
                <summary className="cursor-pointer list-none font-mono text-[11px] text-muted hover:text-ink">
                  <span className="inline-block transition-transform group-open:rotate-90">›</span>{" "}
                  {entry.agent === "planner" ? "sub-questions" : `${entry.details.length} ${entry.details.length === 1 ? "issue" : "issues"}`}
                </summary>
                <ul className="mt-1.5 space-y-1.5 text-muted">
                  {entry.details.map((detail, i) => (
                    <li key={i} className="leading-snug">
                      {detail}
                    </li>
                  ))}
                </ul>
              </details>
            )}
          </li>
        ))}
      </ol>
    </div>
  );
}
