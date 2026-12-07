"use client";

import React, { useCallback, useEffect, useState } from "react";
import { MapPin, Pencil, Plus } from "lucide-react";
import { apiFetch, ApiError } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import type { PaginatedResponse, Warehouse, WarehouseStockItem } from "@/lib/types";
import { EmptyState, ErrorAlert, LoadingState } from "@/components/StateViews";

export default function WarehousesPage() {
  const { user } = useAuth();
  const canEdit = user?.role === "ADMIN" || user?.role === "MANAGER";

  const [warehouses, setWarehouses] = useState<Warehouse[]>([]);
  const [selectedWh, setSelectedWh] = useState<Warehouse | null>(null);
  const [stockItems, setStockItems] = useState<WarehouseStockItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [stockLoading, setStockLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const [modalOpen, setModalOpen] = useState(false);
  const [editing, setEditing] = useState<Warehouse | null>(null);
  const [form, setForm] = useState({ name: "", code: "", location: "", is_active: true });
  const [saving, setSaving] = useState(false);
  const [formError, setFormError] = useState<string | null>(null);

  const loadWarehouses = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await apiFetch<PaginatedResponse<Warehouse>>("/warehouses/?page_size=100");
      setWarehouses(res.results);
      if (res.results.length > 0 && !selectedWh) {
        setSelectedWh(res.results[0]);
      }
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to load warehouses.");
    } finally {
      setLoading(false);
    }
  }, [selectedWh]);

  useEffect(() => {
    loadWarehouses();
  }, [loadWarehouses]);

  useEffect(() => {
    if (!selectedWh) return;
    setStockLoading(true);
    apiFetch<PaginatedResponse<WarehouseStockItem>>(`/warehouses/${selectedWh.id}/stock/?page_size=100`)
      .then((res) => setStockItems(res.results))
      .catch(() => setStockItems([]))
      .finally(() => setStockLoading(false));
  }, [selectedWh]);

  const openCreate = () => {
    setEditing(null);
    setForm({ name: "", code: "", location: "", is_active: true });
    setFormError(null);
    setModalOpen(true);
  };

  const openEdit = (w: Warehouse) => {
    setEditing(w);
    setForm({ name: w.name, code: w.code, location: w.location, is_active: w.is_active });
    setFormError(null);
    setModalOpen(true);
  };

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    setSaving(true);
    setFormError(null);
    try {
      if (editing) {
        await apiFetch(`/warehouses/${editing.id}/`, { method: "PATCH", body: JSON.stringify(form) });
      } else {
        await apiFetch("/warehouses/", { method: "POST", body: JSON.stringify(form) });
      }
      setModalOpen(false);
      await loadWarehouses();
    } catch (err) {
      setFormError(err instanceof ApiError ? err.message : "Failed to save warehouse.");
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">Warehouses</h1>
          <p className="text-sm text-slate-500">Manage storage locations and inspect per-warehouse stock.</p>
        </div>
        {canEdit && (
          <button
            onClick={openCreate}
            className="inline-flex items-center gap-2 rounded-lg bg-indigo-600 px-4 py-2 text-sm font-semibold text-white hover:bg-indigo-700"
          >
            <Plus className="h-4 w-4" />
            New Warehouse
          </button>
        )}
      </div>

      <ErrorAlert message={error} />

      {loading ? (
        <LoadingState label="Loading warehouses..." />
      ) : warehouses.length === 0 ? (
        <EmptyState title="No warehouses yet" description="Create your first warehouse to track stock." />
      ) : (
        <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
          <div className="space-y-3">
            {warehouses.map((w) => {
              const active = selectedWh?.id === w.id;
              return (
                <div
                  key={w.id}
                  onClick={() => setSelectedWh(w)}
                  className={`cursor-pointer rounded-xl border p-4 transition ${
                    active
                      ? "border-indigo-500 bg-indigo-50/40 shadow-sm"
                      : "border-slate-200 bg-white hover:border-slate-300"
                  }`}
                >
                  <div className="flex items-start justify-between gap-2">
                    <div>
                      <span className="font-mono text-xs font-semibold text-indigo-600">{w.code}</span>
                      <h3 className="font-semibold text-slate-900">{w.name}</h3>
                      <p className="mt-1 flex items-center gap-1 text-xs text-slate-500">
                        <MapPin className="h-3 w-3" /> {w.location || "No location set"}
                      </p>
                    </div>
                    {canEdit && (
                      <button
                        onClick={(e) => {
                          e.stopPropagation();
                          openEdit(w);
                        }}
                        className="rounded border border-slate-200 p-1.5 text-slate-600 hover:bg-white"
                        aria-label="Edit warehouse"
                      >
                        <Pencil className="h-3.5 w-3.5" />
                      </button>
                    )}
                  </div>
                </div>
              );
            })}
          </div>

          <div className="rounded-xl border border-slate-200 bg-white shadow-sm lg:col-span-2">
            <div className="border-b border-slate-200 px-5 py-4">
              <h2 className="text-base font-semibold text-slate-900">
                Stock in {selectedWh?.name} ({selectedWh?.code})
              </h2>
            </div>
            {stockLoading ? (
              <div className="p-5">
                <LoadingState label="Loading warehouse stock..." />
              </div>
            ) : stockItems.length === 0 ? (
              <div className="p-5">
                <EmptyState
                  title="No stock in this warehouse"
                  description="Record a PURCHASE_IN or TRANSFER to stock this location."
                />
              </div>
            ) : (
              <div className="overflow-x-auto">
                <table className="min-w-full divide-y divide-slate-200 text-sm">
                  <thead className="bg-slate-50 text-left text-xs font-semibold uppercase text-slate-500">
                    <tr>
                      <th className="px-4 py-3">SKU</th>
                      <th className="px-4 py-3">Product</th>
                      <th className="px-4 py-3 text-right">Quantity</th>
                      <th className="px-4 py-3 text-right">WAC</th>
                      <th className="px-4 py-3 text-right">Valuation</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {stockItems.map((item) => (
                      <tr key={item.id}>
                        <td className="px-4 py-3 font-mono text-xs font-semibold">{item.product_sku}</td>
                        <td className="px-4 py-3 font-medium text-slate-900">{item.product_name}</td>
                        <td className="px-4 py-3 text-right font-mono">
                          {Number(item.quantity).toFixed(2)} {item.unit_of_measure}
                        </td>
                        <td className="px-4 py-3 text-right font-mono">${item.average_cost}</td>
                        <td className="px-4 py-3 text-right font-mono font-semibold">${item.total_value}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        </div>
      )}

      {modalOpen && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4">
          <div className="w-full max-w-md rounded-2xl bg-white p-6 shadow-xl">
            <h2 className="text-lg font-bold text-slate-900">
              {editing ? "Edit Warehouse" : "Create Warehouse"}
            </h2>
            <form onSubmit={handleSave} className="mt-4 space-y-3">
              <ErrorAlert message={formError} />
              <div>
                <label className="mb-1 block text-xs font-semibold text-slate-600">Code</label>
                <input
                  required
                  value={form.code}
                  onChange={(e) => setForm({ ...form, code: e.target.value })}
                  placeholder="WH-EAST"
                  className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
                />
              </div>
              <div>
                <label className="mb-1 block text-xs font-semibold text-slate-600">Name</label>
                <input
                  required
                  value={form.name}
                  onChange={(e) => setForm({ ...form, name: e.target.value })}
                  placeholder="East Distribution Center"
                  className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
                />
              </div>
              <div>
                <label className="mb-1 block text-xs font-semibold text-slate-600">Location</label>
                <input
                  value={form.location}
                  onChange={(e) => setForm({ ...form, location: e.target.value })}
                  placeholder="Newark, NJ"
                  className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
                />
              </div>
              <label className="flex items-center gap-2 pt-1 text-sm text-slate-700">
                <input
                  type="checkbox"
                  checked={form.is_active}
                  onChange={(e) => setForm({ ...form, is_active: e.target.checked })}
                />
                Active warehouse
              </label>
              <div className="flex justify-end gap-2 pt-3">
                <button
                  type="button"
                  onClick={() => setModalOpen(false)}
                  className="rounded-lg border border-slate-300 px-4 py-2 text-sm font-medium text-slate-700"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={saving}
                  className="rounded-lg bg-indigo-600 px-4 py-2 text-sm font-semibold text-white hover:bg-indigo-700 disabled:opacity-60"
                >
                  {saving ? "Saving..." : "Save"}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
}
