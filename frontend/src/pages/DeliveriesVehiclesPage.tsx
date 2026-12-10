import { useEffect, useState } from "react";
import { ShieldCheck, Truck } from "lucide-react";
import { Badge } from "../components/ui/Badge";
import { apiRequest } from "../services/api";
import type { DeliveryOrder, Vehicle } from "../types";

export function DeliveriesVehiclesPage() {
  const [deliveries, setDeliveries] = useState<DeliveryOrder[]>([]);
  const [vehicles, setVehicles] = useState<Vehicle[]>([]);
  const [includeSim, setIncludeSim] = useState(true);
  const [msg, setMsg] = useState("");
  const [error, setError] = useState("");

  const loadData = async () => {
    const q = `include_simulated=${includeSim}`;
    const [d, v] = await Promise.all([
      apiRequest<DeliveryOrder[]>(`/api/deliveries?${q}`),
      apiRequest<Vehicle[]>(`/api/vehicles?${q}`),
    ]);
    setDeliveries(d);
    setVehicles(v);
  };

  useEffect(() => {
    loadData();
  }, [includeSim]);

  const updateStatus = async (orderId: string, delivery_status: string) => {
    setMsg("");
    setError("");
    try {
      await apiRequest(`/api/deliveries/${orderId}/status`, {
        method: "PATCH",
        body: JSON.stringify({
          delivery_status,
          status_note: `Operator updated status to ${delivery_status}`,
        }),
      });
      setMsg(`Delivery status updated to ${delivery_status}.`);
      await loadData();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Status update rejected");
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="font-display text-2xl font-bold text-white">Fleet & Delivery Coordination</h1>
          <p className="text-sm text-slate-400">
            Track relief vehicle capacities and delivery lifecycles. Unapproved orders are strictly locked against dispatch.
          </p>
        </div>
        <label className="inline-flex items-center gap-2 text-xs text-slate-300 glass-panel px-3 py-2 rounded-xl cursor-pointer">
          <input type="checkbox" checked={includeSim} onChange={(e) => setIncludeSim(e.target.checked)} className="accent-cyan-400" />
          Include Simulated Fleet & Orders
        </label>
      </div>

      {msg && <div className="rounded-xl border border-emerald-500/40 bg-emerald-500/10 p-3 text-xs text-emerald-300">{msg}</div>}
      {error && <div className="rounded-xl border border-red-500/40 bg-red-500/10 p-3 text-xs text-red-300">{error}</div>}

      {/* Delivery Orders */}
      <div className="glass-panel rounded-2xl p-5 space-y-4">
        <h2 className="font-display text-base font-bold text-white flex items-center gap-2">
          <ShieldCheck className="w-5 h-5 text-cyan-400" />
          Delivery Orders ({deliveries.length})
        </h2>
        {deliveries.length === 0 ? (
          <p className="text-xs text-slate-400">No delivery orders generated yet.</p>
        ) : (
          <div className="space-y-3">
            {deliveries.map((d) => (
              <div key={d.id} className="rounded-xl border border-slate-800 bg-slate-900/60 p-4 flex flex-col lg:flex-row lg:items-center justify-between gap-4">
                <div className="space-y-1">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="font-mono text-sm font-bold text-white">{d.order_code}</span>
                    <Badge variant={d.approval_status === "approved" ? "emerald" : "amber"}>
                      Approval: {d.approval_status}
                    </Badge>
                    <Badge variant="cyan">Delivery: {d.delivery_status}</Badge>
                    {d.is_simulated && <Badge variant="purple">SIMULATED</Badge>}
                  </div>
                  <div className="text-xs text-slate-300">
                    From <span className="text-white font-medium">{d.warehouse_name}</span> →{" "}
                    <span className="text-white font-medium">{d.destination_name}</span> · Vehicle:{" "}
                    <span className="font-mono text-cyan-300">{d.vehicle_code}</span> · {d.estimated_distance_km} km (~{d.estimated_duration_min} min)
                  </div>
                  <div className="text-[11px] text-slate-400">
                    Cargo: {d.supplies.map((s) => `${s.quantity}x ${s.item_name}`).join(", ")}
                  </div>
                  {d.latest_tracking && (
                    <div className="text-[11px] text-emerald-300">
                      [{d.latest_tracking.is_simulated_gps ? "SIMULATED GPS" : "GPS"}] {d.latest_tracking.progress_percent}% — {d.latest_tracking.status_note}
                    </div>
                  )}
                </div>

                <div className="flex flex-wrap gap-2 shrink-0">
                  {["preparing", "dispatched", "in_transit", "delivered", "delayed"].map((st) => (
                    <button
                      key={st}
                      onClick={() => updateStatus(d.id, st)}
                      className="rounded-lg border border-slate-700 bg-slate-800/80 hover:border-cyan-400/50 px-2.5 py-1.5 text-[11px] text-slate-200 capitalize"
                    >
                      {st.replace("_", " ")}
                    </button>
                  ))}
                </div>
              </div>
            ))}
          </div>
        )}
      </div>

      {/* Fleet Vehicles */}
      <div>
        <h2 className="font-display text-lg font-bold text-white mb-3 flex items-center gap-2">
          <Truck className="w-5 h-5 text-cyan-400" />
          Relief Fleet ({vehicles.length})
        </h2>
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-4">
          {vehicles.map((v) => (
            <div key={v.id} className="glass-panel rounded-2xl p-4 space-y-2">
              <div className="flex items-center justify-between">
                <span className="font-mono text-sm font-bold text-white">{v.vehicle_code}</span>
                <Badge variant={v.status === "idle" ? "emerald" : "blue"}>{v.status}</Badge>
              </div>
              <div className="text-xs text-slate-300">{v.vehicle_type}</div>
              <div className="text-xs text-slate-400">
                Capacity: <span className="text-cyan-300 font-mono">{v.capacity_units} units</span>
              </div>
              <div className="text-[11px] text-slate-400">Location: {v.current_location_name}</div>
              <div className="flex gap-1.5 pt-1">
                {v.gps_is_simulated && <Badge variant="purple">Simulated GPS</Badge>}
                {v.is_simulated && <Badge variant="amber">Sim Scenario</Badge>}
              </div>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}
