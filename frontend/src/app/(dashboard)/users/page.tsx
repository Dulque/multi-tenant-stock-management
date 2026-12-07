"use client";

import React, { useCallback, useEffect, useState } from "react";
import { Copy, UserPlus } from "lucide-react";
import { apiFetch, ApiError } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import type { InviteToken, PaginatedResponse, Tenant, User, UserRole } from "@/lib/types";
import { ErrorAlert, LoadingState } from "@/components/StateViews";

export default function UsersPage() {
  const { user, tenant, refreshMe } = useAuth();
  const isAdmin = user?.role === "ADMIN";

  const [users, setUsers] = useState<User[]>([]);
  const [invites, setInvites] = useState<InviteToken[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [inviteEmail, setInviteEmail] = useState("");
  const [inviteRole, setInviteRole] = useState<UserRole>("STAFF");
  const [inviting, setInviting] = useState(false);
  const [createdInviteLink, setCreatedInviteLink] = useState<string | null>(null);

  const loadUsers = useCallback(async () => {
    if (!isAdmin) return;
    setLoading(true);
    setError(null);
    try {
      const [uRes, iRes] = await Promise.all([
        apiFetch<PaginatedResponse<User>>("/users/?page_size=100"),
        apiFetch<PaginatedResponse<InviteToken>>("/users/invites/?page_size=50"),
      ]);
      setUsers(uRes.results);
      setInvites(iRes.results);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to load users.");
    } finally {
      setLoading(false);
    }
  }, [isAdmin]);

  useEffect(() => {
    loadUsers();
  }, [loadUsers]);

  if (!isAdmin) {
    return <ErrorAlert message="Only Admins can access user management and tenant settings." />;
  }

  const handleInvite = async (e: React.FormEvent) => {
    e.preventDefault();
    setInviting(true);
    setError(null);
    setCreatedInviteLink(null);
    try {
      const res = await apiFetch<InviteToken>("/users/invite/", {
        method: "POST",
        body: JSON.stringify({ email: inviteEmail, role: inviteRole }),
      });
      setInviteEmail("");
      if (res.invite_link && typeof window !== "undefined") {
        setCreatedInviteLink(`${window.location.origin}${res.invite_link}`);
      }
      await loadUsers();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to create invite.");
    } finally {
      setInviting(false);
    }
  };

  const handleUpdateUser = async (target: User, patch: Partial<Pick<User, "role" | "is_active">>) => {
    setError(null);
    try {
      await apiFetch(`/users/${target.id}/`, {
        method: "PATCH",
        body: JSON.stringify(patch),
      });
      await loadUsers();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to update user.");
    }
  };

  const handleToggleNegativeStock = async () => {
    if (!tenant) return;
    setError(null);
    try {
      await apiFetch<Tenant>("/tenant/settings/", {
        method: "PATCH",
        body: JSON.stringify({ allow_negative_stock: !tenant.allow_negative_stock }),
      });
      await refreshMe();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to update tenant settings.");
    }
  };

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-slate-900">Users & Tenant Settings</h1>
        <p className="text-sm text-slate-500">Invite team members, assign roles, and configure stock policy.</p>
      </div>

      <ErrorAlert message={error} />

      <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
        <h2 className="text-base font-semibold text-slate-900">Inventory Policy</h2>
        <div className="mt-3 flex flex-wrap items-center justify-between gap-3">
          <div>
            <p className="text-sm font-medium text-slate-800">Allow Negative Stock</p>
            <p className="text-xs text-slate-500">
              When disabled, outgoing movements exceeding warehouse stock are strictly rejected.
            </p>
          </div>
          <button
            onClick={handleToggleNegativeStock}
            className={`rounded-lg px-4 py-2 text-xs font-semibold ${
              tenant?.allow_negative_stock
                ? "bg-amber-100 text-amber-800"
                : "bg-slate-900 text-white"
            }`}
          >
            {tenant?.allow_negative_stock ? "Allowed (Click to Disallow)" : "Disallowed (Click to Allow)"}
          </button>
        </div>
      </div>

      <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
        <h2 className="mb-3 text-base font-semibold text-slate-900">Invite Team Member</h2>
        <form onSubmit={handleInvite} className="flex flex-wrap items-end gap-3">
          <div className="min-w-[240px] flex-1">
            <label className="mb-1 block text-xs font-semibold text-slate-600">Email</label>
            <input
              type="email"
              required
              value={inviteEmail}
              onChange={(e) => setInviteEmail(e.target.value)}
              placeholder="teammate@company.com"
              className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
            />
          </div>
          <div>
            <label className="mb-1 block text-xs font-semibold text-slate-600">Role</label>
            <select
              value={inviteRole}
              onChange={(e) => setInviteRole(e.target.value as UserRole)}
              className="rounded-lg border border-slate-300 px-3 py-2 text-sm"
            >
              <option value="STAFF">STAFF</option>
              <option value="MANAGER">MANAGER</option>
              <option value="ADMIN">ADMIN</option>
            </select>
          </div>
          <button
            type="submit"
            disabled={inviting}
            className="inline-flex items-center gap-2 rounded-lg bg-indigo-600 px-4 py-2 text-sm font-semibold text-white hover:bg-indigo-700 disabled:opacity-60"
          >
            <UserPlus className="h-4 w-4" />
            {inviting ? "Creating..." : "Create Invite"}
          </button>
        </form>

        {createdInviteLink && (
          <div className="mt-4 flex flex-wrap items-center justify-between gap-2 rounded-lg border border-indigo-200 bg-indigo-50 p-3 text-xs text-indigo-900">
            <span className="break-all font-mono">{createdInviteLink}</span>
            <button
              onClick={() => navigator.clipboard?.writeText(createdInviteLink)}
              className="inline-flex items-center gap-1 rounded bg-indigo-600 px-2.5 py-1 font-semibold text-white"
            >
              <Copy className="h-3 w-3" /> Copy link
            </button>
          </div>
        )}
      </div>

      {loading ? (
        <LoadingState label="Loading users..." />
      ) : (
        <>
          <div className="overflow-hidden rounded-xl border border-slate-200 bg-white shadow-sm">
            <div className="border-b border-slate-200 px-5 py-3">
              <h2 className="text-base font-semibold text-slate-900">Team Members ({users.length})</h2>
            </div>
            <div className="overflow-x-auto">
              <table className="min-w-full divide-y divide-slate-200 text-sm">
                <thead className="bg-slate-50 text-left text-xs font-semibold uppercase text-slate-500">
                  <tr>
                    <th className="px-4 py-3">Name</th>
                    <th className="px-4 py-3">Email</th>
                    <th className="px-4 py-3">Role</th>
                    <th className="px-4 py-3">Status</th>
                    <th className="px-4 py-3 text-right">Action</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {users.map((u) => (
                    <tr key={u.id}>
                      <td className="px-4 py-3 font-medium text-slate-900">{u.full_name}</td>
                      <td className="px-4 py-3 text-slate-600">{u.email}</td>
                      <td className="px-4 py-3">
                        <select
                          value={u.role}
                          onChange={(e) => handleUpdateUser(u, { role: e.target.value as UserRole })}
                          className="rounded border border-slate-300 px-2 py-1 text-xs font-semibold"
                        >
                          <option value="ADMIN">ADMIN</option>
                          <option value="MANAGER">MANAGER</option>
                          <option value="STAFF">STAFF</option>
                        </select>
                      </td>
                      <td className="px-4 py-3">
                        <span
                          className={`rounded-full px-2 py-0.5 text-xs font-semibold ${
                            u.is_active ? "bg-emerald-50 text-emerald-700" : "bg-red-50 text-red-700"
                          }`}
                        >
                          {u.is_active ? "Active" : "Deactivated"}
                        </span>
                      </td>
                      <td className="px-4 py-3 text-right">
                        <button
                          onClick={() => handleUpdateUser(u, { is_active: !u.is_active })}
                          className="rounded border border-slate-300 px-2.5 py-1 text-xs font-medium text-slate-700 hover:bg-slate-50"
                        >
                          {u.is_active ? "Deactivate" : "Reactivate"}
                        </button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>

          {invites.length > 0 && (
            <div className="overflow-hidden rounded-xl border border-slate-200 bg-white shadow-sm">
              <div className="border-b border-slate-200 px-5 py-3">
                <h2 className="text-base font-semibold text-slate-900">Invites History</h2>
              </div>
              <div className="overflow-x-auto">
                <table className="min-w-full divide-y divide-slate-200 text-sm">
                  <thead className="bg-slate-50 text-left text-xs font-semibold uppercase text-slate-500">
                    <tr>
                      <th className="px-4 py-3">Email</th>
                      <th className="px-4 py-3">Role</th>
                      <th className="px-4 py-3">Status</th>
                      <th className="px-4 py-3">Expires</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {invites.map((inv) => (
                      <tr key={inv.id}>
                        <td className="px-4 py-3">{inv.email}</td>
                        <td className="px-4 py-3 text-xs font-semibold">{inv.role}</td>
                        <td className="px-4 py-3 text-xs">
                          {inv.accepted_at ? "Accepted" : inv.is_valid ? "Pending" : "Expired"}
                        </td>
                        <td className="px-4 py-3 text-xs text-slate-500">
                          {new Date(inv.expires_at).toLocaleString()}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          )}
        </>
      )}
    </div>
  );
}
