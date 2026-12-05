"use client";

import React, { useState } from "react";
import { useRouter } from "next/navigation";
import { Languages, LogOut, Moon, Save, Sparkles, Sun } from "lucide-react";
import { AppShell } from "@/components/AppShell";
import { useApp } from "@/components/AppProvider";
import { UI_COPY } from "@/lib/i18n";

export default function SettingsPage() {
  const router = useRouter();
  const {
    user,
    setUser,
    lang,
    setLang,
    darkMode,
    toggleDarkMode,
    voiceStatus,
    pushToast,
  } = useApp();
  const t = UI_COPY[lang];

  const [name, setName] = useState(user?.name ?? "");
  const [shopName, setShopName] = useState(user?.shopName ?? "");
  const [saving, setSaving] = useState(false);

  async function handleSaveProfile(e: React.FormEvent) {
    e.preventDefault();
    setSaving(true);
    try {
      const res = await fetch("/api/auth/me", {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ name: name.trim(), shopName: shopName.trim() }),
      });
      const data = (await res.json()) as {
        user?: typeof user;
        error?: { message?: string };
      };
      if (!res.ok || !data.user) {
        throw new Error(data.error?.message ?? "Failed to update profile");
      }
      setUser(data.user);
      pushToast("success", "Shop settings saved!");
    } catch (err) {
      pushToast(
        "error",
        err instanceof Error ? err.message : "Could not save settings"
      );
    } finally {
      setSaving(false);
    }
  }

  async function handleLogout() {
    await fetch("/api/auth/logout", { method: "POST" });
    setUser(null);
    router.replace("/login");
  }

  return (
    <AppShell>
      <div className="space-y-5">
        <h2 className="text-xl font-bold">{t.settingsTitle}</h2>

        <form
          onSubmit={handleSaveProfile}
          className="card-surface rounded-3xl p-5 space-y-4"
        >
          <h3 className="text-base font-bold">Vendor Profile</h3>
          <div>
            <label className="mb-1 block text-xs font-semibold">
              Vendor Name
            </label>
            <input
              required
              value={name}
              onChange={(e) => setName(e.target.value)}
              className="min-h-[48px] w-full rounded-xl border border-[var(--border-soft)] bg-[var(--bg-page)] px-3"
            />
          </div>
          <div>
            <label className="mb-1 block text-xs font-semibold">
              Shop Name
            </label>
            <input
              required
              value={shopName}
              onChange={(e) => setShopName(e.target.value)}
              className="min-h-[48px] w-full rounded-xl border border-[var(--border-soft)] bg-[var(--bg-page)] px-3"
            />
          </div>
          <button
            type="submit"
            disabled={saving}
            className="flex min-h-[48px] w-full items-center justify-center gap-2 rounded-2xl bg-[var(--primary)] font-bold text-white"
          >
            <Save className="h-4 w-4" />
            <span>{saving ? "Saving..." : "Save Profile"}</span>
          </button>
        </form>

        {/* Preferences */}
        <section className="card-surface rounded-3xl p-5 space-y-3">
          <h3 className="text-base font-bold">Preferences</h3>

          <div className="flex items-center justify-between py-2">
            <div className="flex items-center gap-2.5">
              <Languages className="h-5 w-5 text-[var(--primary)]" />
              <span className="text-sm font-semibold">{t.languageLabel}</span>
            </div>
            <div className="flex gap-2">
              <button
                type="button"
                onClick={() => void setLang("en")}
                className={`min-h-[44px] rounded-xl px-3.5 text-xs font-bold ${
                  lang === "en"
                    ? "bg-[var(--primary)] text-white"
                    : "bg-[var(--bg-muted)]"
                }`}
              >
                English
              </button>
              <button
                type="button"
                onClick={() => void setLang("ur")}
                className={`min-h-[44px] rounded-xl px-3.5 text-xs font-bold ${
                  lang === "ur"
                    ? "bg-[var(--primary)] text-white"
                    : "bg-[var(--bg-muted)]"
                }`}
              >
                اردو (RTL)
              </button>
            </div>
          </div>

          <div className="flex items-center justify-between py-2 border-t border-[var(--border-soft)]">
            <div className="flex items-center gap-2.5">
              {darkMode ? (
                <Sun className="h-5 w-5 text-[var(--amber)]" />
              ) : (
                <Moon className="h-5 w-5 text-[var(--primary)]" />
              )}
              <span className="text-sm font-semibold">{t.themeLabel}</span>
            </div>
            <button
              type="button"
              onClick={toggleDarkMode}
              className="min-h-[44px] rounded-xl bg-[var(--bg-muted)] px-4 text-xs font-bold"
            >
              {darkMode ? "Switch to Light" : "Switch to Dark"}
            </button>
          </div>
        </section>

        {/* Voice Engine Status */}
        <section className="card-surface rounded-3xl p-5 space-y-2">
          <div className="flex items-center gap-2">
            <Sparkles className="h-5 w-5 text-[var(--amber)]" />
            <h3 className="text-base font-bold">Voice Engine</h3>
          </div>
          <p className="text-sm">
            Active Provider:{" "}
            <span className="font-bold uppercase">{voiceStatus.provider}</span>{" "}
            {voiceStatus.demoMode
              ? "(DEMO MODE)"
              : voiceStatus.provider === "gemini"
                ? `(${voiceStatus.geminiModel ?? "gemini-3.1-flash-lite"})`
                : "(Browser Speech + Gemini Text)"}
          </p>
          {voiceStatus.fallbackReason && (
            <p className="text-xs text-[var(--text-muted)]">
              {voiceStatus.fallbackReason}
            </p>
          )}
        </section>

        <button
          type="button"
          onClick={() => void handleLogout()}
          className="flex min-h-[52px] w-full items-center justify-center gap-2 rounded-2xl border border-[var(--coral)] bg-[var(--coral-soft)] font-bold text-[var(--coral)]"
        >
          <LogOut className="h-5 w-5" />
          <span>{t.logout}</span>
        </button>
      </div>
    </AppShell>
  );
}
