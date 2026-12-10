import React, { useEffect, useState } from "react";
import { Activity, Plus } from "lucide-react";
import { Badge, severityVariant } from "../components/ui/Badge";
import { apiRequest } from "../services/api";
import type { EmergencyIncident, SupplyRequest } from "../types";

export function RequestsPage() {
  const [requests, setRequests] = useState<SupplyRequest[]>([]);
  const [incidents, setIncidents] = useState<EmergencyIncident[]>([]);
  const [form, setForm] = useState({
    incident_id: "",
    location_name: "Zone East Relief Camp",
    latitude: "13.0250",
    longitude: "80.2450",
    supply_category: "drinking_water",
    required_quantity: "400",
    urgency: "high",
    people_affected: "1200",
  });
  const [msg, setMsg] = useState("");
  const [error, setError] = useState("");

  const loadAll = async () => {
    const [reqs, incs] = await Promise.all([
      apiRequest<SupplyRequest[]>("/api/requests?include_simulated=true"),
      apiRequest<EmergencyIncident[]>("/api/incidents?include_simulated=false"),
    ]);
    setRequests(reqs);
    setIncidents(incs);
    if (incs.length > 0 && !form.incident_id) {
      setForm((prev) => ({ ...prev, incident_id: incs[0].id }));
    }
  };

  useEffect(() => {
    loadAll();
  }, []);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setMsg("");
    setError("");
    try {
      const res = await apiRequest<{ priority_score: number }>("/api/requests", {
        method: "POST",
        body: JSON.stringify({
          ...form,
          latitude: parseFloat(form.latitude),
          longitude: parseFloat(form.longitude),
          required_quantity: parseInt(form.required_quantity, 10),
          people_affected: parseInt(form.people_affected, 10),
        }),
      });
      setMsg(`Supply request submitted and ranked with priority ${res.priority_score}/100.`);
      await loadAll();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to submit request");
    }
  };

  return (
    <div className="space-y-6">
      <div>
        <h1 className="font-display text-2xl font-bold text-white">Emergency Supply Requests</h1>
        <p className="text-sm text-slate-400">
          Field responders submit essential supply demands with transparent priority scoring and allocation tracking.
        </p>
      </div>

      {msg && <div className="rounded-xl border border-emerald-500/40 bg-emerald-500/10 p-3 text-xs text-emerald-300">{msg}</div>}
      {error && <div className="rounded-xl border border-red-500/40 bg-red-500/10 p-3 text-xs text-red-300">{error}</div>}

      <form onSubmit={handleSubmit} className="glass-panel rounded-2xl p-5 grid grid-cols-1 md:grid-cols-4 gap-3 items-end">
        <div>
          <label className="block text-xs text-slate-400 mb-1">Incident</label>
          <select
            value={form.incident_id}
            onChange={(e) => setForm({ ...form, incident_id: e.target.value })}
            className="w-full rounded-xl bg-slate-900 border border-slate-700 px-3 py-2 text-xs text-white"
          >
            {incidents.map((i) => (
              <option key={i.id} value={i.id}>{i.title}</option>
            ))}
          </select>
        </div>
        <div>
          <label className="block text-xs text-slate-400 mb-1">Location</label>
          <input
            value={form.location_name}
            onChange={(e) => setForm({ ...form, location_name: e.target.value })}
            className="w-full rounded-xl bg-slate-900 border border-slate-700 px-3 py-2 text-xs text-white"
          />
        </div>
        <div>
          <label className="block text-xs text-slate-400 mb-1">Supply Category</label>
          <select
            value={form.supply_category}
            onChange={(e) => setForm({ ...form, supply_category: e.target.value })}
            className="w-full rounded-xl bg-slate-900 border border-slate-700 px-3 py-2 text-xs text-white"
          >
            <option value="drinking_water">Drinking Water</option>
            <option value="food_packets">Food Packets</option>
            <option value="medical_kits">Medical Kits</option>
            <option value="first_aid">First Aid</option>
            <option value="blankets">Blankets</option>
            <option value="shelter_materials">Shelter Materials</option>
            <option value="hygiene_kits">Hygiene Kits</option>
          </select>
        </div>
        <div>
          <label className="block text-xs text-slate-400 mb-1">Required Quantity</label>
          <input
            type="number"
            min={1}
            value={form.required_quantity}
            onChange={(e) => setForm({ ...form, required_quantity: e.target.value })}
            className="w-full rounded-xl bg-slate-900 border border-slate-700 px-3 py-2 text-xs text-white"
          />
        </div>
        <div>
          <label className="block text-xs text-slate-400 mb-1">Urgency</label>
          <select
            value={form.urgency}
            onChange={(e) => setForm({ ...form, urgency: e.target.value })}
            className="w-full rounded-xl bg-slate-900 border border-slate-700 px-3 py-2 text-xs text-white"
          >
            <option value="low">Low</option>
            <option value="medium">Medium</option>
            <option value="high">High</option>
            <option value="critical">Critical</option>
          </select>
        </div>
        <div>
          <label className="block text-xs text-slate-400 mb-1">People Affected</label>
          <input
            type="number"
            min={0}
            value={form.people_affected}
            onChange={(e) => setForm({ ...form, people_affected: e.target.value })}
            className="w-full rounded-xl bg-slate-900 border border-slate-700 px-3 py-2 text-xs text-white"
          />
        </div>
        <div className="md:col-span-2 flex justify-end">
          <button type="submit" className="inline-flex items-center gap-1.5 rounded-xl bg-gradient-to-r from-blue-600 to-cyan-500 px-5 py-2.5 text-xs font-semibold text-white">
            <Plus className="w-4 h-4" />
            Submit Priority Request
          </button>
        </div>
      </form>

      <div className="space-y-3">
        {requests.map((r) => (
          <div key={r.id} className="glass-panel rounded-2xl p-4 flex flex-col md:flex-row md:items-center justify-between gap-3">
            <div>
              <div className="flex flex-wrap items-center gap-2">
                <Activity className="w-4 h-4 text-cyan-400" />
                <span className="font-semibold text-sm text-white">{r.location_name}</span>
                <Badge variant="blue">{r.supply_category}</Badge>
                <Badge variant={severityVariant(r.urgency)}>{r.urgency}</Badge>
                <Badge variant="cyan">{r.status}</Badge>
                {r.is_simulated && <Badge variant="purple">SIM</Badge>}
              </div>
              <p className="text-xs text-slate-400 mt-1">{r.priority_rationale}</p>
            </div>
            <div className="text-right font-mono text-xs shrink-0">
              <div className="text-white font-bold">
                Allocated: {r.allocated_quantity} / {r.required_quantity}
              </div>
              <div className="text-cyan-300">Priority: {r.priority_score}/100</div>
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}
