"use client";

import React, { useCallback, useEffect, useState } from "react";
import { apiFetch, ApiError } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import type {
  AuditLog,
  LowStockItem,
  PaginatedResponse,
  StockMovement,
  ValuationItem,
  WarehouseSummaryItem,
} from "@/lib/types";
import { EmptyState, ErrorAlert, LoadingState } from "@/components/StateViews";

type Tab = "low-stock" | "valuation" | "warehouse-summary" | "movements" | "audit";

export default function ReportsPage() {
  const { user } = useAuth();
  const allowed = user?.role === "ADMIN" || user?.role === "MANAGER";

  const [tab, setTab] = useState<Tab>("low-stock");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [lowStock, setLowStock] = useState<LowStockItem[]>([]);
  const [valuation, setValuation] = useState<{ total: string; items: ValuationItem[] }>({
    total: "0.00",
    items: [],
  });
  const [warehouseSummary, setWarehouseSummary] = useState<WarehouseSummaryItem[]>([]);
  const [movements, setMovements] = useState<StockMovement[]>([]);
  const [auditLogs, setAuditLogs] = useState<AuditLog[]>([]);
  const [startDate, setStartDate] = useState("");
  const [endDate, setEndDate] = useState("");
  const [movementType, setMovementType] = useState("");

  const loadReports = useCallback(async () => {
    if (!allowed) return;
    setLoading(true);
    setError(null);
    try {
      const movParams = new URLSearchParams();
      if (startDate) movParams.set("start_date", startDate);
      if (endDate) movParams.set("end_date", endDate);
      if (movementType) movParams.set("movement_type", movementType);

      const [lowRes, valRes, whRes, movRes, auditRes] = await Promise.all([
        apiFetch<{ results: LowStockItem[] }>("/reports/low-stock/"),
        apiFetch<{ total_inventory_value: string; results: ValuationItem[] }>("/reports/valuation/"),
        apiFetch<{ results: WarehouseSummaryItem[] }>("/reports/stock-summary/"),
        apiFetch<{ results: StockMovement[] }>(`/reports/movements/?${movParams.toString()}`),
        apiFetch<PaginatedResponse<AuditLog>>("/audit-logs/?page_size=50"),
      ]);
      setLowStock(lowRes.results);
      setValuation({ total: valRes.total_inventory_value, items: valRes.results });
      setWarehouseSummary(whRes.results);
      setMovements(movRes.results);
      setAuditLogs(auditRes.results);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to load reports.");
    } finally {
      setLoading(false);
    }
  }, [allowed, startDate, endDate, movementType]);

  useEffect(() => {
    loadReports();
  }, [loadReports]);

  if (!allowed) {
    return <ErrorAlert message="You do not have permission to view management reports." />;
  }

  const tabs: { key: Tab; label: string }[] = [
    { key: "low-stock", label: `Low Stock (${lowStock.length})` },
    { key: "valuation", label: `Valuation ($${valuation.total})` },
    { key: "warehouse-summary", label: "Warehouse Summary" },
    { key: "movements", label: "Movement History" },
    { key: "audit", label: `Audit Log (${auditLogs.length})` },
  ];

  return (
    <div className="space-y-5">
      <div>
        <h1 className="text-2xl font-bold text-slate-900">Reports</h1>
        <p className="text-sm text-slate-500">
          Weighted average cost valuation, low-stock alerts, and warehouse summaries.
        </p>
      </div>

      <div className="flex flex-wrap gap-2 border-b border-slate-200 pb-2">
        {tabs.map((t) => (
          <button
            key={t.key}
            onClick={() => setTab(t.key)}
            className={`rounded-lg px-4 py-2 text-sm font-semibold transition ${
              tab === t.key
                ? "bg-indigo-600 text-white"
                : "bg-white text-slate-600 hover:bg-slate-100"
            }`}
          >
            {t.label}
          </button>
        ))}
      </div>

      <ErrorAlert message={error} />

      {loading ? (
        <LoadingState label="Generating reports..." />
      ) : tab === "low-stock" ? (
        lowStock.length === 0 ? (
          <EmptyState title="All active products are above reorder level" />
        ) : (
          <div className="overflow-hidden rounded-xl border border-slate-200 bg-white shadow-sm">
            <div className="overflow-x-auto">
              <table className="min-w-full divide-y divide-slate-200 text-sm">
                <thead className="bg-slate-50 text-left text-xs font-semibold uppercase text-slate-500">
                  <tr>
                    <th className="px-4 py-3">SKU</th>
                    <th className="px-4 py-3">Product</th>
                    <th className="px-4 py-3 text-right">Total Stock</th>
                    <th className="px-4 py-3 text-right">Reorder Level</th>
                    <th className="px-4 py-3 text-right">Deficit</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {lowStock.map((item) => (
                    <tr key={item.product_id}>
                      <td className="px-4 py-3 font-mono text-xs font-semibold">{item.sku}</td>
                      <td className="px-4 py-3 font-medium text-slate-900">{item.name}</td>
                      <td className="px-4 py-3 text-right font-mono font-semibold text-amber-600">
                        {Number(item.total_stock).toFixed(2)} {item.unit_of_measure}
                      </td>
                      <td className="px-4 py-3 text-right font-mono">
                        {Number(item.reorder_level).toFixed(2)}
                      </td>
                      <td className="px-4 py-3 text-right font-mono text-red-600">
                        {Number(item.deficit).toFixed(2)}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        )
      ) : tab === "valuation" ? (
        <div className="space-y-4">
          <div className="rounded-xl border border-emerald-200 bg-emerald-50 p-4">
            <p className="text-xs font-semibold uppercase text-emerald-700">
              Total Tenant Inventory Valuation (WAC)
            </p>
            <p className="mt-1 text-2xl font-bold text-emerald-900">
              ${Number(valuation.total).toLocaleString(undefined, { minimumFractionDigits: 2 })}
            </p>
          </div>
          {valuation.items.length === 0 ? (
            <EmptyState title="No stocked inventory to value yet" />
          ) : (
            <div className="overflow-hidden rounded-xl border border-slate-200 bg-white shadow-sm">
              <div className="overflow-x-auto">
                <table className="min-w-full divide-y divide-slate-200 text-sm">
                  <thead className="bg-slate-50 text-left text-xs font-semibold uppercase text-slate-500">
                    <tr>
                      <th className="px-4 py-3">SKU</th>
                      <th className="px-4 py-3">Product</th>
                      <th className="px-4 py-3 text-right">Total Qty</th>
                      <th className="px-4 py-3 text-right">WAC</th>
                      <th className="px-4 py-3 text-right">Total Value</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {valuation.items.map((v) => (
                      <tr key={v.product_id}>
                        <td className="px-4 py-3 font-mono text-xs font-semibold">{v.sku}</td>
                        <td className="px-4 py-3 font-medium text-slate-900">{v.name}</td>
                        <td className="px-4 py-3 text-right font-mono">
                          {Number(v.total_quantity).toFixed(2)}
                        </td>
                        <td className="px-4 py-3 text-right font-mono">
                          ${Number(v.weighted_average_cost).toFixed(2)}
                        </td>
                        <td className="px-4 py-3 text-right font-mono font-semibold">${v.total_value}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          )}
        </div>
      ) : tab === "warehouse-summary" ? (
        <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
          {warehouseSummary.map((w) => (
            <div key={w.warehouse_id} className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
              <p className="font-mono text-xs font-semibold text-indigo-600">{w.warehouse_code}</p>
              <h3 className="text-lg font-bold text-slate-900">{w.warehouse_name}</h3>
              <div className="mt-4 grid grid-cols-3 gap-2 border-t border-slate-100 pt-3 text-sm">
                <div>
                  <p className="text-xs text-slate-500">SKUs</p>
                  <p className="font-semibold">{w.sku_count}</p>
                </div>
                <div>
                  <p className="text-xs text-slate-500">Units</p>
                  <p className="font-mono font-semibold">{Number(w.total_units).toFixed(2)}</p>
                </div>
                <div>
                  <p className="text-xs text-slate-500">Value</p>
                  <p className="font-mono font-semibold">${w.total_value}</p>
                </div>
              </div>
            </div>
          ))}
        </div>
      ) : tab === "movements" ? (
        <div className="space-y-4">
          <div className="flex flex-wrap gap-3 rounded-xl border border-slate-200 bg-white p-4">
            <input
              type="date"
              value={startDate}
              onChange={(e) => setStartDate(e.target.value)}
              className="rounded-lg border border-slate-300 px-3 py-1.5 text-sm"
            />
            <input
              type="date"
              value={endDate}
              onChange={(e) => setEndDate(e.target.value)}
              className="rounded-lg border border-slate-300 px-3 py-1.5 text-sm"
            />
            <select
              value={movementType}
              onChange={(e) => setMovementType(e.target.value)}
              className="rounded-lg border border-slate-300 px-3 py-1.5 text-sm"
            >
              <option value="">All types</option>
              <option value="PURCHASE_IN">PURCHASE_IN</option>
              <option value="SALE_OUT">SALE_OUT</option>
              <option value="TRANSFER">TRANSFER</option>
              <option value="ADJUSTMENT">ADJUSTMENT</option>
              <option value="RETURN">RETURN</option>
            </select>
          </div>
          {movements.length === 0 ? (
            <EmptyState title="No movements match the selected filters" />
          ) : (
            <div className="overflow-hidden rounded-xl border border-slate-200 bg-white shadow-sm">
              <div className="overflow-x-auto">
                <table className="min-w-full divide-y divide-slate-200 text-sm">
                  <thead className="bg-slate-50 text-left text-xs font-semibold uppercase text-slate-500">
                    <tr>
                      <th className="px-4 py-3">Type</th>
                      <th className="px-4 py-3">Product</th>
                      <th className="px-4 py-3 text-right">Qty</th>
                      <th className="px-4 py-3">By</th>
                      <th className="px-4 py-3">Date</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {movements.map((m) => (
                      <tr key={m.id}>
                        <td className="px-4 py-3 font-semibold">{m.movement_type}</td>
                        <td className="px-4 py-3">{m.product_name}</td>
                        <td className="px-4 py-3 text-right font-mono">{Number(m.quantity).toFixed(2)}</td>
                        <td className="px-4 py-3 text-xs text-slate-500">{m.created_by_email}</td>
                        <td className="px-4 py-3 text-xs text-slate-500">
                          {new Date(m.timestamp).toLocaleString()}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          )}
        </div>
      ) : auditLogs.length === 0 ? (
        <EmptyState title="No audit log entries yet" />
      ) : (
        <div className="overflow-hidden rounded-xl border border-slate-200 bg-white shadow-sm">
          <div className="overflow-x-auto">
            <table className="min-w-full divide-y divide-slate-200 text-sm">
              <thead className="bg-slate-50 text-left text-xs font-semibold uppercase text-slate-500">
                <tr>
                  <th className="px-4 py-3">Action</th>
                  <th className="px-4 py-3">Actor</th>
                  <th className="px-4 py-3">Target</th>
                  <th className="px-4 py-3">Details</th>
                  <th className="px-4 py-3">Timestamp</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {auditLogs.map((log) => (
                  <tr key={log.id} className="hover:bg-slate-50">
                    <td className="whitespace-nowrap px-4 py-3 font-mono text-xs font-semibold text-indigo-700">
                      {log.action}
                    </td>
                    <td className="px-4 py-3 text-xs text-slate-700">{log.actor_email || "System"}</td>
                    <td className="px-4 py-3 text-xs text-slate-600">{log.target_type}</td>
                    <td className="max-w-md truncate px-4 py-3 font-mono text-xs text-slate-500">
                      {JSON.stringify(log.metadata)}
                    </td>
                    <td className="whitespace-nowrap px-4 py-3 text-xs text-slate-500">
                      {new Date(log.created_at).toLocaleString()}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </div>
  );
}
