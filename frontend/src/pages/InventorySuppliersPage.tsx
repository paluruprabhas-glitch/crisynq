import React, { useEffect, useState } from "react";
import { AlertTriangle, Building2, PackagePlus, Search } from "lucide-react";
import { Badge } from "../components/ui/Badge";
import { apiRequest } from "../services/api";
import type { InventoryItem, Supplier, Warehouse } from "../types";

export function InventorySuppliersPage() {
  const [warehouses, setWarehouses] = useState<Warehouse[]>([]);
  const [inventory, setInventory] = useState<InventoryItem[]>([]);
  const [suppliers, setSuppliers] = useState<Supplier[]>([]);
  const [search, setSearch] = useState("");
  const [categoryFilter, setCategoryFilter] = useState("");
  const [error, setError] = useState("");
  const [feedback, setFeedback] = useState("");

  const [newItem, setNewItem] = useState({
    warehouse_id: "",
    item_name: "",
    category: "drinking_water",
    quantity: "250",
    unit: "litres",
    min_stock_level: "50",
  });

  const loadAll = async () => {
    const [wh, inv, sup] = await Promise.all([
      apiRequest<Warehouse[]>("/api/warehouses?include_simulated=false"),
      apiRequest<InventoryItem[]>("/api/inventory?include_simulated=false"),
      apiRequest<Supplier[]>("/api/suppliers?include_simulated=false"),
    ]);
    setWarehouses(wh);
    setInventory(inv);
    setSuppliers(sup);
    if (wh.length > 0 && !newItem.warehouse_id) {
      setNewItem((prev) => ({ ...prev, warehouse_id: wh[0].id }));
    }
  };

  useEffect(() => {
    loadAll();
  }, []);

  const handleAddItem = async (e: React.FormEvent) => {
    e.preventDefault();
    setError("");
    setFeedback("");
    try {
      await apiRequest("/api/inventory", {
        method: "POST",
        body: JSON.stringify({
          warehouse_id: newItem.warehouse_id,
          item_name: newItem.item_name,
          category: newItem.category,
          quantity: parseInt(newItem.quantity, 10) || 0,
          unit: newItem.unit,
          min_stock_level: parseInt(newItem.min_stock_level, 10) || 50,
        }),
      });
      setFeedback("Inventory updated.");
      setNewItem((prev) => ({ ...prev, item_name: "" }));
      await loadAll();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to add inventory");
    }
  };

  const adjustStock = async (id: string, delta: number) => {
    setError("");
    setFeedback("");
    try {
      await apiRequest(`/api/inventory/${id}/adjust`, {
        method: "PATCH",
        body: JSON.stringify({ delta_quantity: delta, reason: "Warehouse operator update" }),
      });
      setFeedback("Stock level adjusted safely.");
      await loadAll();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Adjustment rejected");
    }
  };

  const filteredInv = inventory.filter(
    (item) =>
      (!categoryFilter || item.category === categoryFilter) &&
      (item.item_name.toLowerCase().includes(search.toLowerCase()) ||
        item.warehouse_name.toLowerCase().includes(search.toLowerCase()))
  );

  return (
    <div className="space-y-6">
      <div>
        <h1 className="font-display text-2xl font-bold text-white">Warehouses, Inventory & Regional Suppliers</h1>
        <p className="text-sm text-slate-400">
          Real-time stock tracking with negative-inventory prevention, reserved quantities, and low-stock warnings.
        </p>
      </div>

      {feedback && <div className="rounded-xl border border-emerald-500/40 bg-emerald-500/10 p-3 text-xs text-emerald-300">{feedback}</div>}
      {error && <div className="rounded-xl border border-red-500/40 bg-red-500/10 p-3 text-xs text-red-300">{error}</div>}

      {/* Add Stock Form */}
      <form onSubmit={handleAddItem} className="glass-panel rounded-2xl p-5 grid grid-cols-1 md:grid-cols-6 gap-3 items-end">
        <div className="md:col-span-1">
          <label className="block text-xs text-slate-400 mb-1">Warehouse</label>
          <select
            value={newItem.warehouse_id}
            onChange={(e) => setNewItem({ ...newItem, warehouse_id: e.target.value })}
            className="w-full rounded-xl bg-slate-900 border border-slate-700 px-3 py-2 text-xs text-white"
          >
            {warehouses.map((w) => (
              <option key={w.id} value={w.id}>{w.name}</option>
            ))}
          </select>
        </div>
        <div>
          <label className="block text-xs text-slate-400 mb-1">Item Name</label>
          <input
            required
            placeholder="e.g. Oral Rehydration Salts"
            value={newItem.item_name}
            onChange={(e) => setNewItem({ ...newItem, item_name: e.target.value })}
            className="w-full rounded-xl bg-slate-900 border border-slate-700 px-3 py-2 text-xs text-white"
          />
        </div>
        <div>
          <label className="block text-xs text-slate-400 mb-1">Category</label>
          <select
            value={newItem.category}
            onChange={(e) => setNewItem({ ...newItem, category: e.target.value })}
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
          <label className="block text-xs text-slate-400 mb-1">Quantity</label>
          <input
            type="number"
            min={0}
            value={newItem.quantity}
            onChange={(e) => setNewItem({ ...newItem, quantity: e.target.value })}
            className="w-full rounded-xl bg-slate-900 border border-slate-700 px-3 py-2 text-xs text-white"
          />
        </div>
        <div>
          <label className="block text-xs text-slate-400 mb-1">Unit</label>
          <input
            value={newItem.unit}
            onChange={(e) => setNewItem({ ...newItem, unit: e.target.value })}
            className="w-full rounded-xl bg-slate-900 border border-slate-700 px-3 py-2 text-xs text-white"
          />
        </div>
        <button type="submit" className="inline-flex items-center justify-center gap-1.5 rounded-xl bg-cyan-600 hover:bg-cyan-500 py-2 text-xs font-semibold text-white">
          <PackagePlus className="w-4 h-4" />
          Add Stock
        </button>
      </form>

      {/* Search & Filter */}
      <div className="flex flex-wrap gap-3">
        <div className="relative flex-1 min-w-[220px]">
          <Search className="w-4 h-4 text-slate-400 absolute left-3 top-2.5" />
          <input
            placeholder="Search inventory items or warehouses..."
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            className="w-full rounded-xl bg-slate-900 border border-slate-700 pl-9 pr-3 py-2 text-xs text-white"
          />
        </div>
        <select
          value={categoryFilter}
          onChange={(e) => setCategoryFilter(e.target.value)}
          className="rounded-xl bg-slate-900 border border-slate-700 px-3 py-2 text-xs text-white"
        >
          <option value="">All Categories</option>
          <option value="drinking_water">Drinking Water</option>
          <option value="food_packets">Food Packets</option>
          <option value="medical_kits">Medical Kits</option>
          <option value="blankets">Blankets</option>
          <option value="first_aid">First Aid</option>
          <option value="shelter_materials">Shelter Materials</option>
          <option value="hygiene_kits">Hygiene Kits</option>
        </select>
      </div>

      {/* Inventory Table */}
      <div className="glass-panel rounded-2xl overflow-x-auto">
        <table className="w-full text-left text-xs">
          <thead className="border-b border-slate-800 text-slate-400 uppercase">
            <tr>
              <th className="p-3.5">Warehouse</th>
              <th className="p-3.5">Item</th>
              <th className="p-3.5">Category</th>
              <th className="p-3.5">On Hand</th>
              <th className="p-3.5">Reserved</th>
              <th className="p-3.5">Free Available</th>
              <th className="p-3.5">Status</th>
              <th className="p-3.5">Quick Adjust</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-800/70">
            {filteredInv.map((item) => (
              <tr key={item.id} className="hover:bg-slate-900/50">
                <td className="p-3.5 font-medium text-slate-200">{item.warehouse_name}</td>
                <td className="p-3.5 text-white font-semibold">{item.item_name}</td>
                <td className="p-3.5"><Badge variant="blue">{item.category}</Badge></td>
                <td className="p-3.5 font-mono">{item.quantity} {item.unit}</td>
                <td className="p-3.5 font-mono text-amber-300">{item.reserved_quantity}</td>
                <td className="p-3.5 font-mono text-cyan-300 font-bold">{item.available_quantity}</td>
                <td className="p-3.5">
                  {item.low_stock ? (
                    <Badge variant="red"><AlertTriangle className="w-3 h-3" /> Low Stock</Badge>
                  ) : (
                    <Badge variant="emerald">Healthy</Badge>
                  )}
                </td>
                <td className="p-3.5 flex gap-1.5">
                  <button onClick={() => adjustStock(item.id, 100)} className="px-2 py-1 rounded bg-emerald-600/30 text-emerald-200 hover:bg-emerald-600/50">+100</button>
                  <button onClick={() => adjustStock(item.id, -50)} className="px-2 py-1 rounded bg-red-600/30 text-red-200 hover:bg-red-600/50">-50</button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      {/* Suppliers Directory */}
      <div>
        <h2 className="font-display text-lg font-bold text-white mb-3 flex items-center gap-2">
          <Building2 className="w-5 h-5 text-cyan-400" />
          Regional Emergency Suppliers
        </h2>
        <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
          {suppliers.map((sup) => (
            <div key={sup.id} className="glass-panel rounded-2xl p-4 space-y-2">
              <div className="flex items-center justify-between">
                <span className="font-semibold text-sm text-white">{sup.name}</span>
                <Badge variant="emerald">{sup.availability_status}</Badge>
              </div>
              <div className="text-xs text-slate-400">{sup.location_name} · Cap: {sup.capacity_per_day}/day</div>
              <div className="flex flex-wrap gap-1">
                {sup.available_supplies.map((s) => (
                  <Badge key={s} variant="cyan">{s}</Badge>
                ))}
              </div>
              <div className="text-[11px] text-slate-400 pt-1">
                Contact: {sup.contact_name} ({sup.contact_phone})
              </div>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}
