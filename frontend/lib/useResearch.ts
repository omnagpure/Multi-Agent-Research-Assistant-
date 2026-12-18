"use client";

// All the state of one research run, driven by the backend's event stream.
// The page only renders what this hook returns.

import { useEffect, useRef, useState } from "react";

import { API_URL, IS_LOCAL, checkHealth, streamResearch, type AgentName, type Source, type StreamEvent } from "./api";

export type ServerState = "checking" | "waking" | "ready" | "down";
export type StationState = "idle" | "running" | "done" | "issues" | "approved" | "failed";
export type Result = Extract<StreamEvent, { type: "result" }>;

export type LogEntry = {
  id: number;
  at: number; // seconds since the run started
  agent: AgentName;
  kind: "start" | "done" | "error";
  message: string;
  details?: string[];
};

const IDLE: Record<AgentName, StationState> = { planner: "idle", researcher: "idle", writer: "idle", critic: "idle" };

export function useResearch() {
  const [server, setServer] = useState<ServerState>("checking");
  const [running, setRunning] = useState(false);
  const [elapsed, setElapsed] = useState(0);
  const [stations, setStations] = useState(IDLE);
  const [log, setLog] = useState<LogEntry[]>([]);
  const [outline, setOutline] = useState<string[]>([]); // the Planner's sub-questions
  const [gathered, setGathered] = useState<Source[]>([]); // every source the Researcher kept
  const [revisions, setRevisions] = useState(0);
  const [criticNotes, setCriticNotes] = useState<string[]>([]); // the Critic's latest issues
  const [result, setResult] = useState<Result | null>(null);
  const [error, setError] = useState<string | null>(null);

  const abortRef = useRef<AbortController | null>(null);
  const startRef = useRef(0);
  const idRef = useRef(0);

  // Wake the backend as soon as the page opens. Render's free server sleeps after
  // inactivity and takes ~30-60 s to start, so say so instead of looking broken.
  useEffect(() => {
    let cancelled = false;
    const slow = setTimeout(() => !cancelled && setServer((s) => (s === "checking" ? "waking" : s)), 3000);
    (async () => {
      // Keep trying for up to 2 minutes: a cold start or a redeploy can take that long.
      const deadline = Date.now() + 120_000;
      while (!cancelled && Date.now() < deadline) {
        if (await checkHealth()) {
          if (!cancelled) setServer("ready");
          clearTimeout(slow);
          return;
        }
        await new Promise((r) => setTimeout(r, 5000));
      }
      if (!cancelled) setServer("down");
    })();
    return () => {
      cancelled = true;
      clearTimeout(slow);
    };
  }, []);

  // A running clock, so waits on the free AI tier's rate limit don't look frozen.
  useEffect(() => {
    if (!running) return;
    const timer = setInterval(() => setElapsed(Math.round((Date.now() - startRef.current) / 1000)), 1000);
    return () => clearInterval(timer);
  }, [running]);

  function addLog(entry: Omit<LogEntry, "id" | "at">) {
    const at = Math.round((Date.now() - startRef.current) / 1000);
    setLog((prev) => [...prev, { ...entry, id: idRef.current++, at }]);
  }

  function handleEvent(event: StreamEvent) {
    switch (event.type) {
      case "status": // an agent started
        setStations((s) => ({ ...s, [event.agent]: "running" }));
        addLog({ agent: event.agent, kind: "start", message: event.message });
        break;

      case "agent": {
        // an agent finished
        const data = event.data;
        let state: StationState = "done";
        let details: string[] | undefined;
        if (event.agent === "planner") {
          details = (data.sub_questions as string[]) ?? [];
          setOutline(details);
        } else if (event.agent === "researcher") {
          setGathered((data.sources as Source[]) ?? []);
        } else if (event.agent === "writer") {
          setRevisions(Number(data.revision ?? 0));
        } else if (event.agent === "critic") {
          details = (data.issues as string[]) ?? [];
          state = data.approved ? "approved" : "issues";
          setCriticNotes(details);
        }
        setStations((s) => ({ ...s, [event.agent]: state }));
        addLog({ agent: event.agent, kind: "done", message: event.message, details });
        break;
      }

      case "result":
        setResult(event);
        break;

      case "error":
        setError(event.message);
        break;
    }
  }

  async function run(topic: string) {
    const text = topic.trim();
    if (text.length < 5 || text.length > 200) {
      setError("Please enter a topic between 5 and 200 characters.");
      return;
    }

    // The backend may have come back (or woken up) since the page loaded.
    if (server !== "ready") {
      if (await checkHealth()) {
        setServer("ready");
      } else {
        setServer("down");
        setError(IS_LOCAL ? `Can't reach the backend at ${API_URL}. Is it running?` : "The server isn't responding. Please try again in a minute.");
        return;
      }
    }

    setStations(IDLE);
    setLog([]);
    setOutline([]);
    setGathered([]);
    setRevisions(0);
    setCriticNotes([]);
    setResult(null);
    setError(null);
    setElapsed(0);
    startRef.current = Date.now();
    setRunning(true);

    const controller = new AbortController();
    abortRef.current = controller;
    let finished = false;
    try {
      await streamResearch(
        text,
        (event) => {
          if (event.type === "result" || event.type === "error") finished = true;
          handleEvent(event);
        },
        controller.signal,
      );
      if (!finished) setError("The connection was lost before the report was finished. Please try again.");
    } catch (err) {
      if (controller.signal.aborted) setError("Research cancelled.");
      else setError(err instanceof Error && err.message !== "Failed to fetch" ? err.message : "Could not reach the server. Please try again.");
    } finally {
      setRunning(false);
      // Any agent still "working" didn't finish.
      setStations((s) => {
        const next = { ...s };
        for (const agent of Object.keys(next) as AgentName[]) if (next[agent] === "running") next[agent] = "failed";
        return next;
      });
    }
  }

  return {
    server,
    running,
    elapsed,
    stations,
    log,
    outline,
    gathered,
    revisions,
    criticNotes,
    result,
    error,
    run,
    cancel: () => abortRef.current?.abort(),
  };
}
