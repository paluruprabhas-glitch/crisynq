import { useEffect, useState } from "react";
import { ArrowRightLeft, Bot, Clock, RefreshCw } from "lucide-react";
import { Badge } from "../components/ui/Badge";
import { apiRequest } from "../services/api";
import type { AgentMessage, AgentRun } from "../types";

export function AgentsPage() {
  const [runs, setRuns] = useState<AgentRun[]>([]);
  const [messages, setMessages] = useState<AgentMessage[]>([]);
  const [selectedRun, setSelectedRun] = useState<AgentRun | null>(null);
  const [includeSim, setIncludeSim] = useState(true);

  const loadData = async () => {
    const q = `include_simulated=${includeSim}`;
    const [r, m] = await Promise.all([
      apiRequest<AgentRun[]>(`/api/agents/runs?${q}`),
      apiRequest<AgentMessage[]>(`/api/agents/messages?${q}`),
    ]);
    setRuns(r);
    setMessages(m);
    if (r.length > 0 && !selectedRun) {
      setSelectedRun(r[0]);
    }
  };

  useEffect(() => {
    loadData();
  }, [includeSim]);

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="font-display text-2xl font-bold text-white">AI Agent Command Center</h1>
          <p className="text-sm text-slate-400">
            Inspect actual LangGraph execution records, structured JSON outputs, evidence logs, confidence, and inter-agent messages.
          </p>
        </div>
        <div className="flex items-center gap-3">
          <label className="inline-flex items-center gap-2 text-xs text-slate-300 glass-panel px-3 py-2 rounded-xl cursor-pointer">
            <input type="checkbox" checked={includeSim} onChange={(e) => setIncludeSim(e.target.checked)} className="accent-cyan-400" />
            Include Simulation Runs
          </label>
          <button onClick={loadData} className="inline-flex items-center gap-1.5 rounded-xl border border-slate-700 px-3.5 py-2 text-xs text-slate-200">
            <RefreshCw className="w-3.5 h-3.5" />
            Refresh
          </button>
        </div>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        {/* Agent Execution Timeline */}
        <div className="glass-panel rounded-2xl p-4 space-y-2.5 max-h-[600px] overflow-y-auto">
          <h2 className="font-display text-sm font-semibold text-cyan-300 uppercase tracking-wider mb-2">
            Agent Executions ({runs.length})
          </h2>
          {runs.length === 0 ? (
            <p className="text-xs text-slate-400 py-8 text-center">No agent executions found. Run orchestration from Incidents or Flood Simulation.</p>
          ) : (
            runs.map((run) => (
              <div
                key={run.id}
                onClick={() => setSelectedRun(run)}
                className={`rounded-xl border p-3 cursor-pointer transition ${
                  selectedRun?.id === run.id ? "border-cyan-400/60 bg-cyan-500/10" : "border-slate-800 bg-slate-900/60 hover:border-slate-700"
                }`}
              >
                <div className="flex items-center justify-between gap-2">
                  <span className="text-xs font-semibold text-white flex items-center gap-1.5">
                    <Bot className="w-3.5 h-3.5 text-cyan-400" />
                    {run.agent_name}
                  </span>
                  <Badge variant={run.status === "completed" ? "emerald" : "red"}>{run.status}</Badge>
                </div>
                <p className="text-[11px] text-slate-400 mt-1">{run.current_task}</p>
                <div className="flex items-center justify-between text-[10px] font-mono text-slate-400 mt-2">
                  <span className="inline-flex items-center gap-1"><Clock className="w-3 h-3" /> {run.execution_time_ms} ms</span>
                  <span>Conf: {(run.confidence * 100).toFixed(0)}%</span>
                  {run.is_simulated && <Badge variant="purple">SIM</Badge>}
                </div>
              </div>
            ))
          )}
        </div>

        {/* Selected Agent Inspector */}
        <div className="lg:col-span-2 space-y-6">
          {selectedRun ? (
            <div className="glass-panel rounded-2xl p-5 space-y-4">
              <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-800 pb-3">
                <div>
                  <h2 className="font-display text-lg font-bold text-white">{selectedRun.agent_name}</h2>
                  <p className="text-xs text-slate-400">
                    Mode: <span className="font-mono text-cyan-300">{selectedRun.execution_mode}</span> · Connected:{" "}
                    {selectedRun.connected_agents.join(", ")}
                  </p>
                </div>
                <Badge variant="cyan">Confidence {(selectedRun.confidence * 100).toFixed(1)}%</Badge>
              </div>

              <div>
                <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-400 mb-1.5">Evidence Recorded</h3>
                <ul className="space-y-1 text-xs text-slate-200 list-disc pl-5">
                  {selectedRun.evidence.map((ev, idx) => (
                    <li key={idx}>{ev}</li>
                  ))}
                </ul>
              </div>

              <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                <div>
                  <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-400 mb-1.5">Input Payload</h3>
                  <pre className="rounded-xl bg-[#040812] border border-slate-800 p-3 text-[11px] font-mono text-cyan-200 overflow-auto max-h-60">
                    {JSON.stringify(selectedRun.input_payload, null, 2)}
                  </pre>
                </div>
                <div>
                  <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-400 mb-1.5">Actual Structured Output</h3>
                  <pre className="rounded-xl bg-[#040812] border border-slate-800 p-3 text-[11px] font-mono text-emerald-200 overflow-auto max-h-60">
                    {JSON.stringify(selectedRun.output_payload, null, 2)}
                  </pre>
                </div>
              </div>
            </div>
          ) : (
            <div className="glass-panel rounded-2xl p-8 text-center text-sm text-slate-400">
              Select an agent execution from the timeline to inspect its structured I/O and evidence.
            </div>
          )}

          {/* Inter-Agent Messages */}
          <div className="glass-panel rounded-2xl p-5">
            <h2 className="font-display text-sm font-semibold text-white flex items-center gap-2 mb-3">
              <ArrowRightLeft className="w-4 h-4 text-cyan-400" />
              Inter-Agent Communication Log ({messages.length})
            </h2>
            <div className="space-y-2 max-h-60 overflow-y-auto">
              {messages.map((m) => (
                <div key={m.id} className="rounded-xl border border-slate-800 bg-slate-900/60 p-3 text-xs">
                  <div className="flex flex-wrap items-center justify-between gap-2 mb-1">
                    <span className="font-semibold text-cyan-300">
                      {m.sender_agent} → {m.recipient_agent}
                    </span>
                    <Badge variant="blue">{m.message_type}</Badge>
                  </div>
                  <p className="text-slate-300">{m.summary}</p>
                </div>
              ))}
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
