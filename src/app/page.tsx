"use client";

import React, { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import {
  AlertTriangle,
  ArrowDownLeft,
  ArrowUpRight,
  CheckCircle2,
  Mic,
  Package,
  TrendingUp,
} from "lucide-react";
import { AppShell } from "@/components/AppShell";
import { useApp } from "@/components/AppProvider";
import { SkeletonCard } from "@/components/SkeletonCard";
import { formatPKR, formatQty, UI_COPY } from "@/lib/i18n";
import type { DashboardSummary } from "@/lib/services/dashboard-service";

export default function HomePage() {
  const { lang, setVoiceFallbackNotice } = useApp();
  const t = UI_COPY[lang];
  const [summary, setSummary] = useState<DashboardSummary | null>(null);
  const [loading, setLoading] = useState(true);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const loadDashboard = useCallback(async () => {
    try {
      setLoading(true);
      setErrorMsg(null);
      const res = await fetch("/api/dashboard", { cache: "no-store" });
      if (!res.ok) {
        throw new Error("Could not load dashboard");
      }
      const data = (await res.json()) as {
        summary: DashboardSummary;
        voiceStatus?: { demoMode: boolean; fallbackReason: string | null };
      };
      setSummary(data.summary);
      if (data.voiceStatus) {
        setVoiceFallbackNotice(
          data.voiceStatus.fallbackReason,
          data.voiceStatus.demoMode
        );
      }
    } catch {
      setErrorMsg("Could not load today's hisaab. Please retry.");
    } finally {
      setLoading(false);
    }
  }, [setVoiceFallbackNotice]);

  useEffect(() => {
    void loadDashboard();
  }, [loadDashboard]);

  return (
    <AppShell>
      <div className="space-y-5">
        {/* Prominent Mic CTA */}
        <Link
          href="/mic"
          className="block rounded-3xl bg-[var(--primary)] p-5 text-white shadow-md transition-transform active:scale-[0.99] focus:outline-none focus:ring-2 focus:ring-[var(--amber)]"
        >
          <div className="flex items-center justify-between gap-4">
            <div className="space-y-1">
              <h2 className="text-xl font-bold">{t.micPromptTitle}</h2>
              <p className="text-sm text-white/85">{t.micPromptSub}</p>
            </div>
            <div className="flex h-16 w-16 shrink-0 items-center justify-center rounded-2xl bg-[var(--amber)] text-white shadow-lg">
              <Mic className="h-8 w-8" />
            </div>
          </div>
        </Link>

        {loading ? (
          <div className="space-y-4">
            <SkeletonCard rows={2} />
            <SkeletonCard rows={3} />
          </div>
        ) : errorMsg ? (
          <div className="card-surface rounded-2xl p-5 text-center space-y-3">
            <p className="text-sm font-medium text-[var(--coral)]">{errorMsg}</p>
            <button
              type="button"
              onClick={() => void loadDashboard()}
              className="min-h-[48px] rounded-xl bg-[var(--primary)] px-5 text-sm font-semibold text-white"
            >
              Retry
            </button>
          </div>
        ) : summary ? (
          <>
            {/* Aaj ka Hisaab */}
            <section
              aria-labelledby="aaj-hisaab-heading"
              className="card-surface rounded-3xl p-5 space-y-4"
            >
              <div className="flex items-center justify-between">
                <h2
                  id="aaj-hisaab-heading"
                  className="flex items-center gap-2 text-base font-bold text-[var(--text-ink)]"
                >
                  <TrendingUp className="h-5 w-5 text-[var(--primary)]" />
                  <span>{t.aajKaHisaab}</span>
                </h2>
                <Link
                  href="/history"
                  className="text-xs font-semibold text-[var(--primary)] hover:underline"
                >
                  View all
                </Link>
              </div>

              <div className="grid grid-cols-3 gap-3">
                <div className="rounded-2xl bg-[var(--success-soft)] p-3">
                  <p className="text-xs font-medium text-[var(--text-muted)]">
                    {t.todaySales}
                  </p>
                  <p className="mt-1 text-base font-bold text-[var(--success)]">
                    {formatPKR(summary.todaySalesTotal)}
                  </p>
                  <p className="text-[11px] text-[var(--text-muted)]">
                    {summary.todaySalesCount} tx
                  </p>
                </div>

                <div className="rounded-2xl bg-[var(--bg-muted)] p-3">
                  <p className="text-xs font-medium text-[var(--text-muted)]">
                    {t.todayPurchases}
                  </p>
                  <p className="mt-1 text-base font-bold text-[var(--text-ink)]">
                    {formatPKR(summary.todayPurchasesTotal)}
                  </p>
                  <p className="text-[11px] text-[var(--text-muted)]">
                    {summary.todayPurchasesCount} tx
                  </p>
                </div>

                <div className="rounded-2xl bg-[var(--primary-soft)] p-3">
                  <p className="text-xs font-medium text-[var(--text-muted)]">
                    {t.estimatedProfit}
                  </p>
                  <p className="mt-1 text-base font-bold text-[var(--primary)]">
                    {formatPKR(summary.todayEstimatedProfit)}
                  </p>
                  <p className="text-[11px] text-[var(--text-muted)]">Est.</p>
                </div>
              </div>
            </section>

            {/* Inventory KPI Row */}
            <section className="grid grid-cols-3 gap-3">
              <Link
                href="/stock"
                className="card-surface rounded-2xl p-4 hover:border-[var(--primary)]"
              >
                <Package className="h-5 w-5 text-[var(--primary)]" />
                <p className="mt-2 text-xs text-[var(--text-muted)]">
                  {t.totalProducts}
                </p>
                <p className="text-xl font-bold">{summary.totalProducts}</p>
              </Link>

              <Link
                href="/stock"
                className="card-surface rounded-2xl p-4 hover:border-[var(--primary)]"
              >
                <TrendingUp className="h-5 w-5 text-[var(--primary)]" />
                <p className="mt-2 text-xs text-[var(--text-muted)]">
                  {t.inventoryValue}
                </p>
                <p className="text-lg font-bold">
                  {formatPKR(summary.inventoryCostValue)}
                </p>
              </Link>

              <Link
                href="/stock?lowStock=true"
                className={`card-surface rounded-2xl p-4 ${
                  summary.lowStockCount > 0
                    ? "border-[var(--coral)] bg-[var(--coral-soft)]/50"
                    : ""
                }`}
              >
                <AlertTriangle
                  className={`h-5 w-5 ${
                    summary.lowStockCount > 0
                      ? "text-[var(--coral)]"
                      : "text-[var(--success)]"
                  }`}
                />
                <p className="mt-2 text-xs text-[var(--text-muted)]">
                  {t.lowStock}
                </p>
                <p
                  className={`text-xl font-bold ${
                    summary.lowStockCount > 0
                      ? "text-[var(--coral)]"
                      : "text-[var(--success)]"
                  }`}
                >
                  {summary.lowStockCount}
                </p>
              </Link>
            </section>

            {/* Low Stock Alerts List */}
            <section className="card-surface rounded-3xl p-5 space-y-3">
              <div className="flex items-center justify-between">
                <h2 className="flex items-center gap-2 text-base font-bold">
                  <AlertTriangle className="h-5 w-5 text-[var(--coral)]" />
                  <span>{t.lowStockAlerts}</span>
                </h2>
                <Link
                  href="/stock"
                  className="text-xs font-semibold text-[var(--primary)] hover:underline"
                >
                  Manage Stock
                </Link>
              </div>

              {summary.lowStockProducts.length === 0 ? (
                <div className="flex items-center gap-2 rounded-2xl bg-[var(--success-soft)] px-4 py-3 text-sm font-medium text-[var(--success)]">
                  <CheckCircle2 className="h-5 w-5 shrink-0" />
                  <span>{t.allStockHealthy}</span>
                </div>
              ) : (
                <ul className="space-y-2">
                  {summary.lowStockProducts.map((product) => (
                    <li
                      key={product.id}
                      className="flex items-center justify-between rounded-2xl bg-[var(--coral-soft)] px-4 py-3"
                    >
                      <div>
                        <p className="font-semibold text-[var(--text-ink)]">
                          {product.name}
                        </p>
                        <p className="text-xs text-[var(--text-muted)]">
                          Alert below {formatQty(product.lowStockThreshold)}{" "}
                          {product.unit}
                        </p>
                      </div>
                      <span className="rounded-xl bg-[var(--coral)] px-3 py-1 text-xs font-bold text-white">
                        {formatQty(product.quantity)} {product.unit}
                      </span>
                    </li>
                  ))}
                </ul>
              )}
            </section>

            {/* Recent Activity */}
            <section className="card-surface rounded-3xl p-5 space-y-3">
              <div className="flex items-center justify-between">
                <h2 className="text-base font-bold">{t.recentTransactions}</h2>
                <Link
                  href="/history"
                  className="text-xs font-semibold text-[var(--primary)] hover:underline"
                >
                  See all
                </Link>
              </div>

              {summary.recentTransactions.length === 0 ? (
                <p className="py-4 text-center text-sm text-[var(--text-muted)]">
                  {t.noTransactionsYet}
                </p>
              ) : (
                <ul className="divide-y divide-[var(--border-soft)]">
                  {summary.recentTransactions.map((tx) => {
                    const isSale = tx.type === "SALE";
                    const isPurchase = tx.type === "PURCHASE";
                    const money = isSale
                      ? tx.totalRevenue
                      : isPurchase
                        ? tx.totalCost
                        : null;
                    return (
                      <li
                        key={tx.id}
                        className="flex items-center justify-between gap-3 py-3 first:pt-1 last:pb-1"
                      >
                        <div className="flex items-center gap-3 min-w-0">
                          <div
                            className={`flex h-10 w-10 shrink-0 items-center justify-center rounded-xl ${
                              isSale
                                ? "bg-[var(--success-soft)] text-[var(--success)]"
                                : isPurchase
                                  ? "bg-[var(--primary-soft)] text-[var(--primary)]"
                                  : "bg-[var(--bg-muted)] text-[var(--text-muted)]"
                            }`}
                          >
                            {isSale ? (
                              <ArrowUpRight className="h-5 w-5" />
                            ) : (
                              <ArrowDownLeft className="h-5 w-5" />
                            )}
                          </div>
                          <div className="min-w-0">
                            <p className="truncate text-sm font-semibold">
                              {tx.productName}
                            </p>
                            <div className="flex items-center gap-2 text-xs text-[var(--text-muted)]">
                              <span>
                                {tx.type} • {formatQty(tx.quantity)} {tx.unit}
                              </span>
                              <span
                                className={`rounded-md px-1.5 py-0.5 text-[10px] font-semibold ${
                                  tx.source === "VOICE"
                                    ? "bg-[var(--amber-soft)] text-[var(--amber-hover)]"
                                    : "bg-[var(--bg-muted)] text-[var(--text-muted)]"
                                }`}
                              >
                                {tx.source === "VOICE" ? t.voiceBadge : t.manualBadge}
                              </span>
                            </div>
                          </div>
                        </div>

                        <div className="text-right shrink-0">
                          <p className="text-sm font-bold">
                            {money !== null ? formatPKR(money) : "—"}
                          </p>
                          <p className="text-[11px] text-[var(--text-muted)]">
                            {new Date(tx.createdAt).toLocaleTimeString([], {
                              hour: "2-digit",
                              minute: "2-digit",
                            })}
                          </p>
                        </div>
                      </li>
                    );
                  })}
                </ul>
              )}
            </section>
          </>
        ) : null}
      </div>
    </AppShell>
  );
}
