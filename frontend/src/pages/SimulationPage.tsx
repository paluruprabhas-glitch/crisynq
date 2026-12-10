import { useEffect, useState } from "react";
import {
  CheckCircle2,
  FileText,
  FlaskConical,
  Pause,
  Play,
  RotateCcw,
  StepForward,
  Truck,
} from "lucide-react";
import { Badge } from "../components/ui/Badge";
import { apiRequest } from "../services/api";

interface SimStateResponse {
  simulation_state: {
    status: string;
    session_id?: string | null;
    incident_id?: string | null;
    workflow_run_id?: string | null;
    step_index: number;
  };
  deliveries: Array<{
    id: string;
    order_code: string;
    destination_name: string;
    approval_status: string;
    delivery_status: string;
    supplies: Array<{ item_name: string; quantity: number }>;
  }>;
  approvals: Array<{ id: string; title: string; status: string; action_type: string }>;
  agent_runs: Array<{ id: string; agent_name: string; status: string; execution_time_ms: number; confidence: number }>;
}

export function SimulationPage() {
  const [stateData, setStateData] = useState<SimStateResponse | null>(null);
  const [report, setReport] = useState<Record<string, unknown> | null>(null);
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState("");
  const [error, setError] = useState("");

  const refresh = async () => {
    const res = await apiRequest<SimStateResponse>("/api/simulation/state");
    setStateData(res);
  };

  useEffect(() => {
    refresh();
  }, []);

  const runAction = async (path: string, successText: string) => {
    setBusy(true);
    setError("");
    setMsg("");
    try {
      await apiRequest(path, { method: "POST" });
      setMsg(successText);
      await refresh();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Simulation action failed");
    } finally {
      setBusy(false);
    }
  };

  const approveSimItem = async (id: string) => {
    setBusy(true);
    setError("");
    try {
      await apiRequest(`/api/approvals/${id}/decide`, {
        method: "POST",
        body: JSON.stringify({ decision: "approved", comments: "Approved within Flood Simulation Centre" }),
      });
      setMsg("Simulated dispatch approved and inventory reserved transactionally.");
      await refresh();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Approval failed");
    } finally {
      setBusy(false);
    }
  };

  const loadReport = async () => {
    setError("");
    try {
      const rep = await apiRequest<Record<string, unknown>>("/api/simulation/report");
      setReport(rep);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not generate report");
    }
  };

  const simStatus = stateData?.simulation_state?.status || "idle";

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <div className="flex items-center gap-2.5">
            <h1 className="font-display text-2xl font-bold text-white">Flood Emergency Simulation Centre</h1>
            <Badge variant="purple">ISOLATED SIMULATED DATA</Badge>
          </div>
          <p className="text-sm text-slate-400 mt-1">
            End-to-end 3-zone flood scenario (3 warehouses, 5 vehicles, food/water/medical/blankets) strictly separated from live operational data.
          </p>
        </div>
        <Badge variant="cyan">State: {simStatus.toUpperCase()}</Badge>
      </div>

      {/* Controls */}
      <div className="glass-panel rounded-2xl p-5 flex flex-wrap items-center gap-3">
        <button
          disabled={busy}
          onClick={() => runAction("/api/simulation/start", "Flood simulation seeded & 6-Agent LangGraph Swarm executed!")}
          className="inline-flex items-center gap-2 rounded-xl bg-gradient-to-r from-blue-600 to-cyan-500 px-4 py-2.5 text-xs font-semibold text-white disabled:opacity-50"
        >
          <Play className="w-4 h-4" />
          Start Flood Simulation
        </button>
        <button
          disabled={busy}
          onClick={() => runAction("/api/simulation/pause", "Simulation paused.")}
          className="inline-flex items-center gap-2 rounded-xl border border-amber-500/40 bg-amber-500/10 px-4 py-2.5 text-xs font-semibold text-amber-200 disabled:opacity-50"
        >
          <Pause className="w-4 h-4" />
          Pause
        </button>
        <button
          disabled={busy}
          onClick={() => runAction("/api/simulation/resume", "Simulation resumed.")}
          className="inline-flex items-center gap-2 rounded-xl border border-cyan-500/40 bg-cyan-500/10 px-4 py-2.5 text-xs font-semibold text-cyan-200 disabled:opacity-50"
        >
          <FlaskConical className="w-4 h-4" />
          Resume
        </button>
        <button
          disabled={busy}
          onClick={() => runAction("/api/simulation/advance", "Simulated GPS convoy positions advanced along corridors.")}
          className="inline-flex items-center gap-2 rounded-xl bg-emerald-600 hover:bg-emerald-500 px-4 py-2.5 text-xs font-semibold text-white disabled:opacity-50"
        >
          <StepForward className="w-4 h-4" />
          Advance Simulated GPS Convoy
        </button>
        <button
          disabled={busy}
          onClick={loadReport}
          className="inline-flex items-center gap-2 rounded-xl border border-blue-500/40 bg-blue-500/10 px-4 py-2.5 text-xs font-semibold text-blue-200"
        >
          <FileText className="w-4 h-4" />
          Generate Final Report
        </button>
        <button
          disabled={busy}
          onClick={() => {
            setReport(null);
            runAction("/api/simulation/reset", "All simulated records cleared. Real operational records preserved.");
          }}
          className="ml-auto inline-flex items-center gap-2 rounded-xl border border-red-500/40 bg-red-500/10 px-4 py-2.5 text-xs font-semibold text-red-300 disabled:opacity-50"
        >
          <RotateCcw className="w-4 h-4" />
          Reset Simulation
        </button>
      </div>

      {msg && <div className="rounded-xl border border-emerald-500/40 bg-emerald-500/10 p-3 text-xs text-emerald-300">{msg}</div>}
      {error && <div className="rounded-xl border border-red-500/40 bg-red-500/10 p-3 text-xs text-red-300">{error}</div>}

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        {/* Agent Swarm Runs */}
        <div className="glass-panel rounded-2xl p-5 space-y-3">
          <h2 className="font-display text-sm font-semibold text-cyan-300 uppercase tracking-wider">
            6-Agent Execution Pipeline
          </h2>
          {(stateData?.agent_runs || []).length === 0 ? (
            <p className="text-xs text-slate-400">Click "Start Flood Simulation" to trigger all 6 agents.</p>
          ) : (
            stateData?.agent_runs.map((r, i) => (
              <div key={r.id} className="rounded-xl border border-slate-800 bg-slate-900/60 p-3 flex items-center justify-between text-xs">
                <div>
                  <span className="font-mono text-cyan-400 mr-2">0{i + 1}</span>
                  <span className="font-semibold text-white">{r.agent_name}</span>
                </div>
                <span className="font-mono text-emerald-300">{r.execution_time_ms}ms</span>
              </div>
            ))
          )}
        </div>

        {/* Simulated Approval Gate */}
        <div className="glass-panel rounded-2xl p-5 space-y-3">
          <h2 className="font-display text-sm font-semibold text-amber-300 uppercase tracking-wider">
            Human Approval Checkpoint
          </h2>
          {(stateData?.approvals || []).length === 0 ? (
            <p className="text-xs text-slate-400">Awaiting agent plan synthesis.</p>
          ) : (
            stateData?.approvals.map((ap) => (
              <div key={ap.id} className="rounded-xl border border-slate-800 bg-slate-900/60 p-3 space-y-2">
                <div className="flex items-center justify-between gap-2">
                  <span className="text-xs font-semibold text-white">{ap.title}</span>
                  <Badge variant={ap.status === "approved" ? "emerald" : "amber"}>{ap.status}</Badge>
                </div>
                {ap.status === "pending" && (
                  <button
                    disabled={busy}
                    onClick={() => approveSimItem(ap.id)}
                    className="w-full inline-flex items-center justify-center gap-1.5 rounded-lg bg-emerald-600 hover:bg-emerald-500 py-1.5 text-xs font-semibold text-white"
                  >
                    <CheckCircle2 className="w-3.5 h-3.5" />
                    Approve Simulated Dispatch
                  </button>
                )}
              </div>
            ))
          )}
        </div>

        {/* Simulated Deliveries */}
        <div className="glass-panel rounded-2xl p-5 space-y-3">
          <h2 className="font-display text-sm font-semibold text-emerald-300 uppercase tracking-wider">
            Simulated Relief Convoys (Sim GPS)
          </h2>
          {(stateData?.deliveries || []).length === 0 ? (
            <p className="text-xs text-slate-400">No simulated delivery orders yet.</p>
          ) : (
            stateData?.deliveries.map((d) => (
              <div key={d.id} className="rounded-xl border border-slate-800 bg-slate-900/60 p-3 space-y-1.5 text-xs">
                <div className="flex items-center justify-between">
                  <span className="font-semibold text-white inline-flex items-center gap-1.5">
                    <Truck className="w-3.5 h-3.5 text-cyan-400" />
                    {d.order_code}
                  </span>
                  <Badge variant={d.delivery_status === "delivered" ? "emerald" : d.approval_status === "approved" ? "blue" : "amber"}>
                    {d.delivery_status}
                  </Badge>
                </div>
                <div className="text-slate-400">Dest: {d.destination_name}</div>
              </div>
            ))
          )}
        </div>
      </div>

      {report && (
        <div className="glass-panel rounded-2xl p-5 space-y-3">
          <div className="flex items-center justify-between">
            <h2 className="font-display text-base font-bold text-white">Final Simulated Operational Report</h2>
            <Badge variant="purple">SIMULATED REPORT</Badge>
          </div>
          <pre className="rounded-xl bg-[#040812] border border-slate-800 p-4 text-xs font-mono text-cyan-200 overflow-auto max-h-80">
            {JSON.stringify(report, null, 2)}
          </pre>
        </div>
      )}
    </div>
  );
}
