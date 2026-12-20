"use client";

import Link from "next/link";
import { LogIn, LogOut, UserCheck } from "lucide-react";
import { useAdminAuth } from "@/components/AdminAuthContext";

export function AdminTopBar({ locale }: { locale: string }) {
  const { user, loading, logout } = useAdminAuth();

  return (
    <header className="flex flex-wrap items-center justify-between gap-3 border-b border-seetech-border bg-white px-6 py-4">
      <div className="flex items-center gap-3">
        <h1 className="text-base font-bold text-seetech-ink">SEETECH Admin CMS Workspace</h1>
        <span className="rounded bg-seetech-amber/20 px-2.5 py-0.5 text-[11px] font-bold text-seetech-ink">
          RBAC + PostgreSQL 16
        </span>
      </div>

      <div className="flex items-center gap-3">
        {loading ? (
          <span className="text-xs text-seetech-muted">Checking session...</span>
        ) : user ? (
          <>
            <div className="flex items-center gap-2 rounded border border-emerald-200 bg-emerald-50 px-3 py-1 text-xs text-emerald-900">
              <UserCheck className="h-3.5 w-3.5 text-emerald-700" />
              <span className="font-bold">{user.full_name || user.email}</span>
              <span className="text-[10px] text-emerald-700">({user.roles[0] || "ADMIN"})</span>
            </div>
            <button
              type="button"
              onClick={logout}
              className="inline-flex items-center gap-1 rounded border border-seetech-border px-2.5 py-1 text-xs font-bold text-seetech-body hover:border-red-400 hover:text-red-700"
            >
              <LogOut className="h-3.5 w-3.5" />
              Đăng xuất
            </button>
          </>
        ) : (
          <Link
            href={`/${locale}/admin/login`}
            className="inline-flex items-center gap-1.5 rounded bg-seetech-amber px-3.5 py-1.5 text-xs font-bold text-seetech-header transition hover:bg-seetech-gold"
          >
            <LogIn className="h-3.5 w-3.5" />
            Đăng nhập Admin
          </Link>
        )}
      </div>
    </header>
  );
}
