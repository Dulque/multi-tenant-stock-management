"use client";

import React, { createContext, useCallback, useContext, useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { apiFetch, clearTokens, getTokens, onAuthExpired, setTokens } from "./api";
import type { AuthResponse, Tenant, User } from "./types";

interface AuthContextValue {
  user: User | null;
  tenant: Tenant | null;
  loading: boolean;
  login: (email: string, password: string) => Promise<void>;
  signup: (companyName: string, fullName: string, email: string, password: string) => Promise<void>;
  acceptInvite: (token: string, fullName: string, password: string) => Promise<void>;
  logout: () => Promise<void>;
  refreshMe: () => Promise<void>;
}

const AuthContext = createContext<AuthContextValue | undefined>(undefined);

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [tenant, setTenant] = useState<Tenant | null>(null);
  const [loading, setLoading] = useState(true);
  const router = useRouter();

  const refreshMe = useCallback(async () => {
    const { access, refresh } = getTokens();
    if (!access && !refresh) {
      setUser(null);
      setTenant(null);
      setLoading(false);
      return;
    }
    try {
      const data = await apiFetch<{ user: User; tenant: Tenant }>("/auth/me/");
      setUser(data.user);
      setTenant(data.tenant);
    } catch {
      clearTokens();
      setUser(null);
      setTenant(null);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    onAuthExpired(() => {
      setUser(null);
      setTenant(null);
      router.push("/login");
    });
    refreshMe();
  }, [refreshMe, router]);

  const applyAuth = (res: AuthResponse) => {
    setTokens(res.access, res.refresh);
    setUser(res.user);
    setTenant(res.tenant);
  };

  const login = async (email: string, password: string) => {
    const res = await apiFetch<AuthResponse>("/auth/login/", {
      method: "POST",
      skipAuth: true,
      body: JSON.stringify({ email, password }),
    });
    applyAuth(res);
  };

  const signup = async (companyName: string, fullName: string, email: string, password: string) => {
    const res = await apiFetch<AuthResponse>("/auth/signup/", {
      method: "POST",
      skipAuth: true,
      body: JSON.stringify({
        company_name: companyName,
        full_name: fullName,
        email,
        password,
      }),
    });
    applyAuth(res);
  };

  const acceptInvite = async (token: string, fullName: string, password: string) => {
    const res = await apiFetch<AuthResponse>("/auth/invites/accept/", {
      method: "POST",
      skipAuth: true,
      body: JSON.stringify({ token, full_name: fullName, password }),
    });
    applyAuth(res);
  };

  const logout = async () => {
    const { refresh } = getTokens();
    try {
      if (refresh) {
        await apiFetch("/auth/logout/", {
          method: "POST",
          body: JSON.stringify({ refresh }),
        });
      }
    } catch {
      // Ignore network errors during logout cleanup
    } finally {
      clearTokens();
      setUser(null);
      setTenant(null);
      router.push("/login");
    }
  };

  return (
    <AuthContext.Provider
      value={{ user, tenant, loading, login, signup, acceptInvite, logout, refreshMe }}
    >
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth() {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth must be used inside AuthProvider");
  return ctx;
}
