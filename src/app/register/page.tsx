"use client";

import React, { useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { Lock, Mail, Mic, Store, User } from "lucide-react";
import { useApp } from "@/components/AppProvider";

export default function RegisterPage() {
  const router = useRouter();
  const { refreshUser, pushToast } = useApp();
  const [name, setName] = useState("");
  const [shopName, setShopName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setErrorMsg(null);
    setSubmitting(true);
    try {
      const res = await fetch("/api/auth/register", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ name, shopName, email, password }),
      });
      const data = (await res.json()) as {
        error?: { message?: string };
      };
      if (!res.ok) {
        setErrorMsg(data.error?.message ?? "Registration failed");
        return;
      }
      await refreshUser();
      pushToast("success", "Shop account created! Welcome to Hisaab Voice.");
      router.replace("/");
    } catch {
      setErrorMsg("Network error while creating account");
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <div className="mx-auto flex min-h-screen max-w-md flex-col justify-center px-5 py-10">
      <div className="mb-6 text-center">
        <div className="mx-auto mb-3 flex h-14 w-14 items-center justify-center rounded-2xl bg-[var(--primary)] text-white shadow-md">
          <Mic className="h-7 w-7" />
        </div>
        <h1 className="text-2xl font-bold text-[var(--primary)]">
          Create Vendor Account
        </h1>
      </div>

      <div className="card-surface rounded-3xl p-6 space-y-4">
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
            <label htmlFor="reg-name" className="mb-1 block text-sm font-medium">
              Your Name
            </label>
            <div className="relative">
              <User className="pointer-events-none absolute left-3.5 top-3.5 h-5 w-5 text-[var(--text-muted)]" />
              <input
                id="reg-name"
                type="text"
                required
                value={name}
                onChange={(e) => setName(e.target.value)}
                placeholder="e.g. Bilal Ahmed"
                className="min-h-[48px] w-full rounded-xl border border-[var(--border-soft)] bg-[var(--bg-page)] pl-11 pr-4 text-base focus:border-[var(--primary)] focus:outline-none"
              />
            </div>
          </div>

          <div>
            <label htmlFor="reg-shop" className="mb-1 block text-sm font-medium">
              Shop Name
            </label>
            <div className="relative">
              <Store className="pointer-events-none absolute left-3.5 top-3.5 h-5 w-5 text-[var(--text-muted)]" />
              <input
                id="reg-shop"
                type="text"
                required
                value={shopName}
                onChange={(e) => setShopName(e.target.value)}
                placeholder="e.g. Madina Kiryana Store"
                className="min-h-[48px] w-full rounded-xl border border-[var(--border-soft)] bg-[var(--bg-page)] pl-11 pr-4 text-base focus:border-[var(--primary)] focus:outline-none"
              />
            </div>
          </div>

          <div>
            <label htmlFor="reg-email" className="mb-1 block text-sm font-medium">
              Email
            </label>
            <div className="relative">
              <Mail className="pointer-events-none absolute left-3.5 top-3.5 h-5 w-5 text-[var(--text-muted)]" />
              <input
                id="reg-email"
                type="email"
                required
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                placeholder="you@example.com"
                className="min-h-[48px] w-full rounded-xl border border-[var(--border-soft)] bg-[var(--bg-page)] pl-11 pr-4 text-base focus:border-[var(--primary)] focus:outline-none"
              />
            </div>
          </div>

          <div>
            <label htmlFor="reg-pass" className="mb-1 block text-sm font-medium">
              Password (min 6 characters)
            </label>
            <div className="relative">
              <Lock className="pointer-events-none absolute left-3.5 top-3.5 h-5 w-5 text-[var(--text-muted)]" />
              <input
                id="reg-pass"
                type="password"
                required
                minLength={6}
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
            {submitting ? "Creating Account..." : "Create Account"}
          </button>
        </form>

        <p className="text-center text-sm text-[var(--text-muted)]">
          Already registered?{" "}
          <Link
            href="/login"
            className="font-semibold text-[var(--primary)] underline"
          >
            Sign in
          </Link>
        </p>
      </div>
    </div>
  );
}
