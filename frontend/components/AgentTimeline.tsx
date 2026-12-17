import type { AgentName } from "@/lib/api";

export type Step = {
  id: number;
  agent: AgentName;
  state: "running" | "done" | "failed";
  message: string;
  details?: string[]; // sub-questions or the Critic's issues
  tone?: "good" | "warn"; // Critic approved / found issues
};

const AGENTS: Record<AgentName, { icon: string; name: string; role: string }> = {
  planner: { icon: "🧭", name: "Planner", role: "Splits the topic into sub-questions" },
  researcher: { icon: "🔎", name: "Researcher", role: "Searches, reads pages, ranks passages (TF-IDF)" },
  writer: { icon: "✍️", name: "Writer", role: "Writes the report from the passages, with citations" },
  critic: { icon: "🧐", name: "Critic", role: "Fact-checks the draft against the sources" },
};

export default function AgentTimeline({ steps }: { steps: Step[] }) {
  if (steps.length === 0) return null;

  return (
    <ol className="space-y-3" aria-live="polite">
      {steps.map((step) => {
        const agent = AGENTS[step.agent];
        return (
          <li
            key={step.id}
            className="flex gap-3 rounded-xl border border-slate-200 bg-white p-3 shadow-sm dark:border-slate-700 dark:bg-slate-900"
          >
            <span className="text-2xl leading-none" aria-hidden>
              {agent.icon}
            </span>
            <div className="min-w-0 flex-1">
              <div className="flex items-center gap-2">
                <span className="font-semibold">{agent.name}</span>
                <StateBadge step={step} />
              </div>
              <p className="text-sm text-slate-600 dark:text-slate-300">{step.message}</p>
              {step.details && step.details.length > 0 && (
                <details className="mt-1 text-sm" open={step.agent === "planner"}>
                  <summary className="cursor-pointer text-slate-500 hover:text-slate-800 dark:hover:text-slate-200">
                    {step.agent === "planner" ? "Sub-questions" : `Issues (${step.details.length})`}
                  </summary>
                  <ul className="mt-1 list-disc space-y-1 pl-5 text-slate-600 dark:text-slate-300">
                    {step.details.map((detail, i) => (
                      <li key={i}>{detail}</li>
                    ))}
                  </ul>
                </details>
              )}
            </div>
          </li>
        );
      })}
    </ol>
  );
}

function StateBadge({ step }: { step: Step }) {
  if (step.state === "running") {
    return (
      <span className="flex items-center gap-1 text-xs text-blue-600 dark:text-blue-400">
        <span className="h-3 w-3 animate-spin rounded-full border-2 border-current border-t-transparent" />
        working
      </span>
    );
  }
  if (step.state === "failed") return <span className="text-xs text-red-600">stopped</span>;
  if (step.tone === "warn") return <span className="text-xs text-amber-600">✗ issues found</span>;
  if (step.tone === "good") return <span className="text-xs text-green-600">✓ approved</span>;
  return <span className="text-xs text-green-600">✓ done</span>;
}
