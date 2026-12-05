"use client";

import React from "react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import {
  History,
  Home,
  Languages,
  Mic,
  Moon,
  Package,
  Settings,
  Sun,
  AlertCircle,
} from "lucide-react";
import { UI_COPY } from "@/lib/i18n";
import { useApp } from "./AppProvider";

export function AppShell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const router = useRouter();
  const { user, loadingUser, voiceStatus, lang, setLang, darkMode, toggleDarkMode } =
    useApp();
  const t = UI_COPY[lang];

  React.useEffect(() => {
    if (!loadingUser && !user) {
      router.replace("/login");
    }
  }, [loadingUser, user, router]);

  if (loadingUser || !user) {
    return (
      <div className="mx-auto max-w-2xl px-4 py-10 space-y-4">
        <div className="h-14 rounded-2xl bg-[var(--bg-muted)] animate-pulse" />
        <div className="h-36 rounded-2xl bg-[var(--bg-muted)] animate-pulse" />
        <div className="h-48 rounded-2xl bg-[var(--bg-muted)] animate-pulse" />
      </div>
    );
  }

  const navItems = [
    { href: "/", label: t.navHome, icon: Home },
    { href: "/stock", label: t.navStock, icon: Package },
    { href: "/mic", label: t.navMic, icon: Mic, isCenterMic: true },
    { href: "/history", label: t.navHistory, icon: History },
    { href: "/settings", label: t.navSettings, icon: Settings },
  ];

  return (
    <div className="min-h-screen pb-28">
      {/* Sticky Top Bar */}
      <header className="sticky top-0 z-30 border-b border-[var(--border-soft)] bg-[var(--bg-page)]/95 backdrop-blur">
        <div className="mx-auto flex max-w-2xl items-center justify-between px-4 py-3">
          <div className="min-w-0">
            <h1 className="truncate text-lg font-bold text-[var(--primary)]">
              {t.appName}
            </h1>
            <p className="truncate text-xs text-[var(--text-muted)]">
              {user.shopName}
            </p>
          </div>

          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={() => void setLang(lang === "en" ? "ur" : "en")}
              aria-label="Toggle Urdu or English language"
              className="flex min-h-[44px] items-center gap-1.5 rounded-xl border border-[var(--border-soft)] bg-[var(--bg-card)] px-3 text-sm font-semibold text-[var(--text-ink)] hover:bg-[var(--bg-muted)] focus:outline-none focus:ring-2 focus:ring-[var(--primary)]"
            >
              <Languages className="h-4 w-4 text-[var(--primary)]" />
              <span>{lang === "en" ? "اردو" : "EN"}</span>
            </button>

            <button
              type="button"
              onClick={toggleDarkMode}
              aria-label="Toggle dark mode"
              className="flex min-h-[44px] min-w-[44px] items-center justify-center rounded-xl border border-[var(--border-soft)] bg-[var(--bg-card)] text-[var(--text-ink)] hover:bg-[var(--bg-muted)] focus:outline-none focus:ring-2 focus:ring-[var(--primary)]"
            >
              {darkMode ? (
                <Sun className="h-5 w-5 text-[var(--amber)]" />
              ) : (
                <Moon className="h-5 w-5 text-[var(--primary)]" />
              )}
            </button>
          </div>
        </div>

        {/* Demo / Fallback Banner */}
        {(voiceStatus.demoMode || voiceStatus.fallbackReason) && (
          <div className="border-t border-[var(--amber)]/30 bg-[var(--amber-soft)] px-4 py-1.5 text-center text-xs font-medium text-[var(--text-ink)]">
            <span className="inline-flex items-center gap-1.5">
              <AlertCircle className="h-3.5 w-3.5 text-[var(--amber-hover)] shrink-0" />
              <span>
                {voiceStatus.fallbackReason
                  ? voiceStatus.demoMode
                    ? `DEMO MODE: ${voiceStatus.fallbackReason}`
                    : voiceStatus.fallbackReason
                  : t.demoModeBanner}
              </span>
            </span>
          </div>
        )}
      </header>

      {/* Main Content */}
      <main className="mx-auto max-w-2xl px-4 py-5">{children}</main>

      {/* Mobile-first Bottom Navigation */}
      <nav
        aria-label="Primary navigation"
        className="fixed bottom-0 left-0 right-0 z-40 border-t border-[var(--border-soft)] bg-[var(--bg-card)]/95 backdrop-blur"
      >
        <div className="mx-auto flex max-w-2xl items-center justify-around px-2 py-2">
          {navItems.map((item) => {
            const active = pathname === item.href;
            const Icon = item.icon;
            if (item.isCenterMic) {
              return (
                <Link
                  key={item.href}
                  href={item.href}
                  aria-label={item.label}
                  className={`flex min-h-[56px] min-w-[64px] -mt-5 flex-col items-center justify-center rounded-2xl px-4 py-2 font-semibold text-white shadow-lg transition-transform active:scale-95 focus:outline-none focus:ring-2 focus:ring-[var(--amber)] ${
                    active
                      ? "bg-[var(--amber-hover)]"
                      : "bg-[var(--amber)] hover:bg-[var(--amber-hover)]"
                  }`}
                >
                  <Icon className="h-6 w-6" />
                  <span className="mt-0.5 text-[11px]">{item.label}</span>
                </Link>
              );
            }

            return (
              <Link
                key={item.href}
                href={item.href}
                className={`flex min-h-[48px] min-w-[56px] flex-col items-center justify-center rounded-xl px-3 py-1 text-xs font-medium transition-colors focus:outline-none focus:ring-2 focus:ring-[var(--primary)] ${
                  active
                    ? "text-[var(--primary)] bg-[var(--primary-soft)] font-semibold"
                    : "text-[var(--text-muted)] hover:text-[var(--text-ink)]"
                }`}
              >
                <Icon className="h-5 w-5" />
                <span className="mt-1">{item.label}</span>
              </Link>
            );
          })}
        </div>
      </nav>
    </div>
  );
}
