import type { Source } from "@/lib/api";
import { domain } from "@/lib/format";

import { sectionHeading } from "./ReportView";

/** Numbered references. Each has id="source-n" so a [n] citation in the report can jump to it. */
export default function SourceList({ sources }: { sources: Source[] }) {
  if (sources.length === 0) return null;

  return (
    <section className="mt-12">
      <h3 className={sectionHeading}>References</h3>
      <ol className="space-y-2">
        {sources.map((source) => (
          <li
            key={source.id}
            id={`source-${source.id}`}
            className="reference -mx-2 grid scroll-mt-24 grid-cols-[2.5rem_1fr] px-2 py-1.5"
          >
            <span className="pt-[3px] font-mono text-[13px] text-accent">[{source.id}]</span>
            <div className="min-w-0">
              <a
                href={source.url}
                target="_blank"
                rel="noopener noreferrer"
                className="font-serif text-[16.5px] leading-snug underline decoration-rule underline-offset-[3px] hover:decoration-ink"
              >
                {source.title}
              </a>
              <div className="mt-0.5 truncate font-mono text-[11.5px] text-muted">{domain(source.url)}</div>
            </div>
          </li>
        ))}
      </ol>
    </section>
  );
}
