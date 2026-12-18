import ReactMarkdown from "react-markdown";

import type { Source } from "@/lib/api";
import { domain } from "@/lib/format";

// [3] or [1, 4], with any spaces before it (a superscript sits right against its word)
const CITATION = /[ \t]*\[(\d+(?:\s*,\s*\d+)*)\]/g;

/**
 * Turn every valid [n] into a markdown link to #source-n, so clicking it jumps
 * to that reference. Numbers with no matching source stay plain text.
 */
function linkCitations(report: string, sources: Source[]): string {
  const ids = new Set(sources.map((s) => s.id));
  return report.replace(CITATION, (match: string, group: string) => {
    const numbers = group.split(/\s*,\s*/).map(Number);
    if (!numbers.every((n) => ids.has(n))) return match;
    return numbers.map((n) => `[\\[${n}\\]](#source-${n})`).join("");
  });
}

export const sectionHeading =
  "mt-10 mb-3 flex items-center gap-3 font-sans text-[12px] font-semibold uppercase tracking-[0.14em] text-muted after:h-px after:flex-1 after:bg-rule first:mt-0";

/**
 * Renders the report like a journal article.
 *
 * react-markdown does not render raw HTML, which matters here: the text comes
 * from an LLM that read random web pages, so it must never be able to inject a
 * <script> into our page.
 */
export default function ReportView({ report, sources }: { report: string; sources: Source[] }) {
  const byId = new Map(sources.map((s) => [s.id, s]));

  return (
    <div className="font-serif">
      <ReactMarkdown
        components={{
          h1: ({ children }) => <h3 className={sectionHeading}>{children}</h3>,
          h2: ({ children }) => <h3 className={sectionHeading}>{children}</h3>,
          h3: ({ children }) => <h4 className="mt-6 mb-2 text-[19px] font-semibold">{children}</h4>,
          p: ({ children }) => <p className="mb-4 text-[17.5px] leading-[1.72] text-ink/90">{children}</p>,
          ul: ({ children }) => <ul className="mb-4 list-disc space-y-1.5 pl-6 text-[17.5px] leading-[1.65]">{children}</ul>,
          ol: ({ children }) => <ol className="mb-4 list-decimal space-y-1.5 pl-6 text-[17.5px] leading-[1.65]">{children}</ol>,
          strong: ({ children }) => <strong className="font-semibold text-ink">{children}</strong>,
          a: ({ href, children }) => {
            const id = href?.match(/^#source-(\d+)$/)?.[1];
            const source = id ? byId.get(Number(id)) : undefined;
            if (!source) {
              return (
                <a href={href} target="_blank" rel="noopener noreferrer" className="underline decoration-rule underline-offset-2 hover:decoration-ink">
                  {children}
                </a>
              );
            }
            return (
              <a
                href={href}
                className="group relative mx-[1px] align-super font-mono text-[0.6em] font-medium text-accent no-underline hover:underline focus-visible:outline-1 focus-visible:outline-accent"
                aria-label={`Source ${source.id}: ${source.title}`}
              >
                {children}
                {/* Hover card: which page this claim came from, without leaving the text. */}
                <span
                  role="tooltip"
                  className="pointer-events-none absolute bottom-full left-1/2 z-20 mb-2 hidden w-72 -translate-x-1/2 rounded-lg border border-rule bg-sheet px-3 py-2.5 text-left align-baseline font-sans text-[13px] leading-snug font-normal text-ink shadow-[0_16px_40px_-12px_rgba(0,0,0,0.9)] group-hover:block group-focus-visible:block"
                >
                  <span className="block font-medium">{source.title}</span>
                  <span className="mt-1 block font-mono text-[11px] text-muted">{domain(source.url)}</span>
                </span>
              </a>
            );
          },
        }}
      >
        {linkCitations(report, sources)}
      </ReactMarkdown>
    </div>
  );
}
