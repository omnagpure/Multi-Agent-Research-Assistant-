import type { Source } from "@/lib/api";

/** Numbered sources. Each item has id="source-n" so a [n] citation in the report can jump to it. */
export default function SourceList({ sources }: { sources: Source[] }) {
  if (sources.length === 0) return null;

  return (
    <section>
      <h2 className="mb-2 text-lg font-semibold">Sources</h2>
      <ol className="space-y-2">
        {sources.map((source) => (
          <li
            key={source.id}
            id={`source-${source.id}`}
            className="scroll-mt-24 rounded-lg p-2 text-sm transition-colors target:bg-yellow-100 dark:target:bg-yellow-900/40"
          >
            <span className="mr-2 font-mono font-semibold">[{source.id}]</span>
            <a href={source.url} target="_blank" rel="noopener noreferrer" className="text-blue-700 hover:underline dark:text-blue-400">
              {source.title}
            </a>
            <div className="truncate pl-8 text-xs text-slate-500">{source.url}</div>
          </li>
        ))}
      </ol>
    </section>
  );
}
