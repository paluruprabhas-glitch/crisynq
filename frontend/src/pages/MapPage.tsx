import { useEffect, useRef, useState } from "react";
import maplibregl from "maplibre-gl";
import { AlertTriangle, Layers, Navigation } from "lucide-react";
import { Badge } from "../components/ui/Badge";
import { AlertBanner } from "../components/ui/Feedback";
import { apiRequest } from "../services/api";
import type { EmergencyIncident, RouteOption, Supplier, Vehicle, Warehouse } from "../types";

function escapeHtml(raw: string): string {
  return raw
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

export function MapPage() {
  const mapContainer = useRef<HTMLDivElement>(null);
  const mapRef = useRef<maplibregl.Map | null>(null);
  const [includeSimulated, setIncludeSimulated] = useState(true);
  const [incidents, setIncidents] = useState<EmergencyIncident[]>([]);
  const [warehouses, setWarehouses] = useState<Warehouse[]>([]);
  const [suppliers, setSuppliers] = useState<Supplier[]>([]);
  const [vehicles, setVehicles] = useState<Vehicle[]>([]);
  const [routes, setRoutes] = useState<RouteOption[]>([]);
  const [selectedInfo, setSelectedInfo] = useState<string>("Select a route or layer to inspect geographic telemetry.");

  const loadMapData = async () => {
    const q = `include_simulated=${includeSimulated}`;
    const [inc, wh, sup, veh, rts] = await Promise.all([
      apiRequest<EmergencyIncident[]>(`/api/incidents?${q}`),
      apiRequest<Warehouse[]>(`/api/warehouses?${q}`),
      apiRequest<Supplier[]>(`/api/suppliers?${q}`),
      apiRequest<Vehicle[]>(`/api/vehicles?${q}`),
      apiRequest<RouteOption[]>(`/api/routes?${q}`),
    ]);
    setIncidents(inc);
    setWarehouses(wh);
    setSuppliers(sup);
    setVehicles(veh);
    setRoutes(rts);
  };

  useEffect(() => {
    loadMapData();
  }, [includeSimulated]);

  useEffect(() => {
    if (!mapContainer.current) return;
    if (mapRef.current) {
      mapRef.current.remove();
      mapRef.current = null;
    }

    const styleUrl =
      import.meta.env.VITE_MAP_TILE_URL || "https://basemaps.cartocdn.com/gl/dark-matter-gl-style/style.json";

    const map = new maplibregl.Map({
      container: mapContainer.current,
      style: styleUrl,
      center: [80.22, 13.04],
      zoom: 10.2,
    });
    map.addControl(new maplibregl.NavigationControl(), "top-right");
    mapRef.current = map;

    map.on("load", () => {
      // Draw candidate route GeoJSON corridors
      routes.forEach((rt, idx) => {
        if (!rt.geometry_geojson?.coordinates) return;
        const srcId = `route-${idx}`;
        map.addSource(srcId, {
          type: "geojson",
          data: {
            type: "Feature",
            properties: { label: rt.route_label },
            geometry: rt.geometry_geojson as GeoJSON.LineString,
          },
        });
        map.addLayer({
          id: srcId,
          type: "line",
          source: srcId,
          paint: {
            "line-color": rt.reported_restrictions.length > 0 ? "#F59E0B" : rt.is_recommended ? "#22D3EE" : "#3B82F6",
            "line-width": rt.is_recommended ? 4.5 : 2.5,
            "line-dasharray": rt.reported_restrictions.length > 0 ? [2, 2] : [1],
            "line-opacity": 0.9,
          },
        });
      });

      // Add markers for incidents & affected locations
      incidents.forEach((inc) => {
        const el = document.createElement("div");
        el.className = "w-5 h-5 rounded-full bg-red-500 border-2 border-white shadow-[0_0_15px_#EF4444] cursor-pointer";
        new maplibregl.Marker({ element: el })
          .setLngLat([inc.longitude, inc.latitude])
          .setPopup(
            new maplibregl.Popup({ offset: 15 }).setHTML(
              `<div style="color:#0f172a;font-size:12px;"><strong>${escapeHtml(inc.title)}</strong><br/>Severity: ${escapeHtml(inc.severity)}<br/>Hazard: Reported Incident</div>`
            )
          )
          .addTo(map);

        inc.affected_locations.forEach((loc) => {
          const zEl = document.createElement("div");
          const color =
            loc.hazard_classification === "confirmed_hazard"
              ? "bg-red-500"
              : loc.hazard_classification === "reported_hazard"
              ? "bg-amber-400"
              : "bg-yellow-300";
          zEl.className = `w-3.5 h-3.5 rounded-full ${color} border border-slate-900 cursor-pointer`;
          new maplibregl.Marker({ element: zEl })
            .setLngLat([loc.longitude, loc.latitude])
            .setPopup(
              new maplibregl.Popup({ offset: 12 }).setHTML(
                `<div style="color:#0f172a;font-size:12px;"><strong>${escapeHtml(loc.name)}</strong><br/>Classification: ${escapeHtml(loc.hazard_classification)}<br/>Pop: ${loc.affected_population}</div>`
              )
            )
            .addTo(map);
        });
      });

      // Warehouses
      warehouses.forEach((wh) => {
        const el = document.createElement("div");
        el.className = "w-4 h-4 rounded bg-cyan-400 border-2 border-slate-950 shadow-[0_0_10px_#22D3EE] cursor-pointer";
        new maplibregl.Marker({ element: el })
          .setLngLat([wh.longitude, wh.latitude])
          .setPopup(
            new maplibregl.Popup({ offset: 12 }).setHTML(
              `<div style="color:#0f172a;font-size:12px;"><strong>${escapeHtml(wh.name)}</strong><br/>Code: ${escapeHtml(wh.code)}</div>`
            )
          )
          .addTo(map);
      });

      // Suppliers
      suppliers.forEach((sup) => {
        const el = document.createElement("div");
        el.className = "w-3.5 h-3.5 rotate-45 bg-purple-400 border border-white cursor-pointer";
        new maplibregl.Marker({ element: el })
          .setLngLat([sup.longitude, sup.latitude])
          .setPopup(
            new maplibregl.Popup({ offset: 12 }).setHTML(
              `<div style="color:#0f172a;font-size:12px;"><strong>${escapeHtml(sup.name)}</strong><br/>Supplier (${escapeHtml(sup.availability_status)})</div>`
            )
          )
          .addTo(map);
      });

      // Vehicles (with Simulated GPS notice)
      vehicles.forEach((veh) => {
        const el = document.createElement("div");
        el.className = "w-3.5 h-3.5 rounded-full bg-emerald-400 border-2 border-slate-950 cursor-pointer";
        new maplibregl.Marker({ element: el })
          .setLngLat([veh.longitude, veh.latitude])
          .setPopup(
            new maplibregl.Popup({ offset: 12 }).setHTML(
              `<div style="color:#0f172a;font-size:12px;"><strong>${escapeHtml(veh.vehicle_code)}</strong> (${escapeHtml(veh.status)})<br/>${
                veh.gps_is_simulated ? "<em>[SIMULATED GPS FEED]</em>" : "Live GPS"
              }</div>`
            )
          )
          .addTo(map);
      });
    });

    return () => {
      map.remove();
      mapRef.current = null;
    };
  }, [incidents, warehouses, suppliers, vehicles, routes]);

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="font-display text-2xl font-bold text-white">Interactive Emergency GIS Map</h1>
          <p className="text-sm text-slate-400">
            MapLibre GL + OpenStreetMap spatial command view distinguishing confirmed hazards, reported disruptions, and unverified corridors.
          </p>
        </div>
        <label className="inline-flex items-center gap-2 text-xs text-slate-300 glass-panel px-3.5 py-2 rounded-xl cursor-pointer">
          <input
            type="checkbox"
            checked={includeSimulated}
            onChange={(e) => setIncludeSimulated(e.target.checked)}
            className="accent-cyan-400"
          />
          Include Simulated Scenario Layers
        </label>
      </div>

      <AlertBanner
        tone="warning"
        message="Safety Policy: Candidate routes from OSRM or geometric estimators are NEVER marked verified safe without authoritative field reconnaissance confirmation. Vehicle markers show [SIMULATED GPS FEED]."
      />

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-5">
        <div className="lg:col-span-2 glass-panel rounded-2xl overflow-hidden relative h-[520px]">
          <div ref={mapContainer} className="w-full h-full" />
          {/* Legend */}
          <div className="absolute bottom-3 left-3 glass-panel rounded-xl p-3 text-[11px] space-y-1.5">
            <div className="font-semibold text-white flex items-center gap-1.5"><Layers className="w-3.5 h-3.5 text-cyan-400" /> Map Legend</div>
            <div className="flex items-center gap-2"><span className="w-3 h-3 rounded-full bg-red-500 inline-block" /> Confirmed / Primary Incident</div>
            <div className="flex items-center gap-2"><span className="w-3 h-3 rounded-full bg-amber-400 inline-block" /> Reported Hazard / Restricted Route</div>
            <div className="flex items-center gap-2"><span className="w-3 h-3 rounded-full bg-yellow-300 inline-block" /> Estimated Risk Zone</div>
            <div className="flex items-center gap-2"><span className="w-3 h-3 rounded bg-cyan-400 inline-block" /> Warehouse Depot</div>
            <div className="flex items-center gap-2"><span className="w-3 h-3 rounded-full bg-emerald-400 inline-block" /> Relief Vehicle (Sim GPS)</div>
          </div>
        </div>

        {/* Route Comparison Panel */}
        <div className="glass-panel rounded-2xl p-4 space-y-3 max-h-[520px] overflow-y-auto">
          <div className="flex items-center gap-2 text-sm font-semibold text-white">
            <Navigation className="w-4 h-4 text-cyan-400" />
            Candidate Route Comparison ({routes.length})
          </div>
          <p className="text-xs text-slate-400">{selectedInfo}</p>

          {routes.length === 0 ? (
            <div className="text-xs text-slate-400 py-8 text-center">
              Run 6-Agent AI Orchestration on an incident or start the Flood Simulation to populate candidate corridors.
            </div>
          ) : (
            routes.map((rt) => (
              <div
                key={rt.id}
                onClick={() => setSelectedInfo(rt.uncertainty_notes)}
                className={`rounded-xl border p-3 cursor-pointer transition ${
                  rt.is_recommended ? "border-cyan-400/50 bg-cyan-500/10" : "border-slate-800 bg-slate-900/60"
                }`}
              >
                <div className="flex items-center justify-between gap-2">
                  <span className="text-xs font-semibold text-white">{rt.route_label}</span>
                  {rt.is_recommended && <Badge variant="cyan">Recommended</Badge>}
                </div>
                <div className="text-[11px] text-slate-300 mt-1.5 flex gap-3">
                  <span>{rt.distance_km} km</span>
                  <span>~{rt.estimated_duration_min} min</span>
                </div>
                <div className="mt-2 flex flex-wrap gap-1.5">
                  <Badge variant={rt.reported_restrictions.length > 0 ? "amber" : "blue"}>
                    {rt.safety_status}
                  </Badge>
                  {rt.is_simulated && <Badge variant="purple">Sim Adapter</Badge>}
                </div>
                {rt.reported_restrictions.length > 0 && (
                  <div className="mt-2 text-[11px] text-amber-300 flex items-center gap-1">
                    <AlertTriangle className="w-3 h-3" />
                    Restrictions: {rt.reported_restrictions.join(", ")}
                  </div>
                )}
                <div className="text-[10px] text-slate-500 mt-1.5">Source: {rt.data_source}</div>
              </div>
            ))
          )}
        </div>
      </div>
    </div>
  );
}
