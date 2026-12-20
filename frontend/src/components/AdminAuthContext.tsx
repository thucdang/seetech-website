"use client";

import { createContext, useCallback, useContext, useEffect, useState } from "react";
import {
  AdminUserInfo,
  getApiBaseUrl,
  getStoredAccessToken,
  setStoredAccessToken,
} from "@/lib/adminAuth";

interface AdminAuthContextValue {
  user: AdminUserInfo | null;
  loading: boolean;
  login: (email: string, password: string) => Promise<{ ok: boolean; error?: string }>;
  logout: () => Promise<void>;
  adminFetch: (path: string, init?: RequestInit) => Promise<Response>;
}

const AdminAuthContext = createContext<AdminAuthContextValue | null>(null);

export function AdminAuthProvider({ children }: { children: React.ReactNode }) {
  const [user, setUser] = useState<AdminUserInfo | null>(null);
  const [loading, setLoading] = useState(true);
  const apiBase = getApiBaseUrl();

  const tryRefreshToken = useCallback(async (): Promise<string | null> => {
    try {
      const res = await fetch(`${apiBase}/admin/auth/refresh`, {
        method: "POST",
        credentials: "include",
      });
      if (!res.ok) return null;
      const json = await res.json();
      const token = json?.data?.access_token as string | undefined;
      if (!token) return null;
      setStoredAccessToken(token);
      return token;
    } catch {
      return null;
    }
  }, [apiBase]);

  const adminFetch = useCallback(
    async (path: string, init: RequestInit = {}): Promise<Response> => {
      const url = path.startsWith("http") ? path : `${apiBase}${path}`;
      const doRequest = (token: string | null) => {
        const headers = new Headers(init.headers || {});
        if (token) {
          headers.set("Authorization", `Bearer ${token}`);
        }
        return fetch(url, {
          ...init,
          headers,
          credentials: "include",
        });
      };

      let token = getStoredAccessToken();
      let res = await doRequest(token);
      if (res.status === 401) {
        token = await tryRefreshToken();
        if (token) {
          res = await doRequest(token);
        } else {
          setStoredAccessToken(null);
          setUser(null);
        }
      }
      return res;
    },
    [apiBase, tryRefreshToken]
  );

  useEffect(() => {
    let active = true;
    async function restoreSession() {
      const existing = getStoredAccessToken();
      if (!existing) {
        const refreshed = await tryRefreshToken();
        if (!refreshed) {
          if (active) setLoading(false);
          return;
        }
      }
      try {
        const res = await adminFetch("/admin/auth/me");
        if (res.ok && active) {
          const json = await res.json();
          setUser(json?.data ?? null);
        } else if (active) {
          setStoredAccessToken(null);
          setUser(null);
        }
      } catch {
        if (active) setUser(null);
      } finally {
        if (active) setLoading(false);
      }
    }
    restoreSession();
    return () => {
      active = false;
    };
  }, [adminFetch, tryRefreshToken]);

  const login = useCallback(
    async (email: string, password: string): Promise<{ ok: boolean; error?: string }> => {
      try {
        const res = await fetch(`${apiBase}/admin/auth/login`, {
          method: "POST",
          credentials: "include",
          headers: { "Content-Type": "application/json", "X-Requested-With": "XMLHttpRequest" },
          body: JSON.stringify({ email, password }),
        });
        const json = await res.json().catch(() => null);
        if (!res.ok) {
          return {
            ok: false,
            error: json?.error?.message || `Authentication failed (HTTP ${res.status})`,
          };
        }
        const token = json?.data?.access_token as string | undefined;
        const userInfo = json?.data?.user as AdminUserInfo | undefined;
        if (!token || !userInfo) {
          return { ok: false, error: "Invalid server response." };
        }
        setStoredAccessToken(token);
        setUser(userInfo);
        return { ok: true };
      } catch {
        return { ok: false, error: "Backend server unreachable. Verify Docker stack is running." };
      }
    },
    [apiBase]
  );

  const logout = useCallback(async () => {
    try {
      await fetch(`${apiBase}/admin/auth/logout`, {
        method: "POST",
        credentials: "include",
      });
    } catch {
      // Clear local session regardless
    }
    setStoredAccessToken(null);
    setUser(null);
  }, [apiBase]);

  return (
    <AdminAuthContext.Provider value={{ user, loading, login, logout, adminFetch }}>
      {children}
    </AdminAuthContext.Provider>
  );
}

export function useAdminAuth() {
  const ctx = useContext(AdminAuthContext);
  if (!ctx) {
    throw new Error("useAdminAuth must be used inside AdminAuthProvider");
  }
  return ctx;
}
