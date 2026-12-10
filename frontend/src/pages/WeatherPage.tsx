import React, { useEffect, useState } from "react";
import { CloudRain, Thermometer, Wind } from "lucide-react";
import { Badge, severityVariant } from "../components/ui/Badge";
import { apiRequest } from "../services/api";
import type { WeatherObservation } from "../types";

export function WeatherPage() {
  const [observations, setObservations] = useState<WeatherObservation[]>([]);
  const [locName, setLocName] = useState("Chennai Adyar Coast");
  const [lat, setLat] = useState("13.0012");
  const [lng, setLng] = useState("80.2565");
  const [loading, setLoading] = useState(false);

  const loadWeather = async () => {
    const data = await apiRequest<WeatherObservation[]>("/api/weather?include_simulated=true");
    setObservations(data);
  };

  useEffect(() => {
    loadWeather();
  }, []);

  const handleFetch = async (e: React.FormEvent) => {
    e.preventDefault();
    setLoading(true);
    try {
      await apiRequest("/api/weather/fetch", {
        method: "POST",
        body: JSON.stringify({
          location_name: locName,
          latitude: parseFloat(lat),
          longitude: parseFloat(lng),
          force_simulated: false,
        }),
      });
      await loadWeather();
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="space-y-6">
      <div>
        <h1 className="font-display text-2xl font-bold text-white">Weather Monitoring Intelligence</h1>
        <p className="text-sm text-slate-400">
          Integrates Open-Meteo / OpenWeatherMap telemetry with clearly labelled demonstration fallbacks when offline.
        </p>
      </div>

      <form onSubmit={handleFetch} className="glass-panel rounded-2xl p-5 flex flex-wrap items-end gap-3">
        <div className="flex-1 min-w-[180px]">
          <label className="block text-xs text-slate-400 mb-1">Location Name</label>
          <input value={locName} onChange={(e) => setLocName(e.target.value)} className="w-full rounded-xl bg-slate-900 border border-slate-700 px-3 py-2 text-sm text-white" />
        </div>
        <div className="w-32">
          <label className="block text-xs text-slate-400 mb-1">Latitude</label>
          <input value={lat} onChange={(e) => setLat(e.target.value)} className="w-full rounded-xl bg-slate-900 border border-slate-700 px-3 py-2 text-sm text-white" />
        </div>
        <div className="w-32">
          <label className="block text-xs text-slate-400 mb-1">Longitude</label>
          <input value={lng} onChange={(e) => setLng(e.target.value)} className="w-full rounded-xl bg-slate-900 border border-slate-700 px-3 py-2 text-sm text-white" />
        </div>
        <button type="submit" disabled={loading} className="rounded-xl bg-gradient-to-r from-blue-600 to-cyan-500 px-5 py-2.5 text-xs font-semibold text-white">
          {loading ? "Querying API..." : "Fetch Live Weather"}
        </button>
      </form>

      <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-5">
        {observations.map((w) => (
          <div key={w.id} className="glass-panel rounded-2xl p-5 space-y-3">
            <div className="flex items-start justify-between gap-2">
              <div>
                <h3 className="font-display text-base font-bold text-white">{w.location_name}</h3>
                <p className="text-xs text-cyan-300">{w.condition}</p>
              </div>
              <div className="flex flex-col items-end gap-1">
                <Badge variant={severityVariant(w.risk_level)}>{w.risk_level.toUpperCase()} RISK</Badge>
                {w.is_simulated && <Badge variant="purple">Demo Adapter</Badge>}
              </div>
            </div>

            <div className="grid grid-cols-3 gap-2 pt-1 text-center">
              <div className="rounded-xl bg-slate-900/70 p-2.5">
                <Thermometer className="w-4 h-4 text-amber-400 mx-auto mb-1" />
                <div className="text-sm font-bold text-white">{w.temperature_c}°C</div>
                <div className="text-[10px] text-slate-400">Temp</div>
              </div>
              <div className="rounded-xl bg-slate-900/70 p-2.5">
                <CloudRain className="w-4 h-4 text-cyan-400 mx-auto mb-1" />
                <div className="text-sm font-bold text-white">{w.rainfall_mm} mm</div>
                <div className="text-[10px] text-slate-400">Rainfall</div>
              </div>
              <div className="rounded-xl bg-slate-900/70 p-2.5">
                <Wind className="w-4 h-4 text-blue-400 mx-auto mb-1" />
                <div className="text-sm font-bold text-white">{w.wind_speed_kmh} km/h</div>
                <div className="text-[10px] text-slate-400">Wind</div>
              </div>
            </div>

            {w.warnings.length > 0 && (
              <div className="text-xs text-amber-300 bg-amber-500/10 border border-amber-500/25 rounded-xl p-2.5">
                {w.warnings.join(" · ")}
              </div>
            )}

            <div className="text-[10px] text-slate-500 border-t border-slate-800 pt-2">
              Source: {w.data_source} · Observed: {new Date(w.observed_at).toLocaleString()}
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}
