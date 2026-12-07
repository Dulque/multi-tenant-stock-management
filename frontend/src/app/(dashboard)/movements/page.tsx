"use client";

import React, { useCallback, useEffect, useState } from "react";
import { apiFetch, ApiError } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import type {
  MovementType,
  PaginatedResponse,
  Product,
  StockMovement,
  Supplier,
  Warehouse,
} from "@/lib/types";
import { EmptyState, ErrorAlert, LoadingState } from "@/components/StateViews";

export default function MovementsPage() {
  const { user } = useAuth();
  const isManagerOrAdmin = user?.role === "ADMIN" || user?.role === "MANAGER";

  const availableTypes: MovementType[] = isManagerOrAdmin
    ? ["PURCHASE_IN", "SALE_OUT", "TRANSFER", "ADJUSTMENT", "RETURN"]
    : ["PURCHASE_IN", "SALE_OUT", "RETURN"];

  const [movements, setMovements] = useState<StockMovement[]>([]);
  const [totalCount, setTotalCount] = useState(0);
  const [page, setPage] = useState(1);
  const [search, setSearch] = useState("");
  const [barcodeInput, setBarcodeInput] = useState("");
  const [products, setProducts] = useState<Product[]>([]);
  const [warehouses, setWarehouses] = useState<Warehouse[]>([]);
  const [suppliers, setSuppliers] = useState<Supplier[]>([]);
  const [typeFilter, setTypeFilter] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  // Type-aware form state
  const [movementType, setMovementType] = useState<MovementType>("PURCHASE_IN");
  const [adjustmentDirection, setAdjustmentDirection] = useState<"IN" | "OUT">("IN");
  const [productId, setProductId] = useState("");
  const [fromWarehouseId, setFromWarehouseId] = useState("");
  const [toWarehouseId, setToWarehouseId] = useState("");
  const [supplierId, setSupplierId] = useState("");
  const [quantity, setQuantity] = useState("");
  const [unitCost, setUnitCost] = useState("");
  const [referenceNumber, setReferenceNumber] = useState("");
  const [note, setNote] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [submitError, setSubmitError] = useState<string | null>(null);
  const [submitSuccess, setSubmitSuccess] = useState<string | null>(null);

  const loadData = useCallback(async () => {
    setLoading(true);
    setError(null);
    const params = new URLSearchParams({ page: String(page), page_size: "20" });
    if (typeFilter) params.set("movement_type", typeFilter);
    if (search.trim()) params.set("search", search.trim());
    try {
      const [movRes, prodRes, whRes, supRes] = await Promise.all([
        apiFetch<PaginatedResponse<StockMovement>>(`/stock-movements/?${params.toString()}`),
        apiFetch<PaginatedResponse<Product>>("/products/?is_active=true&page_size=100"),
        apiFetch<PaginatedResponse<Warehouse>>("/warehouses/?is_active=true&page_size=100"),
        apiFetch<PaginatedResponse<Supplier>>("/suppliers/?is_active=true&page_size=100"),
      ]);
      setMovements(movRes.results);
      setTotalCount(movRes.count);
      setProducts(prodRes.results);
      setWarehouses(whRes.results);
      setSuppliers(supRes.results);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to load movements.");
    } finally {
      setLoading(false);
    }
  }, [typeFilter, page, search]);

  useEffect(() => {
    loadData();
  }, [loadData]);

  const handleTypeChange = (nextType: MovementType) => {
    setMovementType(nextType);
    // Reset irrelevant fields so stale state never leaks into payload (TC-098)
    setFromWarehouseId("");
    setToWarehouseId("");
    setSupplierId("");
    setUnitCost("");
    setSubmitError(null);
    setSubmitSuccess(null);
  };

  const needsFrom =
    movementType === "SALE_OUT" ||
    movementType === "TRANSFER" ||
    (movementType === "ADJUSTMENT" && adjustmentDirection === "OUT");

  const needsTo =
    movementType === "PURCHASE_IN" ||
    movementType === "RETURN" ||
    movementType === "TRANSFER" ||
    (movementType === "ADJUSTMENT" && adjustmentDirection === "IN");

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setSubmitting(true);
    setSubmitError(null);
    setSubmitSuccess(null);

    const payload: Record<string, unknown> = {
      movement_type: movementType,
      product: productId,
      quantity,
      from_warehouse: needsFrom && fromWarehouseId ? fromWarehouseId : null,
      to_warehouse: needsTo && toWarehouseId ? toWarehouseId : null,
      supplier: movementType === "PURCHASE_IN" && supplierId ? supplierId : null,
      reference_number: referenceNumber,
      note,
    };
    if (unitCost !== "") {
      payload.unit_cost = unitCost;
    }

    try {
      await apiFetch("/stock-movements/", {
        method: "POST",
        body: JSON.stringify(payload),
      });
      setQuantity("");
      setUnitCost("");
      setReferenceNumber("");
      setNote("");
      setBarcodeInput("");
      setSubmitSuccess(`${movementType} recorded successfully.`);
      await loadData();
    } catch (err) {
      setSubmitError(err instanceof ApiError ? err.message : "Failed to record movement.");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-slate-900">Stock Movements</h1>
        <p className="text-sm text-slate-500">
          Immutable inventory ledger. Every quantity change is recorded as a movement.
        </p>
      </div>

      <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
        <h2 className="mb-4 text-base font-semibold text-slate-900">Record New Movement</h2>
        <form onSubmit={handleSubmit} className="space-y-4">
          <ErrorAlert message={submitError} />
          {submitSuccess && (
            <div className="rounded-lg border border-emerald-200 bg-emerald-50 px-3.5 py-2.5 text-sm text-emerald-800">
              {submitSuccess}
            </div>
          )}

          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3">
            <div>
              <label className="mb-1 block text-xs font-semibold text-slate-600">Movement Type</label>
              <select
                value={movementType}
                onChange={(e) => handleTypeChange(e.target.value as MovementType)}
                className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
              >
                {availableTypes.map((t) => (
                  <option key={t} value={t}>
                    {t}
                  </option>
                ))}
              </select>
            </div>

            {movementType === "ADJUSTMENT" && (
              <div>
                <label className="mb-1 block text-xs font-semibold text-slate-600">
                  Adjustment Direction
                </label>
                <select
                  value={adjustmentDirection}
                  onChange={(e) => {
                    setAdjustmentDirection(e.target.value as "IN" | "OUT");
                    setFromWarehouseId("");
                    setToWarehouseId("");
                  }}
                  className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
                >
                  <option value="IN">Increase stock (+)</option>
                  <option value="OUT">Decrease / Write-off (-)</option>
                </select>
              </div>
            )}

            <div>
              <label className="mb-1 block text-xs font-semibold text-slate-600">
                Scan Barcode / SKU
              </label>
              <input
                type="text"
                value={barcodeInput}
                onChange={(e) => {
                  const val = e.target.value;
                  setBarcodeInput(val);
                  const normalized = val.trim().toLowerCase();
                  if (!normalized) return;
                  const match = products.find(
                    (p) =>
                      p.barcode.toLowerCase() === normalized ||
                      p.sku.toLowerCase() === normalized
                  );
                  if (match) setProductId(match.id);
                }}
                placeholder="Scan barcode or type SKU..."
                className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
              />
            </div>

            <div>
              <label className="mb-1 block text-xs font-semibold text-slate-600">Product</label>
              <select
                required
                value={productId}
                onChange={(e) => setProductId(e.target.value)}
                className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
              >
                <option value="">Select product...</option>
                {products.map((p) => (
                  <option key={p.id} value={p.id}>
                    {p.sku} — {p.name} (Stock: {Number(p.total_stock).toFixed(0)})
                  </option>
                ))}
              </select>
            </div>

            {needsFrom && (
              <div>
                <label className="mb-1 block text-xs font-semibold text-slate-600">
                  Source Warehouse (From)
                </label>
                <select
                  required
                  value={fromWarehouseId}
                  onChange={(e) => setFromWarehouseId(e.target.value)}
                  className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
                >
                  <option value="">Select source...</option>
                  {warehouses.map((w) => (
                    <option key={w.id} value={w.id}>
                      {w.code} — {w.name}
                    </option>
                  ))}
                </select>
              </div>
            )}

            {needsTo && (
              <div>
                <label className="mb-1 block text-xs font-semibold text-slate-600">
                  Destination Warehouse (To)
                </label>
                <select
                  required
                  value={toWarehouseId}
                  onChange={(e) => setToWarehouseId(e.target.value)}
                  className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
                >
                  <option value="">Select destination...</option>
                  {warehouses.map((w) => (
                    <option key={w.id} value={w.id}>
                      {w.code} — {w.name}
                    </option>
                  ))}
                </select>
              </div>
            )}

            {movementType === "PURCHASE_IN" && (
              <div>
                <label className="mb-1 block text-xs font-semibold text-slate-600">
                  Supplier (optional)
                </label>
                <select
                  value={supplierId}
                  onChange={(e) => setSupplierId(e.target.value)}
                  className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
                >
                  <option value="">No supplier</option>
                  {suppliers.map((s) => (
                    <option key={s.id} value={s.id}>
                      {s.name}
                    </option>
                  ))}
                </select>
              </div>
            )}

            <div>
              <label className="mb-1 block text-xs font-semibold text-slate-600">Quantity</label>
              <input
                type="number"
                step="0.01"
                min="0.01"
                required
                value={quantity}
                onChange={(e) => setQuantity(e.target.value)}
                placeholder="10"
                className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
              />
            </div>

            {(movementType === "PURCHASE_IN" ||
              movementType === "RETURN" ||
              (movementType === "ADJUSTMENT" && adjustmentDirection === "IN")) && (
              <div>
                <label className="mb-1 block text-xs font-semibold text-slate-600">
                  Unit Cost {movementType === "PURCHASE_IN" ? "(required)" : "(optional)"}
                </label>
                <input
                  type="number"
                  step="0.01"
                  min="0"
                  required={movementType === "PURCHASE_IN"}
                  value={unitCost}
                  onChange={(e) => setUnitCost(e.target.value)}
                  placeholder="25.00"
                  className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
                />
              </div>
            )}

            <div>
              <label className="mb-1 block text-xs font-semibold text-slate-600">Reference #</label>
              <input
                value={referenceNumber}
                onChange={(e) => setReferenceNumber(e.target.value)}
                placeholder="PO-2026-010"
                className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
              />
            </div>

            <div className="sm:col-span-2">
              <label className="mb-1 block text-xs font-semibold text-slate-600">Note</label>
              <input
                value={note}
                onChange={(e) => setNote(e.target.value)}
                placeholder="Optional audit note"
                className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
              />
            </div>
          </div>

          <button
            type="submit"
            disabled={submitting}
            className="rounded-lg bg-indigo-600 px-5 py-2.5 text-sm font-semibold text-white hover:bg-indigo-700 disabled:opacity-60"
          >
            {submitting ? "Recording..." : "Submit Movement"}
          </button>
        </form>
      </div>

      <div className="rounded-xl border border-slate-200 bg-white shadow-sm">
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-200 px-5 py-4">
          <h2 className="text-base font-semibold text-slate-900">Movement History</h2>
          <div className="flex flex-wrap items-center gap-2">
            <input
              type="text"
              value={search}
              onChange={(e) => {
                setPage(1);
                setSearch(e.target.value);
              }}
              placeholder="Search ref, SKU, product..."
              className="rounded-lg border border-slate-300 px-3 py-1.5 text-sm"
            />
            <select
              value={typeFilter}
              onChange={(e) => {
                setPage(1);
                setTypeFilter(e.target.value);
              }}
              className="rounded-lg border border-slate-300 px-3 py-1.5 text-sm"
            >
              <option value="">All movement types</option>
              <option value="PURCHASE_IN">PURCHASE_IN</option>
              <option value="SALE_OUT">SALE_OUT</option>
              <option value="TRANSFER">TRANSFER</option>
              <option value="ADJUSTMENT">ADJUSTMENT</option>
              <option value="RETURN">RETURN</option>
            </select>
          </div>
        </div>

        <ErrorAlert message={error} />

        {loading ? (
          <div className="p-5">
            <LoadingState label="Loading movement ledger..." />
          </div>
        ) : movements.length === 0 ? (
          <div className="p-5">
            <EmptyState title="No movements found" />
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="min-w-full divide-y divide-slate-200 text-sm">
              <thead className="bg-slate-50 text-left text-xs font-semibold uppercase text-slate-500">
                <tr>
                  <th className="px-4 py-3">Type</th>
                  <th className="px-4 py-3">Product</th>
                  <th className="px-4 py-3">From</th>
                  <th className="px-4 py-3">To</th>
                  <th className="px-4 py-3 text-right">Qty</th>
                  <th className="px-4 py-3 text-right">Unit Cost</th>
                  <th className="px-4 py-3">Ref</th>
                  <th className="px-4 py-3">Recorded By</th>
                  <th className="px-4 py-3">Timestamp</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {movements.map((m) => (
                  <tr key={m.id} className="hover:bg-slate-50">
                    <td className="whitespace-nowrap px-4 py-3">
                      <span className="rounded-full bg-slate-100 px-2.5 py-0.5 text-xs font-semibold text-slate-700">
                        {m.movement_type}
                      </span>
                    </td>
                    <td className="px-4 py-3">
                      <p className="font-medium text-slate-900">{m.product_name}</p>
                      <p className="text-xs text-slate-500">{m.product_sku}</p>
                    </td>
                    <td className="px-4 py-3 text-slate-600">{m.from_warehouse_name || "—"}</td>
                    <td className="px-4 py-3 text-slate-600">{m.to_warehouse_name || "—"}</td>
                    <td className="px-4 py-3 text-right font-mono font-semibold">
                      {Number(m.quantity).toFixed(2)}
                    </td>
                    <td className="px-4 py-3 text-right font-mono">
                      {m.unit_cost !== null ? `$${Number(m.unit_cost).toFixed(2)}` : "—"}
                    </td>
                    <td className="px-4 py-3 font-mono text-xs text-slate-600">
                      {m.reference_number || "—"}
                    </td>
                    <td className="px-4 py-3 text-xs text-slate-500">{m.created_by_email}</td>
                    <td className="whitespace-nowrap px-4 py-3 text-xs text-slate-500">
                      {new Date(m.timestamp).toLocaleString()}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
        {!loading && totalCount > 0 && (
          <div className="flex items-center justify-between border-t border-slate-200 px-4 py-3 text-xs text-slate-600">
            <span>
              Page {page} of {Math.max(1, Math.ceil(totalCount / 20))} ({totalCount} total)
            </span>
            <div className="flex gap-2">
              <button
                disabled={page <= 1}
                onClick={() => setPage((p) => p - 1)}
                className="rounded border border-slate-300 px-3 py-1 disabled:opacity-40"
              >
                Previous
              </button>
              <button
                disabled={page >= Math.ceil(totalCount / 20)}
                onClick={() => setPage((p) => p + 1)}
                className="rounded border border-slate-300 px-3 py-1 disabled:opacity-40"
              >
                Next
              </button>
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
