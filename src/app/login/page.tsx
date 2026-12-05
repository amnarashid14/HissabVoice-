"use client";

import React, { useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { Lock, Mail, Mic, Sparkles } from "lucide-react";
import { useApp } from "@/components/AppProvider";

export default function LoginPage() {
  const router = useRouter();
  const { refreshUser, pushToast } = useApp();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  async function doLogin(loginEmail: string, loginPassword: string) {
    setErrorMsg(null);
    setSubmitting(true);
    try {
      const res = await fetch("/api/auth/login", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ email: loginEmail, password: loginPassword }),
      });
      const data = (await res.json()) as {
        error?: { message?: string };
      };
      if (!res.ok) {
        setErrorMsg(data.error?.message ?? "Login failed");
        return;
      }
      await refreshUser();
      pushToast("success", "Assalam-o-Alaikum! Welcome back.");
      router.replace("/");
    } catch {
      setErrorMsg("Network error while logging in");
    } finally {
      setSubmitting(false);
    }
  }

  function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    void doLogin(email, password);
  }

  return (
    <div className="mx-auto flex min-h-screen max-w-md flex-col justify-center px-5 py-10">
      <div className="mb-8 text-center">
        <div className="mx-auto mb-3 flex h-16 w-16 items-center justify-center rounded-2xl bg-[var(--primary)] text-white shadow-md">
          <Mic className="h-8 w-8" />
        </div>
        <h1 className="text-2xl font-bold text-[var(--primary)]">
          Hisaab Voice
        </h1>
        <p className="mt-1 text-sm text-[var(--text-muted)]">
          Bol kar apni dukaan ka hisaab rakhein
        </p>
      </div>

      <div className="card-surface rounded-3xl p-6 space-y-5">
        <h2 className="text-lg font-bold text-[var(--text-ink)]">Sign In</h2>

        {errorMsg && (
          <div
            role="alert"
            className="rounded-xl bg-[var(--coral-soft)] px-4 py-3 text-sm font-medium text-[var(--coral)]"
          >
            {errorMsg}
          </div>
        )}

        <form onSubmit={handleSubmit} className="space-y-4">
          <div>
            <label
              htmlFor="login-email"
              className="mb-1.5 block text-sm font-medium"
            >
              Email
            </label>
            <div className="relative">
              <Mail className="pointer-events-none absolute left-3.5 top-3.5 h-5 w-5 text-[var(--text-muted)]" />
              <input
                id="login-email"
                type="email"
                required
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                placeholder="vendor@hisaab.pk"
                className="min-h-[48px] w-full rounded-xl border border-[var(--border-soft)] bg-[var(--bg-page)] pl-11 pr-4 text-base focus:border-[var(--primary)] focus:outline-none"
              />
            </div>
          </div>

          <div>
            <label
              htmlFor="login-password"
              className="mb-1.5 block text-sm font-medium"
            >
              Password
            </label>
            <div className="relative">
              <Lock className="pointer-events-none absolute left-3.5 top-3.5 h-5 w-5 text-[var(--text-muted)]" />
              <input
                id="login-password"
                type="password"
                required
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder="••••••••"
                className="min-h-[48px] w-full rounded-xl border border-[var(--border-soft)] bg-[var(--bg-page)] pl-11 pr-4 text-base focus:border-[var(--primary)] focus:outline-none"
              />
            </div>
          </div>

          <button
            type="submit"
            disabled={submitting}
            className="min-h-[48px] w-full rounded-2xl bg-[var(--primary)] px-4 py-3 text-base font-semibold text-white hover:bg-[var(--primary-hover)] disabled:opacity-60"
          >
            {submitting ? "Signing in..." : "Sign In"}
          </button>
        </form>

        <div className="relative flex items-center py-1">
          <div className="flex-grow border-t border-[var(--border-soft)]" />
          <span className="mx-3 text-xs text-[var(--text-muted)]">OR</span>
          <div className="flex-grow border-t border-[var(--border-soft)]" />
        </div>

        <button
          type="button"
          disabled={submitting}
          onClick={() => {
            setEmail("vendor@hisaab.pk");
            setPassword("hisaab123");
            void doLogin("vendor@hisaab.pk", "hisaab123");
          }}
          className="flex min-h-[48px] w-full items-center justify-center gap-2 rounded-2xl border-2 border-[var(--amber)] bg-[var(--amber-soft)] px-4 py-3 text-sm font-bold text-[var(--text-ink)] hover:opacity-90 disabled:opacity-60"
        >
          <Sparkles className="h-4 w-4 text-[var(--amber-hover)]" />
          Try Demo Vendor Account (vendor@hisaab.pk)
        </button>

        <p className="text-center text-sm text-[var(--text-muted)]">
          New vendor?{" "}
          <Link
            href="/register"
            className="font-semibold text-[var(--primary)] underline"
          >
            Create an account
          </Link>
        </p>
      </div>
    </div>
  );
}
