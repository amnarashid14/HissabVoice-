"use client";

import React, { useCallback, useEffect, useState } from "react";
import { ArrowDownLeft, ArrowUpRight, Mic, Pencil } from "lucide-react";
import { AppShell } from "@/components/AppShell";
import { useApp } from "@/components/AppProvider";
import { SkeletonCard } from "@/components/SkeletonCard";
import { formatPKR, formatQty, UI_COPY } from "@/lib/i18n";
import type { SerializedTransaction } from "@/lib/services/inventory-service";
import type { SerializedProduct } from "@/lib/services/product-service";

export default function HistoryPage() {
  const { lang, pushToast } = useApp();
  const t = UI_COPY[lang];

  const [transactions, setTransactions] = useState<SerializedTransaction[]>([]);
  const [products, setProducts] = useState<SerializedProduct[]>([]);
  const [loading, setLoading] = useState(true);

  const [typeFilter, setTypeFilter] = useState("");
  const [sourceFilter, setSourceFilter] = useState("");
  const [productFilter, setProductFilter] = useState("");
  const [dateFilter, setDateFilter] = useState("");

  const loadData = useCallback(async () => {
    try {
      setLoading(true);
      const params = new URLSearchParams();
      if (typeFilter) params.set("type", typeFilter);
      if (sourceFilter) params.set("source", sourceFilter);
      if (productFilter) params.set("productId", productFilter);
      if (dateFilter) params.set("date", dateFilter);

      const [txRes, prodRes] = await Promise.all([
        fetch(`/api/transactions?${params.toString()}`, { cache: "no-store" }),
        fetch("/api/products", { cache: "no-store" }),
      ]);

      if (!txRes.ok) throw new Error("Failed to load transactions");
      const txData = (await txRes.json()) as {
        transactions: SerializedTransaction[];
      };
      setTransactions(txData.transactions);

      if (prodRes.ok) {
        const prodData = (await prodRes.json()) as {
          products: SerializedProduct[];
        };
        setProducts(prodData.products);
      }
    } catch {
      pushToast("error", "Could not load transaction history");
    } finally {
      setLoading(false);
    }
  }, [typeFilter, sourceFilter, productFilter, dateFilter, pushToast]);

  useEffect(() => {
    void loadData();
  }, [loadData]);

  const totalSales = transactions.reduce(
    (sum, tx) => sum + (tx.type === "SALE" ? tx.totalRevenue ?? 0 : 0),
    0
  );
  const totalPurchases = transactions.reduce(
    (sum, tx) => sum + (tx.type === "PURCHASE" ? tx.totalCost ?? 0 : 0),
    0
  );

  return (
    <AppShell>
      <div className="space-y-4">
        <h2 className="text-xl font-bold">{t.historyTitle}</h2>

        {/* Filtered Summary */}
        <div className="card-surface grid grid-cols-2 gap-3 rounded-3xl p-4">
          <div className="rounded-2xl bg-[var(--success-soft)] p-3">
            <p className="text-xs text-[var(--text-muted)]">Filtered Sales</p>
            <p className="text-lg font-bold text-[var(--success)]">
              {formatPKR(totalSales)}
            </p>
          </div>
          <div className="rounded-2xl bg-[var(--bg-muted)] p-3">
            <p className="text-xs text-[var(--text-muted)]">
              Filtered Purchases
            </p>
            <p className="text-lg font-bold">{formatPKR(totalPurchases)}</p>
          </div>
        </div>

        {/* Filters */}
        <div className="card-surface grid grid-cols-2 gap-2.5 rounded-3xl p-4">
          <select
            aria-label="Filter by transaction type"
            value={typeFilter}
            onChange={(e) => setTypeFilter(e.target.value)}
            className="min-h-[48px] rounded-xl border border-[var(--border-soft)] bg-[var(--bg-page)] px-3 text-sm"
          >
            <option value="">All Types</option>
            <option value="SALE">Sales</option>
            <option value="PURCHASE">Purchases</option>
            <option value="ADJUSTMENT">Adjustments</option>
          </select>

          <select
            aria-label="Filter by source"
            value={sourceFilter}
            onChange={(e) => setSourceFilter(e.target.value)}
            className="min-h-[48px] rounded-xl border border-[var(--border-soft)] bg-[var(--bg-page)] px-3 text-sm"
          >
            <option value="">All Sources</option>
            <option value="VOICE">Voice</option>
            <option value="MANUAL">Manual</option>
          </select>

          <select
            aria-label="Filter by product"
            value={productFilter}
            onChange={(e) => setProductFilter(e.target.value)}
            className="min-h-[48px] rounded-xl border border-[var(--border-soft)] bg-[var(--bg-page)] px-3 text-sm"
          >
            <option value="">All Products</option>
            {products.map((p) => (
              <option key={p.id} value={p.id}>
                {p.name}
              </option>
            ))}
          </select>

          <input
            type="date"
            aria-label="Filter by date"
            value={dateFilter}
            onChange={(e) => setDateFilter(e.target.value)}
            className="min-h-[48px] rounded-xl border border-[var(--border-soft)] bg-[var(--bg-page)] px-3 text-sm"
          />
        </div>

        {/* Transactions List */}
        {loading ? (
          <SkeletonCard rows={5} />
        ) : transactions.length === 0 ? (
          <div className="card-surface rounded-3xl p-8 text-center text-sm text-[var(--text-muted)]">
            {t.noTransactionsYet}
          </div>
        ) : (
          <div className="card-surface divide-y divide-[var(--border-soft)] rounded-3xl px-4">
            {transactions.map((tx) => {
              const isSale = tx.type === "SALE";
              const isPurchase = tx.type === "PURCHASE";
              const amount = isSale
                ? tx.totalRevenue
                : isPurchase
                  ? tx.totalCost
                  : null;
              return (
                <div
                  key={tx.id}
                  className="flex items-center justify-between gap-3 py-3.5"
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
                      <p className="truncate text-sm font-bold">
                        {tx.productName}
                      </p>
                      <div className="flex flex-wrap items-center gap-1.5 text-xs text-[var(--text-muted)]">
                        <span>
                          {tx.type} • {formatQty(tx.quantity)} {tx.unit}
                        </span>
                        <span
                          className={`inline-flex items-center gap-1 rounded-md px-1.5 py-0.5 text-[10px] font-bold ${
                            tx.source === "VOICE"
                              ? "bg-[var(--amber-soft)] text-[var(--amber-hover)]"
                              : "bg-[var(--bg-muted)] text-[var(--text-muted)]"
                          }`}
                        >
                          {tx.source === "VOICE" ? (
                            <Mic className="h-3 w-3" />
                          ) : (
                            <Pencil className="h-3 w-3" />
                          )}
                          {tx.source === "VOICE" ? t.voiceBadge : t.manualBadge}
                        </span>
                      </div>
                      {tx.note && (
                        <p className="truncate text-[11px] italic text-[var(--text-muted)]">
                          {tx.note}
                        </p>
                      )}
                    </div>
                  </div>

                  <div className="text-right shrink-0">
                    <p className="text-sm font-bold">
                      {amount !== null ? formatPKR(amount) : "—"}
                    </p>
                    <p className="text-[11px] text-[var(--text-muted)]">
                      {new Date(tx.createdAt).toLocaleString([], {
                        month: "short",
                        day: "numeric",
                        hour: "2-digit",
                        minute: "2-digit",
                      })}
                    </p>
                  </div>
                </div>
              );
            })}
          </div>
        )}
      </div>
    </AppShell>
  );
}
