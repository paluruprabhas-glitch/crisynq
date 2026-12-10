import React, { useEffect, useState } from "react";
import { AlertTriangle, Bot, Plus, Search } from "lucide-react";
import { Badge, severityVariant } from "../components/ui/Badge";
import { apiRequest } from "../services/api";
import type { EmergencyIncident } from "../types";

export function IncidentsPage() {
  const [incidents, setIncidents] = useState<EmergencyIncident[]>([]);
  const [search, setSearch] = useState("");
  const [showForm, setShowForm] = useState(false);
  const [runningId, setRunningId] = useState<string | null>(null);
  const [feedback, setFeedback] = useState<string>("");
  const [error, setError] = useState<string>("");

  const [form, setForm] = useState({
    title: "",
    disaster_type: "flood",
    location_name: "",
    latitude: "13.0827",
    longitude: "80.2707",
    description: "",
    affected_population: "1500",
    severity: "high",
    infrastructure_damage: "",
    road_disruption: "",
    required_supplies: "drinking_water, food_packets, medical_kits",
  });

  const loadIncidents = async () => {
    const data = await apiRequest<EmergencyIncident[]>("/api/incidents?include_simulated=false");
    setIncidents(data);
  };

  useEffect(() => {
    loadIncidents();
  }, []);

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    setError("");
    setFeedback("");
    try {
      await apiRequest("/api/incidents", {
        method: "POST",
        body: JSON.stringify({
          title: form.title,
          disaster_type: form.disaster_type,
          location_name: form.location_name,
          latitude: parseFloat(form.latitude),
          longitude: parseFloat(form.longitude),
          description: form.description,
          affected_population: parseInt(form.affected_population, 10) || 0,
          severity: form.severity,
          infrastructure_damage: form.infrastructure_damage,
          reported_road_disruptions: form.road_disruption
            ? [{ road: form.road_disruption, status: "restricted" }]
            : [],
          required_supplies: form.required_supplies
            .split(",")
            .map((s) => s.trim())
            .filter(Boolean),
        }),
      });
      setShowForm(false);
      setFeedback("Emergency incident created and stored in database.");
      await loadIncidents();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to create incident");
    }
  };

  const handleOrchestrate = async (incidentId: string) => {
    setRunningId(incidentId);
    setError("");
    setFeedback("");
    try {
      const res = await apiRequest<{ workflow_run_id: string }>(`/api/orchestrate/${incidentId}`, {
        method: "POST",
      });
      setFeedback(
        `6-Agent LangGraph Orchestration completed (Workflow ${res.workflow_run_id.slice(0, 8)}). Review proposals in Human Approvals & AI Agent Swarm.`
      );
      await loadIncidents();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Orchestration failed");
    } finally {
      setRunningId(null);
    }
  };

  const filtered = incidents.filter(
    (i) =>
      i.title.toLowerCase().includes(search.toLowerCase()) ||
      i.location_name.toLowerCase().includes(search.toLowerCase()) ||
      i.disaster_type.toLowerCase().includes(search.toLowerCase())
  );

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="font-display text-2xl font-bold text-white">Incident Management</h1>
          <p className="text-sm text-slate-400">Create disaster reports and launch the 6-agent emergency coordination swarm.</p>
        </div>
        <button
          onClick={() => setShowForm((s) => !s)}
          className="inline-flex items-center gap-2 rounded-xl bg-gradient-to-r from-blue-600 to-cyan-500 px-4 py-2.5 text-xs font-semibold text-white"
        >
          <Plus className="w-4 h-4" />
          Report Emergency Incident
        </button>
      </div>

      {feedback && <div className="rounded-xl border border-emerald-500/40 bg-emerald-500/10 p-3 text-xs text-emerald-300">{feedback}</div>}
      {error && <div className="rounded-xl border border-red-500/40 bg-red-500/10 p-3 text-xs text-red-300">{error}</div>}

      {showForm && (
        <form onSubmit={handleCreate} className="glass-panel rounded-2xl p-6 grid grid-cols-1 md:grid-cols-2 gap-4">
          <input
            required
            placeholder="Incident Title"
            value={form.title}
            onChange={(e) => setForm({ ...form, title: e.target.value })}
            className="rounded-xl bg-slate-900 border border-slate-700 px-3.5 py-2 text-sm text-white"
          />
          <select
            value={form.disaster_type}
            onChange={(e) => setForm({ ...form, disaster_type: e.target.value })}
            className="rounded-xl bg-slate-900 border border-slate-700 px-3.5 py-2 text-sm text-white"
          >
            <option value="flood">Flood</option>
            <option value="earthquake">Earthquake</option>
            <option value="cyclone">Cyclone</option>
            <option value="landslide">Landslide</option>
            <option value="fire">Fire</option>
            <option value="supply_chain_disruption">Supply Chain Disruption</option>
          </select>
          <input
            required
            placeholder="Location Name"
            value={form.location_name}
            onChange={(e) => setForm({ ...form, location_name: e.target.value })}
            className="rounded-xl bg-slate-900 border border-slate-700 px-3.5 py-2 text-sm text-white"
          />
          <div className="grid grid-cols-2 gap-2">
            <input
              required
              type="number"
              step="any"
              placeholder="Latitude"
              value={form.latitude}
              onChange={(e) => setForm({ ...form, latitude: e.target.value })}
              className="rounded-xl bg-slate-900 border border-slate-700 px-3 py-2 text-sm text-white"
            />
            <input
              required
              type="number"
              step="any"
              placeholder="Longitude"
              value={form.longitude}
              onChange={(e) => setForm({ ...form, longitude: e.target.value })}
              className="rounded-xl bg-slate-900 border border-slate-700 px-3 py-2 text-sm text-white"
            />
          </div>
          <input
            type="number"
            placeholder="Affected Population Estimate"
            value={form.affected_population}
            onChange={(e) => setForm({ ...form, affected_population: e.target.value })}
            className="rounded-xl bg-slate-900 border border-slate-700 px-3.5 py-2 text-sm text-white"
          />
          <select
            value={form.severity}
            onChange={(e) => setForm({ ...form, severity: e.target.value })}
            className="rounded-xl bg-slate-900 border border-slate-700 px-3.5 py-2 text-sm text-white"
          >
            <option value="low">Low</option>
            <option value="moderate">Moderate</option>
            <option value="high">High</option>
            <option value="critical">Critical</option>
          </select>
          <input
            placeholder="Infrastructure Damage Notes"
            value={form.infrastructure_damage}
            onChange={(e) => setForm({ ...form, infrastructure_damage: e.target.value })}
            className="rounded-xl bg-slate-900 border border-slate-700 px-3.5 py-2 text-sm text-white"
          />
          <input
            placeholder="Reported Road Disruption (e.g. River Bridge Closed)"
            value={form.road_disruption}
            onChange={(e) => setForm({ ...form, road_disruption: e.target.value })}
            className="rounded-xl bg-slate-900 border border-slate-700 px-3.5 py-2 text-sm text-white"
          />
          <textarea
            required
            rows={3}
            placeholder="Detailed Emergency Situation Description"
            value={form.description}
            onChange={(e) => setForm({ ...form, description: e.target.value })}
            className="md:col-span-2 rounded-xl bg-slate-900 border border-slate-700 px-3.5 py-2 text-sm text-white"
          />
          <div className="md:col-span-2 flex justify-end gap-3">
            <button type="button" onClick={() => setShowForm(false)} className="px-4 py-2 rounded-xl border border-slate-700 text-xs text-slate-300">
              Cancel
            </button>
            <button type="submit" className="px-5 py-2 rounded-xl bg-cyan-600 text-xs font-semibold text-white">
              Save Incident
            </button>
          </div>
        </form>
      )}

      <div className="relative max-w-md">
        <Search className="w-4 h-4 text-slate-400 absolute left-3.5 top-3" />
        <input
          placeholder="Search incidents by title, location, or type..."
          value={search}
          onChange={(e) => setSearch(e.target.value)}
          className="w-full rounded-xl bg-slate-900/80 border border-slate-700/80 pl-10 pr-4 py-2 text-sm text-white"
        />
      </div>

      <div className="space-y-4">
        {filtered.map((inc) => (
          <div key={inc.id} className="glass-panel rounded-2xl p-5 flex flex-col lg:flex-row lg:items-center justify-between gap-4">
            <div className="space-y-1.5">
              <div className="flex flex-wrap items-center gap-2">
                <AlertTriangle className="w-4 h-4 text-red-400" />
                <h3 className="font-display text-lg font-bold text-white">{inc.title}</h3>
                <Badge variant={severityVariant(inc.severity)}>{inc.severity.toUpperCase()}</Badge>
                <Badge variant="cyan">{inc.disaster_type.replace("_", " ")}</Badge>
                <Badge variant="blue">{inc.status}</Badge>
              </div>
              <p className="text-sm text-slate-300">{inc.description}</p>
              <div className="text-xs text-slate-400 flex flex-wrap gap-4 pt-1">
                <span>Location: {inc.location_name} ({inc.latitude.toFixed(4)}, {inc.longitude.toFixed(4)})</span>
                <span>Affected: {inc.affected_population.toLocaleString()}</span>
                {inc.reported_road_disruptions.length > 0 && (
                  <span className="text-amber-300">{inc.reported_road_disruptions.length} road disruption(s)</span>
                )}
              </div>
            </div>

            <button
              onClick={() => handleOrchestrate(inc.id)}
              disabled={runningId === inc.id}
              className="shrink-0 inline-flex items-center gap-2 rounded-xl bg-gradient-to-r from-blue-600 to-cyan-500 px-4 py-2.5 text-xs font-semibold text-white hover:brightness-110 disabled:opacity-50"
            >
              <Bot className={`w-4 h-4 ${runningId === inc.id ? "animate-spin" : ""}`} />
              {runningId === inc.id ? "Running 6-Agent Swarm..." : "Run 6-Agent AI Swarm"}
            </button>
          </div>
        ))}
      </div>
    </div>
  );
}
