"use client";

import Link from "next/link";
import { useCallback, useState } from "react";
import {
  AlertTriangle,
  ArrowRight,
  Boxes,
  History,
  Package,
  Plus,
  Wallet,
} from "lucide-react";
import { InventoryTable } from "@/components/inventory/InventoryTable";
import { ManualStockModal } from "@/components/inventory/ManualStockModal";
import { ProductFormModal } from "@/components/inventory/ProductFormModal";
import { TransactionList } from "@/components/transactions/TransactionList";
import { VoiceAssistantPanel } from "@/components/voice/VoiceAssistantPanel";
import { formatCurrency, formatQuantity } from "@/lib/utils/format";
import { AsrProviderStatus } from "@/lib/voice/provider-factory";
import {
  InventorySummaryDTO,
  ProductDTO,
  SampleVoiceCommand,
} from "@/types";

interface DashboardClientProps {
  initialSummary: InventorySummaryDTO;
  initialProducts: ProductDTO[];
  asrStatus: AsrProviderStatus;
  sampleCommands: SampleVoiceCommand[];
}

export function DashboardClient({
  initialSummary,
  initialProducts,
  asrStatus,
  sampleCommands,
}: DashboardClientProps) {
  const [summary, setSummary] = useState<InventorySummaryDTO>(initialSummary);
  const [products, setProducts] = useState<ProductDTO[]>(initialProducts);
  const [addProductOpen, setAddProductOpen] = useState(false);
  const [manualModalState, setManualModalState] = useState<{
    open: boolean;
    product: ProductDTO | null;
    type: "STOCK_ADDITION" | "SALE";
  }>({
    open: false,
    product: null,
    type: "STOCK_ADDITION",
  });

  const refreshData = useCallback(async () => {
    const [sumRes, prodRes] = await Promise.all([
      fetch("/api/inventory/summary", { cache: "no-store" }),
      fetch("/api/products", { cache: "no-store" }),
    ]);

    if (sumRes.ok) {
      const sumJson = await sumRes.json();
      if (sumJson.ok) setSummary(sumJson.data.summary);
    }
    if (prodRes.ok) {
      const prodJson = await prodRes.json();
      if (prodJson.ok) setProducts(prodJson.data.products);
    }
  }, []);

  return (
    <div className="space-y-6">
      {/* KPI Summary Strip */}
      <section aria-label="Shop summary" className="enter-once grid grid-cols-2 gap-3 lg:grid-cols-4">
        <div className="rounded-2xl border border-[#e5dfd3] bg-white p-4 shadow-xs">
          <div className="flex items-center justify-between text-zinc-500">
            <span className="text-xs font-semibold uppercase tracking-wide">
              Total Products
            </span>
            <Package className="h-4 w-4 text-emerald-700" aria-hidden="true" />
          </div>
          <p className="font-mono-num mt-2 text-2xl font-bold text-zinc-900">
            {summary.totalProducts}
          </p>
          <p className="mt-0.5 text-xs text-zinc-500">
            Active items in shop
          </p>
        </div>

        <div
          className={`rounded-2xl border p-4 shadow-xs ${
            summary.lowStockCount > 0
              ? "border-amber-300 bg-amber-50/80"
              : "border-[#e5dfd3] bg-white"
          }`}
        >
          <div className="flex items-center justify-between text-zinc-600">
            <span className="text-xs font-semibold uppercase tracking-wide">
              Low-Stock Alerts
            </span>
            <AlertTriangle
              className={`h-4 w-4 ${
                summary.lowStockCount > 0 ? "text-amber-700" : "text-zinc-400"
              }`}
              aria-hidden="true"
            />
          </div>
          <p className="font-mono-num mt-2 text-2xl font-bold text-zinc-900">
            {summary.lowStockCount}
          </p>
          <p className="mt-0.5 text-xs text-zinc-600">
            {summary.outOfStockCount > 0
              ? `${summary.outOfStockCount} out of stock`
              : "Items need restock"}
          </p>
        </div>

        <div className="rounded-2xl border border-[#e5dfd3] bg-white p-4 shadow-xs">
          <div className="flex items-center justify-between text-zinc-500">
            <span className="text-xs font-semibold uppercase tracking-wide">
              Stock Value
            </span>
            <Wallet className="h-4 w-4 text-emerald-700" aria-hidden="true" />
          </div>
          <p className="font-mono-num mt-2 text-2xl font-bold text-zinc-900">
            {formatCurrency(summary.totalInventoryValue)}
          </p>
          <p className="mt-0.5 text-xs text-zinc-500">
            At purchase cost
          </p>
        </div>

        <div className="rounded-2xl border border-[#e5dfd3] bg-white p-4 shadow-xs">
          <div className="flex items-center justify-between text-zinc-500">
            <span className="text-xs font-semibold uppercase tracking-wide">
              Recent Activity
            </span>
            <Boxes className="h-4 w-4 text-sky-700" aria-hidden="true" />
          </div>
          <p className="font-mono-num mt-2 text-2xl font-bold text-zinc-900">
            {summary.recentTransactionsCount}
          </p>
          <p className="mt-0.5 text-xs text-zinc-500">
            Latest stock updates
          </p>
        </div>
      </section>

      {/* Flagship Voice Assistant */}
      <VoiceAssistantPanel
        products={products}
        asrStatus={asrStatus}
        sampleCommands={sampleCommands}
        onInventoryUpdated={refreshData}
      />

      {/* Low-Stock Alert Strip */}
      {summary.lowStockProducts.length > 0 && (
        <section
          aria-label="Low stock alerts"
          className="rounded-2xl border border-amber-300 bg-amber-50 p-4 sm:p-5"
        >
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-2">
              <AlertTriangle className="h-5 w-5 text-amber-800" aria-hidden="true" />
              <h2 className="text-base font-bold text-amber-950">
                Low-Stock Alerts ({summary.lowStockProducts.length})
              </h2>
            </div>
            <Link
              href="/inventory"
              className="inline-flex items-center gap-1 text-xs font-bold text-amber-950 underline-offset-2 hover:underline"
            >
              Manage all stock
              <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
            </Link>
          </div>
          <div className="mt-3 grid gap-2 sm:grid-cols-2 lg:grid-cols-3">
            {summary.lowStockProducts.map((item) => (
              <div
                key={item.id}
                className="flex items-center justify-between gap-2 rounded-xl border border-amber-200 bg-white px-3.5 py-2.5"
              >
                <div className="min-w-0">
                  <p className="truncate text-sm font-bold text-stone-900">
                    {item.name}
                  </p>
                  <p className="text-xs text-amber-900">
                    Left: <strong>{formatQuantity(item.quantity, item.unit)}</strong>{" "}
                    (Alert &le; {item.lowStockThreshold})
                  </p>
                </div>
                <button
                  type="button"
                  onClick={() =>
                    setManualModalState({
                      open: true,
                      product: item,
                      type: "STOCK_ADDITION",
                    })
                  }
                  className="btn-tactile min-h-[40px] shrink-0 rounded-xl bg-amber-100 px-3.5 py-1.5 text-xs font-bold text-amber-950 ring-1 ring-amber-300 hover:bg-amber-200"
                >
                  + Restock
                </button>
              </div>
            ))}
          </div>
        </section>
      )}

      {/* Inventory & Recent Activity Grid */}
      <div className="grid gap-6 lg:grid-cols-3">
        <section className="space-y-3 lg:col-span-2">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h2 className="text-lg font-bold text-stone-900">
              Shop Inventory
            </h2>
            <div className="flex items-center gap-2">
              <button
                type="button"
                onClick={() => setAddProductOpen(true)}
                className="btn-tactile inline-flex min-h-[44px] items-center gap-1.5 rounded-xl bg-emerald-700 px-4 text-xs font-bold text-white hover:bg-emerald-800"
              >
                <Plus className="h-4 w-4" aria-hidden="true" />
                Add Product
              </button>
              <Link
                href="/inventory"
                className="btn-tactile inline-flex min-h-[44px] items-center gap-1 rounded-xl border border-[#e5dfd3] bg-white px-3.5 text-xs font-semibold text-zinc-800 hover:bg-stone-50"
              >
                Full View
                <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
              </Link>
            </div>
          </div>

          <InventoryTable
            products={products}
            compact
            onAddStock={(product) =>
              setManualModalState({
                open: true,
                product,
                type: "STOCK_ADDITION",
              })
            }
            onRecordSale={(product) =>
              setManualModalState({
                open: true,
                product,
                type: "SALE",
              })
            }
          />
        </section>

        <section className="space-y-3">
          <div className="flex items-center justify-between">
            <h2 className="flex items-center gap-2 text-lg font-bold text-stone-900">
              <History className="h-5 w-5 text-emerald-700" aria-hidden="true" />
              Recent Activity
            </h2>
            <Link
              href="/transactions"
              className="text-xs font-bold text-emerald-700 hover:underline"
            >
              View all
            </Link>
          </div>
          <TransactionList transactions={summary.recentTransactions} />
        </section>
      </div>

      <ProductFormModal
        open={addProductOpen}
        onClose={() => setAddProductOpen(false)}
        onSaved={refreshData}
      />

      <ManualStockModal
        open={manualModalState.open}
        product={manualModalState.product}
        initialType={manualModalState.type}
        onClose={() =>
          setManualModalState((prev) => ({ ...prev, open: false }))
        }
        onSaved={refreshData}
      />
    </div>
  );
}
