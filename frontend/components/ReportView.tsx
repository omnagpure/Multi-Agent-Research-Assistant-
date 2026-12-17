import ReactMarkdown from "react-markdown";

import type { Source } from "@/lib/api";

const CITATION = /\[(\d+(?:\s*,\s*\d+)*)\]/g; // [3] or [1, 4]

/**
 * Turn every valid [n] into a markdown link to #source-n, so clicking it jumps
 * to that source in the list. Numbers with no matching source stay plain text.
 */
function linkCitations(report: string, sources: Source[]): string {
  const ids = new Set(sources.map((s) => s.id));
  return report.replace(CITATION, (match, group: string) => {
    const numbers = group.split(/\s*,\s*/).map(Number);
    if (!numbers.every((n) => ids.has(n))) return match;
    return numbers.map((n) => `[\\[${n}\\]](#source-${n})`).join("");
  });
}

/**
 * Renders the report. react-markdown does not render raw HTML, which matters here:
 * the text comes from an LLM that read random web pages, so it must never be able
 * to inject a <script> into our page.
 */
export default function ReportView({ report, sources }: { report: string; sources: Source[] }) {
  return (
    <article className="space-y-3 leading-relaxed">
      <ReactMarkdown
        components={{
          h1: ({ children }) => <h2 className="mt-6 text-2xl font-bold">{children}</h2>,
          h2: ({ children }) => <h3 className="mt-6 text-xl font-semibold">{children}</h3>,
          h3: ({ children }) => <h4 className="mt-4 text-lg font-semibold">{children}</h4>,
          p: ({ children }) => <p className="text-slate-800 dark:text-slate-200">{children}</p>,
          ul: ({ children }) => <ul className="list-disc space-y-1 pl-6">{children}</ul>,
          ol: ({ children }) => <ol className="list-decimal space-y-1 pl-6">{children}</ol>,
          a: ({ href, children }) =>
            href?.startsWith("#source-") ? (
              <a href={href} className="align-super text-xs font-semibold text-blue-700 no-underline hover:underline dark:text-blue-400">
                {children}
              </a>
            ) : (
              <a href={href} target="_blank" rel="noopener noreferrer" className="text-blue-700 underline dark:text-blue-400">
                {children}
              </a>
            ),
        }}
      >
        {linkCitations(report, sources)}
      </ReactMarkdown>
    </article>
  );
}
