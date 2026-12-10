import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import {
  Activity,
  AlertTriangle,
  ArrowUpRight,
  Bot,
  CheckCircle2,
  Package,
  RefreshCw,
  Truck,
  Warehouse,
} from "lucide-react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { Badge, severityVariant } from "../components/ui/Badge";
import { apiRequest } from "../services/api";
import type { AgentRun, ApprovalRequest, EmergencyIncident } from "../types";

interface AnalyticsData {
  kpis: Record<string, number>;
  supply_by_category: Array<{ category: string; available: number; reserved: number; requested: number }>;
  agent_statistics: Array<{ agent: string; runs: number; avg_ms: number; avg_confidence_pct: number }>;
}

export function DashboardPage() {
  const [analytics, setAnalytics] = useState<AnalyticsData | null>(null);
  const [incidents, setIncidents] = useState<EmergencyIncident[]>([]);
  const [approvals, setApprovals] = useState<ApprovalRequest[]>([]);
  const [runs, setRuns] = useState<AgentRun[]>([]);
  const [loading, setLoading] = useState(true);

  const loadAll = async () => {
    setLoading(true);
    try {
      const [a, inc, app, r] = await Promise.all([
        apiRequest<AnalyticsData>("/api/analytics/overview?include_simulated=false"),
        apiRequest<EmergencyIncident[]>("/api/incidents?include_simulated=false"),
        apiRequest<ApprovalRequest[]>("/api/approvals?status_filter=pending&include_simulated=false"),
        apiRequest<AgentRun[]>("/api/agents/runs?include_simulated=false"),
      ]);
      setAnalytics(a);
      setIncidents(inc);
      setApprovals(app);
      setRuns(r);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadAll();
  }, []);

  const k = analytics?.kpis || {};
  const cards = [
    { label: "Active Emergencies", value: k.active_incidents ?? 0, icon: AlertTriangle, tone: "text-red-400" },
    { label: "Supply Requests", value: k.total_supply_requests ?? 0, icon: Activity, tone: "text-amber-400" },
    { label: "Operational Warehouses", value: k.total_warehouses ?? 0, icon: Warehouse, tone: "text-cyan-400" },
    { label: "Fleet Vehicles", value: k.total_vehicles ?? 0, icon: Truck, tone: "text-blue-400" },
    { label: "Pending Approvals", value: k.pending_approvals ?? 0, icon: CheckCircle2, tone: "text-amber-300" },
    { label: "Completed Deliveries", value: k.completed_deliveries ?? 0, icon: Package, tone: "text-emerald-400" },
    { label: "Low-Stock Alerts", value: k.low_stock_warnings ?? 0, icon: AlertTriangle, tone: "text-red-300" },
    { label: "Agent Executions", value: k.agent_executions ?? 0, icon: Bot, tone: "text-cyan-300" },
  ];

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="font-display text-2xl sm:text-3xl font-bold text-white">Emergency Command Dashboard</h1>
          <p className="text-sm text-slate-400">Live operational status across incidents, inventory, fleet, and the 6-agent AI swarm.</p>
        </div>
        <div className="flex items-center gap-3">
          <button
            onClick={loadAll}
            className="inline-flex items-center gap-1.5 rounded-xl border border-slate-700 bg-slate-900/70 px-3.5 py-2 text-xs font-medium text-slate-200 hover:border-cyan-400/40"
          >
            <RefreshCw className={`w-3.5 h-3.5 ${loading ? "animate-spin" : ""}`} />
            Refresh
          </button>
          <Link
            to="/incidents"
            className="inline-flex items-center gap-1.5 rounded-xl bg-gradient-to-r from-blue-600 to-cyan-500 px-4 py-2 text-xs font-semibold text-white"
          >
            New Incident
            <ArrowUpRight className="w-3.5 h-3.5" />
          </Link>
        </div>
      </div>

      {/* KPI Grid */}
      <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
        {cards.map((c) => {
          const Icon = c.icon;
          return (
            <div key={c.label} className="glass-panel rounded-2xl p-4">
              <div className="flex items-center justify-between">
                <span className="text-xs text-slate-400">{c.label}</span>
                <Icon className={`w-4 h-4 ${c.tone}`} />
              </div>
              <div className="font-display text-2xl font-bold text-white mt-2">{c.value}</div>
            </div>
          );
        })}
      </div>

      {/* Charts */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <div className="glass-panel rounded-2xl p-5">
          <h2 className="font-display text-base font-semibold text-white mb-4">Regional Supply Inventory vs. Demand</h2>
          <div className="h-64">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={analytics?.supply_by_category || []}>
                <CartesianGrid strokeDasharray="3 3" stroke="#1E293B" />
                <XAxis dataKey="category" tick={{ fill: "#94A3B8", fontSize: 11 }} />
                <YAxis tick={{ fill: "#94A3B8", fontSize: 11 }} />
                <Tooltip contentStyle={{ backgroundColor: "#0B1326", borderColor: "#1E3A5F", color: "#F8FAFC" }} />
                <Legend />
                <Bar dataKey="available" name="Available" fill="#22D3EE" radius={[4, 4, 0, 0]} />
                <Bar dataKey="reserved" name="Reserved" fill="#2563EB" radius={[4, 4, 0, 0]} />
                <Bar dataKey="requested" name="Requested" fill="#F59E0B" radius={[4, 4, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="glass-panel rounded-2xl p-5">
          <h2 className="font-display text-base font-semibold text-white mb-4">AI Agent Execution Latency & Confidence</h2>
          <div className="h-64">
            {(analytics?.agent_statistics?.length || 0) === 0 ? (
              <div className="h-full flex flex-col items-center justify-center text-center text-xs text-slate-400">
                <Bot className="w-8 h-8 text-cyan-400/60 mb-2" />
                No live agent runs yet. Open Incidents or Flood Simulation to run the 6-agent swarm.
              </div>
            ) : (
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={analytics?.agent_statistics || []}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#1E293B" />
                  <XAxis dataKey="agent" tick={{ fill: "#94A3B8", fontSize: 10 }} />
                  <YAxis tick={{ fill: "#94A3B8", fontSize: 11 }} />
                  <Tooltip contentStyle={{ backgroundColor: "#0B1326", borderColor: "#1E3A5F", color: "#F8FAFC" }} />
                  <Legend />
                  <Bar dataKey="avg_ms" name="Avg Latency (ms)" fill="#3B82F6" radius={[4, 4, 0, 0]} />
                  <Bar dataKey="avg_confidence_pct" name="Confidence (%)" fill="#10B981" radius={[4, 4, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            )}
          </div>
        </div>
      </div>

      {/* Active Incidents & Pending Approvals */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <div className="glass-panel rounded-2xl p-5">
          <div className="flex items-center justify-between mb-4">
            <h2 className="font-display text-base font-semibold text-white">Active Incidents</h2>
            <Link to="/incidents" className="text-xs text-cyan-400 hover:underline">Manage All</Link>
          </div>
          <div className="space-y-3">
            {incidents.slice(0, 5).map((inc) => (
              <div key={inc.id} className="rounded-xl border border-slate-800 bg-slate-900/60 p-3.5 flex items-center justify-between gap-3">
                <div>
                  <div className="text-sm font-semibold text-white">{inc.title}</div>
                  <div className="text-xs text-slate-400 mt-0.5">
                    {inc.location_name} · {inc.affected_population.toLocaleString()} affected
                  </div>
                </div>
                <div className="flex items-center gap-2">
                  <Badge variant={severityVariant(inc.severity)}>{inc.severity}</Badge>
                  <Badge variant="cyan">{inc.status}</Badge>
                </div>
              </div>
            ))}
            {incidents.length === 0 && <p className="text-xs text-slate-400">No active incidents.</p>}
          </div>
        </div>

        <div className="glass-panel rounded-2xl p-5">
          <div className="flex items-center justify-between mb-4">
            <h2 className="font-display text-base font-semibold text-white">Pending Human Approvals & Recent Agent Activity</h2>
            <Link to="/approvals" className="text-xs text-cyan-400 hover:underline">Approval Queue</Link>
          </div>
          <div className="space-y-2.5">
            {approvals.slice(0, 3).map((ap) => (
              <div key={ap.id} className="rounded-xl border border-amber-500/30 bg-amber-500/5 p-3">
                <div className="flex items-center justify-between gap-2">
                  <span className="text-xs font-semibold text-amber-200">{ap.title}</span>
                  <Badge variant="amber">Pending</Badge>
                </div>
                <p className="text-[11px] text-slate-400 mt-1 line-clamp-2">{ap.summary}</p>
              </div>
            ))}
            {runs.slice(0, 4).map((run) => (
              <div key={run.id} className="rounded-xl border border-slate-800/80 bg-slate-900/50 px-3 py-2 flex items-center justify-between text-xs">
                <span className="text-slate-200 font-medium">{run.agent_name}</span>
                <span className="font-mono text-cyan-300">{run.execution_time_ms} ms · {(run.confidence * 100).toFixed(0)}%</span>
              </div>
            ))}
            {approvals.length === 0 && runs.length === 0 && (
              <p className="text-xs text-slate-400">Trigger AI Swarm Orchestration on an incident to view live plans.</p>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}
