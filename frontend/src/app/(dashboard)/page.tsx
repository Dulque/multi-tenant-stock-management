"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { AlertTriangle, ArrowLeftRight, DollarSign, Package, Warehouse } from "lucide-react";
import { apiFetch, ApiError } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import type { DashboardSummary } from "@/lib/types";
import { EmptyState, ErrorAlert, LoadingState } from "@/components/StateViews";

export default function DashboardPage() {
  const { user } = useAuth();
  const [data, setData] = useState<DashboardSummary | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    apiFetch<DashboardSummary>("/dashboard/")
      .then((res) => {
        if (active) setData(res);
      })
      .catch((err) => {
        if (active) setError(err instanceof ApiError ? err.message : "Failed to load dashboard.");
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, []);

  if (loading) return <LoadingState label="Loading dashboard metrics..." />;
  if (error) return <ErrorAlert message={error} />;
  if (!data) return null;

  const cards = [
    {
      label: "Active SKUs",
      value: data.total_skus,
      icon: Package,
      color: "text-indigo-600 bg-indigo-50",
    },
    {
      label: "Total Stock Value (WAC)",
      value:
        data.total_stock_value !== null
          ? `$${Number(data.total_stock_value).toLocaleString(undefined, { minimumFractionDigits: 2 })}`
          : "Restricted",
      icon: DollarSign,
      color: "text-emerald-600 bg-emerald-50",
    },
    {
      label: "Low-Stock Alerts",
      value: data.low_stock_count,
      icon: AlertTriangle,
      color: data.low_stock_count > 0 ? "text-amber-600 bg-amber-50" : "text-slate-600 bg-slate-100",
    },
    {
      label: "Active Warehouses",
      value: data.warehouse_count,
      icon: Warehouse,
      color: "text-sky-600 bg-sky-50",
    },
  ];

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">Dashboard</h1>
          <p className="text-sm text-slate-500">
            Welcome back, {user?.full_name}. Here is your live inventory overview.
          </p>
        </div>
        <Link
          href="/movements"
          className="inline-flex items-center gap-2 rounded-lg bg-indigo-600 px-4 py-2 text-sm font-semibold text-white hover:bg-indigo-700"
        >
          <ArrowLeftRight className="h-4 w-4" />
          Record Movement
        </Link>
      </div>

      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
        {cards.map((c) => {
          const Icon = c.icon;
          return (
            <div key={c.label} className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
              <div className="flex items-center justify-between">
                <p className="text-xs font-semibold uppercase tracking-wide text-slate-500">
                  {c.label}
                </p>
                <div className={`rounded-lg p-2 ${c.color}`}>
                  <Icon className="h-4 w-4" />
                </div>
              </div>
              <p className="mt-3 text-2xl font-bold text-slate-900">{c.value}</p>
            </div>
          );
        })}
      </div>

      <div className="rounded-xl border border-slate-200 bg-white shadow-sm">
        <div className="flex items-center justify-between border-b border-slate-200 px-5 py-4">
          <h2 className="text-base font-semibold text-slate-900">Recent Stock Movements</h2>
          <Link href="/movements" className="text-xs font-semibold text-indigo-600 hover:underline">
            View all
          </Link>
        </div>
        {data.recent_movements.length === 0 ? (
          <div className="p-5">
            <EmptyState
              title="No movements recorded yet"
              description="Record your first PURCHASE_IN movement to populate warehouse stock."
            />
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
                  <th className="px-4 py-3">By</th>
                  <th className="px-4 py-3">Time</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {data.recent_movements.map((m) => (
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
                    <td className="px-4 py-3 text-right font-mono font-medium">
                      {Number(m.quantity).toFixed(2)}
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
      </div>
    </div>
  );
}
