import { useEffect, useState } from "react";
import { Download, ShieldCheck, UserCheck, Users } from "lucide-react";
import { Bar, BarChart, CartesianGrid, Legend, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { Badge } from "../components/ui/Badge";
import { AlertBanner } from "../components/ui/Feedback";
import { useAuth } from "../context/AuthContext";
import { apiRequest } from "../services/api";
import type { User } from "../types";

interface AnalyticsOverview {
  kpis: Record<string, number>;
  supply_by_category: Array<{ category: string; available: number; reserved: number; requested: number }>;
  agent_statistics: Array<{ agent: string; runs: number; avg_ms: number; avg_confidence_pct: number }>;
  generated_at: string;
}

export function AnalyticsPage() {
  const [data, setData] = useState<AnalyticsOverview | null>(null);
  const [includeSim, setIncludeSim] = useState(false);

  useEffect(() => {
    apiRequest<AnalyticsOverview>(`/api/analytics/overview?include_simulated=${includeSim}`).then(setData);
  }, [includeSim]);

  const exportReport = () => {
    if (!data) return;
    const blob = new Blob([JSON.stringify(data, null, 2)], { type: "application/json" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `crisynq-operational-report-${new Date().toISOString().slice(0, 10)}.json`;
    a.click();
    URL.revokeObjectURL(url);
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="font-display text-2xl font-bold text-white">Operational Analytics & Reporting</h1>
          <p className="text-sm text-slate-400">
            Measured metrics computed directly from verified database records (no invented performance figures).
          </p>
        </div>
        <div className="flex items-center gap-3">
          <label className="inline-flex items-center gap-2 text-xs text-slate-300 glass-panel px-3 py-2 rounded-xl cursor-pointer">
            <input type="checkbox" checked={includeSim} onChange={(e) => setIncludeSim(e.target.checked)} className="accent-cyan-400" />
            Include Simulated Data
          </label>
          <button
            onClick={exportReport}
            className="inline-flex items-center gap-1.5 rounded-xl bg-gradient-to-r from-blue-600 to-cyan-500 px-4 py-2 text-xs font-semibold text-white"
          >
            <Download className="w-4 h-4" />
            Export JSON Report
          </button>
        </div>
      </div>

      <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
        {Object.entries(data?.kpis || {}).map(([key, val]) => (
          <div key={key} className="glass-panel rounded-2xl p-4">
            <div className="text-[11px] uppercase tracking-wider text-slate-400">{key.replace(/_/g, " ")}</div>
            <div className="font-display text-2xl font-bold text-white mt-1.5">{val}</div>
          </div>
        ))}
      </div>

      <div className="glass-panel rounded-2xl p-5">
        <h2 className="font-display text-base font-semibold text-white mb-4">Inventory & Fulfillment Breakdown</h2>
        <div className="h-72">
          <ResponsiveContainer width="100%" height="100%">
            <BarChart data={data?.supply_by_category || []}>
              <CartesianGrid strokeDasharray="3 3" stroke="#1E293B" />
              <XAxis dataKey="category" tick={{ fill: "#94A3B8", fontSize: 11 }} />
              <YAxis tick={{ fill: "#94A3B8", fontSize: 11 }} />
              <Tooltip contentStyle={{ backgroundColor: "#0B1326", borderColor: "#1E3A5F" }} />
              <Legend />
              <Bar dataKey="available" fill="#22D3EE" radius={[4, 4, 0, 0]} />
              <Bar dataKey="reserved" fill="#3B82F6" radius={[4, 4, 0, 0]} />
              <Bar dataKey="requested" fill="#F59E0B" radius={[4, 4, 0, 0]} />
            </BarChart>
          </ResponsiveContainer>
        </div>
      </div>
    </div>
  );
}

export function AdminAuditPage() {
  const { user } = useAuth();
  const [logs, setLogs] = useState<Array<{ id: string; actor_role: string; action: string; entity_type: string; entity_id: string; details: Record<string, unknown>; created_at: string }>>([]);
  const [users, setUsers] = useState<User[]>([]);
  const [error, setError] = useState("");

  useEffect(() => {
    apiRequest<typeof logs>("/api/audit-logs")
      .then(setLogs)
      .catch((err) => setError(err instanceof Error ? err.message : "Failed to load audit logs"));
    if (user?.role === "super_admin") {
      apiRequest<User[]>("/api/auth/users")
        .then(setUsers)
        .catch((err) => setError(err instanceof Error ? err.message : "Failed to load users"));
    }
  }, [user]);

  return (
    <div className="space-y-6">
      <div>
        <h1 className="font-display text-2xl font-bold text-white">Security, Users & Audit Logs</h1>
        <p className="text-sm text-slate-400">Immutable operational audit history and RBAC user roster.</p>
      </div>
      <AlertBanner tone="error" message={error} />

      {users.length > 0 && (
        <div className="glass-panel rounded-2xl p-5">
          <h2 className="font-display text-base font-bold text-white flex items-center gap-2 mb-3">
            <Users className="w-4 h-4 text-cyan-400" />
            Platform Users ({users.length})
          </h2>
          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-3">
            {users.map((u) => (
              <div key={u.id} className="rounded-xl border border-slate-800 bg-slate-900/60 p-3 text-xs">
                <div className="flex items-center justify-between">
                  <span className="font-semibold text-white">{u.full_name}</span>
                  <Badge variant="cyan">{u.role}</Badge>
                </div>
                <div className="text-slate-400 mt-1">{u.email}</div>
              </div>
            ))}
          </div>
        </div>
      )}

      <div className="glass-panel rounded-2xl p-5">
        <h2 className="font-display text-base font-bold text-white flex items-center gap-2 mb-3">
          <ShieldCheck className="w-4 h-4 text-emerald-400" />
          Audit Log Trail ({logs.length})
        </h2>
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="border-b border-slate-800 text-slate-400">
              <tr>
                <th className="p-2.5">Timestamp</th>
                <th className="p-2.5">Actor Role</th>
                <th className="p-2.5">Action</th>
                <th className="p-2.5">Entity</th>
                <th className="p-2.5">Details</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/60">
              {logs.map((l) => (
                <tr key={l.id}>
                  <td className="p-2.5 font-mono text-slate-400">{new Date(l.created_at).toLocaleString()}</td>
                  <td className="p-2.5"><Badge variant="blue">{l.actor_role}</Badge></td>
                  <td className="p-2.5 text-white font-semibold">{l.action}</td>
                  <td className="p-2.5 text-slate-300">{l.entity_type}</td>
                  <td className="p-2.5 font-mono text-[11px] text-slate-400">{JSON.stringify(l.details)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}

export function ProfilePage() {
  const { user } = useAuth();
  if (!user) return null;
  return (
    <div className="max-w-xl glass-panel rounded-2xl p-6 space-y-4">
      <div className="flex items-center gap-3">
        <UserCheck className="w-6 h-6 text-cyan-400" />
        <div>
          <h1 className="font-display text-xl font-bold text-white">{user.full_name}</h1>
          <p className="text-xs text-slate-400">{user.email}</p>
        </div>
      </div>
      <div className="grid grid-cols-2 gap-3 text-xs pt-2">
        <div className="rounded-xl bg-slate-900/70 p-3">
          <div className="text-slate-400">Assigned Role</div>
          <div className="text-cyan-300 font-semibold mt-1">{user.role_display_name}</div>
        </div>
        <div className="rounded-xl bg-slate-900/70 p-3">
          <div className="text-slate-400">Organization</div>
          <div className="text-white font-semibold mt-1">{user.organization}</div>
        </div>
      </div>
    </div>
  );
}
