import type { AgentName } from "@/lib/api";
import type { StationState } from "@/lib/useResearch";

// The LangGraph, drawn: four stations in order, with the Writer <-> Critic
// revision loop marked by a bracket that counts revisions as they happen.

const STATIONS: { agent: AgentName; name: string; does: string }[] = [
  { agent: "planner", name: "Planner", does: "Splits your topic into 3 to 5 smaller questions" },
  { agent: "researcher", name: "Researcher", does: "Searches the web, reads the pages and keeps the most relevant parts" },
  { agent: "writer", name: "Writer", does: "Writes the report from those parts only, with a source for each fact" },
  { agent: "critic", name: "Critic", does: "Checks each fact against its source and sends the draft back if needed" },
];

type Props = {
  stations: Record<AgentName, StationState>;
  revisions: number;
  maxRevisions?: number;
};

export default function Pipeline({ stations, revisions, maxRevisions = 2 }: Props) {
  const station = (index: number, last = false) => (
    <Station key={STATIONS[index].agent} n={index + 1} {...STATIONS[index]} state={stations[STATIONS[index].agent]} last={last} />
  );

  return (
    <ol>
      {station(0)}
      {station(1)}
      <li className="relative">
        <ol>
          {station(2)}
          {station(3, true)}
        </ol>
        <LoopBracket revisions={revisions} max={maxRevisions} active={stations.writer === "running" && revisions > 0} />
      </li>
    </ol>
  );
}

function Station({ n, name, does, state, last }: { n: number; name: string; does: string; state: StationState; last: boolean }) {
  const finished = state === "done" || state === "approved" || state === "issues";
  return (
    <li className="relative flex gap-3 pb-5 last:pb-0">
      {!last && <span aria-hidden className={`absolute top-[22px] bottom-1 left-[7px] w-px ${finished ? "bg-ink" : "bg-rule"}`} />}
      <Marker state={state} />
      <div className="min-w-0 flex-1 pr-12">
        <div className="flex flex-wrap items-baseline gap-x-2">
          <span className="font-mono text-[11px] text-faint">0{n}</span>
          <span className="text-[15px] font-semibold">{name}</span>
          <StateLabel state={state} />
        </div>
        <p className="mt-0.5 text-[13px] leading-snug text-muted">{does}</p>
      </div>
    </li>
  );
}

function Marker({ state }: { state: StationState }) {
  const look: Record<StationState, string> = {
    idle: "border-rule bg-paper",
    running: "border-accent bg-sheet",
    done: "border-ink bg-ink",
    approved: "border-good bg-good",
    issues: "border-warn bg-warn",
    failed: "border-accent bg-paper",
  };
  return (
    <span className={`relative mt-[3px] h-[15px] w-[15px] shrink-0 rounded-full border-2 ${look[state]}`}>
      {state === "running" && (
        <>
          <span className="absolute inset-[2px] rounded-full bg-accent" />
          <span className="absolute -inset-[3px] animate-ping rounded-full border border-accent opacity-60 motion-reduce:hidden" />
        </>
      )}
    </span>
  );
}

function StateLabel({ state }: { state: StationState }) {
  const label: Record<StationState, [string, string]> = {
    idle: ["waiting", "text-faint"],
    running: ["working", "text-accent"],
    done: ["done", "text-muted"],
    approved: ["approved", "text-good"],
    issues: ["found issues", "text-warn"],
    failed: ["stopped", "text-accent"],
  };
  const [text, color] = label[state];
  return <span className={`font-mono text-[11px] ${color}`}>{text}</span>;
}

function LoopBracket({ revisions, max, active }: { revisions: number; max: number; active: boolean }) {
  const used = revisions > 0;
  return (
    <div aria-hidden className="pointer-events-none absolute top-[10px] right-0 bottom-[22px] flex items-center">
      <span className={`h-full w-4 rounded-r-md border-y border-r ${used ? "border-accent" : "border-faint"} ${active ? "animate-pulse" : ""}`} />
      <span className={`ml-1 font-mono text-[10px] tracking-wide [writing-mode:vertical-rl] ${used ? "text-accent" : "text-faint"}`}>
        {used ? `rewrite ${revisions} of ${max}` : `up to ${max} rewrites`}
      </span>
    </div>
  );
}
