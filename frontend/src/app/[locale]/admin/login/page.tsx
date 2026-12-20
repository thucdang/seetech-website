"use client";

import { useState } from "react";
import { useParams, useRouter } from "next/navigation";
import { Lock, LogIn, ShieldCheck } from "lucide-react";
import { useAdminAuth } from "@/components/AdminAuthContext";

export default function AdminLoginPage() {
  const params = useParams<{ locale: string }>();
  const locale = params?.locale === "en" ? "en" : "vi";
  const router = useRouter();
  const { user, login } = useAdminAuth();

  const [email, setEmail] = useState("admin@seetech.com.vn");
  const [password, setPassword] = useState("");
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setSubmitting(true);
    setErrorMsg(null);
    const result = await login(email, password);
    setSubmitting(false);
    if (!result.ok) {
      setErrorMsg(result.error || "Đăng nhập thất bại.");
      return;
    }
    router.push(`/${locale}/admin`);
  }

  return (
    <div className="mx-auto mt-8 max-w-md rounded border border-seetech-border bg-white p-6 shadow-sm">
      <div className="flex items-center gap-2 text-xs font-bold uppercase tracking-wider text-seetech-orange">
        <ShieldCheck className="h-4 w-4" />
        SEETECH RBAC Authentication
      </div>
      <h2 className="mt-2 text-xl font-extrabold text-seetech-ink">Đăng nhập Quản trị CMS</h2>
      <p className="mt-1 text-xs text-seetech-body">
        Phiên làm việc sử dụng JWT Access Token + HttpOnly Refresh Cookie xoay vòng an toàn.
      </p>

      {user && (
        <div className="mt-4 rounded border border-emerald-300 bg-emerald-50 p-3 text-xs text-emerald-900">
          Đang đăng nhập: <strong>{user.email}</strong> ({user.roles.join(", ")}).
        </div>
      )}

      {errorMsg && (
        <div className="mt-4 rounded border border-red-300 bg-red-50 p-3 text-xs font-medium text-red-700">
          {errorMsg}
        </div>
      )}

      <form onSubmit={handleSubmit} className="mt-5 space-y-4">
        <div>
          <label className="mb-1 block text-xs font-bold text-seetech-ink">Email Quản trị</label>
          <input
            type="email"
            required
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            placeholder="admin@seetech.com.vn"
            className="w-full rounded border border-seetech-border px-3 py-2 text-sm focus:border-seetech-amber focus:outline-none"
          />
        </div>

        <div>
          <label className="mb-1 block text-xs font-bold text-seetech-ink">Mật khẩu</label>
          <div className="relative">
            <Lock className="pointer-events-none absolute left-3 top-2.5 h-4 w-4 text-neutral-400" />
            <input
              type="password"
              required
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              placeholder="Nhập mật khẩu quản trị..."
              className="w-full rounded border border-seetech-border py-2 pl-9 pr-3 text-sm focus:border-seetech-amber focus:outline-none"
            />
          </div>
        </div>

        <button
          type="submit"
          disabled={submitting}
          className="inline-flex w-full items-center justify-center gap-2 rounded bg-seetech-amber px-4 py-2.5 text-sm font-bold text-seetech-header transition hover:bg-seetech-gold disabled:opacity-50"
        >
          <LogIn className="h-4 w-4" />
          {submitting ? "Đang xác thực..." : "Đăng nhập Hệ thống"}
        </button>
      </form>
    </div>
  );
}
