"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { History, LayoutDashboard, Package, Store } from "lucide-react";
import { PwaManager } from "@/components/pwa/PwaManager";
import { BRAND_CONFIG } from "@/config/brand";

const NAV_ITEMS = [
  { href: "/dashboard", label: "Dashboard", icon: LayoutDashboard },
  { href: "/inventory", label: "Inventory", icon: Package },
  { href: "/transactions", label: "History", icon: History },
];

export function AppShell({
  children,
  shopName = "Bismillah Kiryana & General Store",
  asrModeLabel,
}: {
  children: React.ReactNode;
  shopName?: string;
  asrModeLabel?: string;
}) {
  const pathname = usePathname();

  const isActive = (href: string) => {
    if (href === "/dashboard" && pathname === "/") return true;
    return pathname === href || pathname.startsWith(`${href}/`);
  };

  return (
    <div className="min-h-screen bg-[#f7f4ee] text-zinc-900 pb-24 md:pb-12">
      <a
        href="#main-content"
        className="sr-only focus:not-sr-only focus:fixed focus:left-4 focus:top-4 focus:z-50 focus:rounded-xl focus:bg-emerald-800 focus:px-4 focus:py-2.5 focus:text-sm focus:font-bold focus:text-white focus:shadow-lg"
      >
        Skip to main content
      </a>

      <PwaManager />

      {/* Top Bar */}
      <header className="sticky top-0 z-30 border-b border-[#e5dfd3] bg-white/95 backdrop-blur">
        <div className="mx-auto flex max-w-6xl items-center justify-between gap-3 px-4 py-3 sm:px-6">
          <Link
            href="/dashboard"
            className="btn-tactile flex items-center gap-3 rounded-xl focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-emerald-700"
          >
            {/* Geometric BolStock brand mark */}
            <svg
              width="42"
              height="42"
              viewBox="0 0 42 42"
              fill="none"
              xmlns="http://www.w3.org/2000/svg"
              aria-hidden="true"
              className="shrink-0 shadow-xs rounded-xl"
            >
              <rect width="42" height="42" rx="11" fill="#15803D" />
              <rect x="17" y="9" width="8" height="14" rx="4" fill="#FFFFFF" />
              <path
                d="M13.5 19.5C13.5 23.6421 16.8579 27 21 27C25.1421 27 28.5 23.6421 28.5 19.5"
                stroke="#FFFFFF"
                strokeWidth="2.2"
                strokeLinecap="round"
              />
              <path
                d="M21 27V32M16.5 32H25.5"
                stroke="#FFFFFF"
                strokeWidth="2.2"
                strokeLinecap="round"
              />
              <rect x="8.5" y="15" width="2.4" height="7" rx="1.2" fill="#FBBF24" />
              <rect x="31.1" y="13" width="2.4" height="10" rx="1.2" fill="#FBBF24" />
            </svg>
            <div>
              <div className="flex items-center gap-2">
                <span className="text-lg font-extrabold tracking-tight text-zinc-900">
                  {BRAND_CONFIG.name}
                </span>
                {asrModeLabel && (
                  <span className="hidden rounded-full border border-emerald-200 bg-emerald-50 px-2.5 py-0.5 text-[11px] font-semibold text-emerald-900 sm:inline-flex">
                    {asrModeLabel}
                  </span>
                )}
              </div>
              <p className="flex items-center gap-1 text-xs font-medium text-zinc-600">
                <Store className="h-3.5 w-3.5 text-emerald-700" aria-hidden="true" />
                <span className="max-w-[180px] truncate sm:max-w-xs">{shopName}</span>
              </p>
            </div>
          </Link>

          {/* Desktop Navigation */}
          <nav className="hidden items-center gap-2 md:flex" aria-label="Main navigation">
            {NAV_ITEMS.map((item) => {
              const Icon = item.icon;
              const active = isActive(item.href);
              return (
                <Link
                  key={item.href}
                  href={item.href}
                  className={`btn-tactile inline-flex min-h-[44px] items-center gap-2 rounded-xl px-4 py-2 text-sm font-semibold focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-emerald-700 ${
                    active
                      ? "bg-emerald-700 text-white shadow-xs"
                      : "text-zinc-700 hover:bg-[#f0ece3]"
                  }`}
                >
                  <Icon className="h-4 w-4" aria-hidden="true" />
                  {item.label}
                </Link>
              );
            })}
          </nav>
        </div>
      </header>

      {/* Main Content */}
      <main id="main-content" className="mx-auto max-w-6xl px-4 py-5 sm:px-6 sm:py-7">
        {children}
      </main>

      {/* Mobile Bottom Navigation (One-hand thumb friendly) */}
      <nav
        className="fixed inset-x-0 bottom-0 z-30 border-t border-[#e5dfd3] bg-white/95 backdrop-blur md:hidden"
        aria-label="Mobile navigation"
      >
        <div className="grid grid-cols-3">
          {NAV_ITEMS.map((item) => {
            const Icon = item.icon;
            const active = isActive(item.href);
            return (
              <Link
                key={item.href}
                href={item.href}
                className={`flex min-h-[62px] flex-col items-center justify-center gap-1 text-xs font-semibold transition ${
                  active
                    ? "border-t-2 border-emerald-700 bg-emerald-50/80 text-emerald-900"
                    : "text-zinc-600 hover:bg-stone-50"
                }`}
              >
                <Icon className="h-5 w-5" aria-hidden="true" />
                <span>{item.label}</span>
              </Link>
            );
          })}
        </div>
      </nav>
    </div>
  );
}
