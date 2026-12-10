import { useEffect, useState } from "react";
import { CheckCircle2, ShieldAlert, XCircle } from "lucide-react";
import { Badge } from "../components/ui/Badge";
import { apiRequest } from "../services/api";
import type { ApprovalRequest } from "../types";

export function ApprovalsPage() {
  const [approvals, setApprovals] = useState<ApprovalRequest[]>([]);
  const [comments, setComments] = useState<Record<string, string>>({});
  const [feedback, setFeedback] = useState("");
  const [error, setError] = useState("");
  const [includeSim, setIncludeSim] = useState(true);

  const loadApprovals = async () => {
    const data = await apiRequest<ApprovalRequest[]>(`/api/approvals?include_simulated=${includeSim}`);
    setApprovals(data);
  };

  useEffect(() => {
    loadApprovals();
  }, [includeSim]);

  const handleDecision = async (id: string, decision: "approved" | "rejected") => {
    setFeedback("");
    setError("");
    try {
      await apiRequest(`/api/approvals/${id}/decide`, {
        method: "POST",
        body: JSON.stringify({ decision, comments: comments[id] || "" }),
      });
      setFeedback(`Approval ${decision.toUpperCase()} recorded. Inventory reservation / order state updated transactionally.`);
      await loadApprovals();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to record decision");
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="font-display text-2xl font-bold text-white">Human-in-the-Loop Approval Gate</h1>
          <p className="text-sm text-slate-400">
            AI agents propose allocations and delivery schedules, but vehicle dispatch and inventory commitments require authorised human approval.
          </p>
        </div>
        <label className="inline-flex items-center gap-2 text-xs text-slate-300 glass-panel px-3 py-2 rounded-xl cursor-pointer">
          <input type="checkbox" checked={includeSim} onChange={(e) => setIncludeSim(e.target.checked)} className="accent-cyan-400" />
          Show Simulated Approvals
        </label>
      </div>

      <div className="rounded-xl border border-cyan-500/30 bg-cyan-500/10 px-4 py-2.5 flex items-center gap-3 text-xs text-cyan-200">
        <ShieldAlert className="w-4 h-4 shrink-0 text-cyan-400" />
        Autonomous vehicle dispatch is disabled by policy. Approving a dispatch order executes a transactional database inventory reservation.
      </div>

      {feedback && <div className="rounded-xl border border-emerald-500/40 bg-emerald-500/10 p-3 text-xs text-emerald-300">{feedback}</div>}
      {error && <div className="rounded-xl border border-red-500/40 bg-red-500/10 p-3 text-xs text-red-300">{error}</div>}

      <div className="space-y-4">
        {approvals.length === 0 ? (
          <div className="glass-panel rounded-2xl p-8 text-center text-sm text-slate-400">
            No approval requests queued. Trigger the 6-Agent Swarm on an incident to generate relief proposals.
          </div>
        ) : (
          approvals.map((ap) => (
            <div key={ap.id} className="glass-panel rounded-2xl p-5 space-y-3">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex items-center gap-2">
                  <h3 className="font-display text-base font-bold text-white">{ap.title}</h3>
                  {ap.is_simulated && <Badge variant="purple">SIMULATED</Badge>}
                </div>
                <div className="flex items-center gap-2">
                  <Badge variant="blue">{ap.action_type}</Badge>
                  <Badge variant={ap.status === "approved" ? "emerald" : ap.status === "rejected" ? "red" : "amber"}>
                    {ap.status.toUpperCase()}
                  </Badge>
                </div>
              </div>

              <p className="text-sm text-slate-300">{ap.summary}</p>

              <pre className="rounded-xl bg-[#040812] border border-slate-800 p-3 text-[11px] font-mono text-slate-300 overflow-auto max-h-40">
                {JSON.stringify(ap.ai_recommendation, null, 2)}
              </pre>

              {ap.status === "pending" ? (
                <div className="flex flex-col sm:flex-row gap-3 pt-2">
                  <input
                    placeholder="Coordinator review comments (optional)..."
                    value={comments[ap.id] || ""}
                    onChange={(e) => setComments({ ...comments, [ap.id]: e.target.value })}
                    className="flex-1 rounded-xl bg-slate-900 border border-slate-700 px-3.5 py-2 text-xs text-white"
                  />
                  <button
                    onClick={() => handleDecision(ap.id, "approved")}
                    className="inline-flex items-center justify-center gap-1.5 rounded-xl bg-emerald-600 hover:bg-emerald-500 px-4 py-2 text-xs font-semibold text-white"
                  >
                    <CheckCircle2 className="w-4 h-4" />
                    Approve & Reserve Stock
                  </button>
                  <button
                    onClick={() => handleDecision(ap.id, "rejected")}
                    className="inline-flex items-center justify-center gap-1.5 rounded-xl bg-red-600/80 hover:bg-red-500 px-4 py-2 text-xs font-semibold text-white"
                  >
                    <XCircle className="w-4 h-4" />
                    Reject
                  </button>
                </div>
              ) : (
                <div className="text-xs text-slate-400 pt-1">
                  Decided at: {ap.decided_at || "N/A"} · Comments: {ap.decision_comments || "None"}
                </div>
              )}
            </div>
          ))
        )}
      </div>
    </div>
  );
}
