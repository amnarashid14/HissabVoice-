"use client";

import React, { useCallback, useEffect, useState } from "react";
import {
  AlertTriangle,
  Edit3,
  Plus,
  Search,
  Trash2,
  X,
} from "lucide-react";
import { AppShell } from "@/components/AppShell";
import { useApp } from "@/components/AppProvider";
import { SkeletonCard } from "@/components/SkeletonCard";
import { formatPKR, formatQty, UI_COPY } from "@/lib/i18n";
import type { SerializedProduct } from "@/lib/services/product-service";
import { CANONICAL_UNITS, type CanonicalUnit } from "@/lib/units";

export default function StockPage() {
  const { lang, pushToast } = useApp();
  const t = UI_COPY[lang];

  const [products, setProducts] = useState<SerializedProduct[]>([]);
  const [loading, setLoading] = useState(true);
  const [search, setSearch] = useState("");
  const [categoryFilter, setCategoryFilter] = useState("ALL");
  const [lowStockOnly, setLowStockOnly] = useState(false);

  // Add / Edit Product modal
  const [productModalOpen, setProductModalOpen] = useState(false);
  const [editingProduct, setEditingProduct] =
    useState<SerializedProduct | null>(null);
  const [pName, setPName] = useState("");
  const [pAliases, setPAliases] = useState("");
  const [pCategory, setPCategory] = useState("Staples");
  const [pQty, setPQty] = useState("0");
  const [pUnit, setPUnit] = useState<CanonicalUnit>("kg");
  const [pBuy, setPBuy] = useState("0");
  const [pSell, setPSell] = useState("0");
  const [pThresh, setPThresh] = useState("5");
  const [savingProduct, setSavingProduct] = useState(false);

  // Manual Transaction modal
  const [txModalProduct, setTxModalProduct] =
    useState<SerializedProduct | null>(null);
  const [txType, setTxType] = useState<"PURCHASE" | "SALE" | "ADJUSTMENT">(
    "SALE"
  );
  const [txAdjDir, setTxAdjDir] = useState<"ADD" | "SUBTRACT" | "SET">("ADD");
  const [txQty, setTxQty] = useState("1");
  const [txUnit, setTxUnit] = useState<CanonicalUnit>("kg");
  const [txAmount, setTxAmount] = useState("");
  const [txNote, setTxNote] = useState("");
  const [savingTx, setSavingTx] = useState(false);

  const loadProducts = useCallback(async () => {
    try {
      setLoading(true);
      const res = await fetch("/api/products", { cache: "no-store" });
      if (!res.ok) throw new Error("Failed to load products");
      const data = (await res.json()) as { products: SerializedProduct[] };
      setProducts(data.products);
    } catch {
      pushToast("error", "Could not load products");
    } finally {
      setLoading(false);
    }
  }, [pushToast]);

  useEffect(() => {
    void loadProducts();
  }, [loadProducts]);

  const categories = Array.from(
    new Set(products.map((p) => p.category))
  ).sort();

  const filteredProducts = products.filter((p) => {
    if (categoryFilter !== "ALL" && p.category !== categoryFilter) return false;
    if (lowStockOnly && !p.isLowStock) return false;
    if (search.trim()) {
      const q = search.trim().toLowerCase();
      const hit =
        p.name.toLowerCase().includes(q) ||
        p.category.toLowerCase().includes(q) ||
        p.aliases.some((a) => a.toLowerCase().includes(q));
      if (!hit) return false;
    }
    return true;
  });

  function openNewProductModal() {
    setEditingProduct(null);
    setPName("");
    setPAliases("");
    setPCategory("Staples");
    setPQty("0");
    setPUnit("kg");
    setPBuy("0");
    setPSell("0");
    setPThresh("5");
    setProductModalOpen(true);
  }

  function openEditProductModal(product: SerializedProduct) {
    setEditingProduct(product);
    setPName(product.name);
    setPAliases(product.aliases.join(", "));
    setPCategory(product.category);
    setPQty(String(product.quantity));
    setPUnit((product.unit as CanonicalUnit) || "kg");
    setPBuy(String(product.purchasePrice));
    setPSell(String(product.sellingPrice));
    setPThresh(String(product.lowStockThreshold));
    setProductModalOpen(true);
  }

  async function handleSaveProduct(e: React.FormEvent) {
    e.preventDefault();
    setSavingProduct(true);
    try {
      const payload = {
        name: pName.trim(),
        aliases: pAliases
          .split(",")
          .map((a) => a.trim())
          .filter(Boolean),
        category: pCategory.trim() || "General",
        quantity: Number(pQty),
        unit: pUnit,
        purchasePrice: Number(pBuy),
        sellingPrice: Number(pSell),
        lowStockThreshold: Number(pThresh),
      };

      const url = editingProduct
        ? `/api/products/${editingProduct.id}`
        : "/api/products";
      const method = editingProduct ? "PATCH" : "POST";

      const res = await fetch(url, {
        method,
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });

      const data = (await res.json()) as { error?: { message?: string } };
      if (!res.ok) {
        throw new Error(data.error?.message ?? "Save failed");
      }

      setProductModalOpen(false);
      pushToast(
        "success",
        editingProduct ? "Product updated!" : "Product added!"
      );
      await loadProducts();
    } catch (err) {
      pushToast(
        "error",
        err instanceof Error ? err.message : "Could not save product"
      );
    } finally {
      setSavingProduct(false);
    }
  }

  async function handleDeleteProduct(product: SerializedProduct) {
    if (!window.confirm(`Delete "${product.name}"?`)) return;
    try {
      const res = await fetch(`/api/products/${product.id}`, {
        method: "DELETE",
      });
      if (!res.ok) throw new Error("Delete failed");
      pushToast("info", `Deleted ${product.name}`);
      await loadProducts();
    } catch {
      pushToast("error", "Could not delete product");
    }
  }

  function openManualTxModal(
    product: SerializedProduct,
    defaultType: "PURCHASE" | "SALE" | "ADJUSTMENT"
  ) {
    setTxModalProduct(product);
    setTxType(defaultType);
    setTxAdjDir("ADD");
    setTxQty("1");
    setTxUnit((product.unit as CanonicalUnit) || "kg");
    setTxAmount("");
    setTxNote("");
  }

  async function handleSaveManualTx(e: React.FormEvent) {
    e.preventDefault();
    if (!txModalProduct) return;
    setSavingTx(true);
    try {
      const amt = txAmount.trim() ? Number(txAmount) : null;
      const res = await fetch("/api/transactions", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          productId: txModalProduct.id,
          type: txType,
          quantity: Number(txQty),
          unit: txUnit,
          totalCost: txType === "PURCHASE" ? amt : null,
          totalRevenue: txType === "SALE" ? amt : null,
          adjustmentDirection: txType === "ADJUSTMENT" ? txAdjDir : undefined,
          note: txNote.trim() || undefined,
        }),
      });

      const data = (await res.json()) as { error?: { message?: string } };
      if (!res.ok) {
        throw new Error(data.error?.message ?? "Transaction failed");
      }

      setTxModalProduct(null);
      pushToast("success", "Stock updated successfully!");
      await loadProducts();
    } catch (err) {
      pushToast(
        "error",
        err instanceof Error ? err.message : "Could not record transaction"
      );
    } finally {
      setSavingTx(false);
    }
  }

  return (
    <AppShell>
      <div className="space-y-4">
        <div className="flex items-center justify-between gap-3">
          <h2 className="text-xl font-bold">{t.stockPageTitle}</h2>
          <button
            type="button"
            onClick={openNewProductModal}
            className="flex min-h-[48px] items-center gap-1.5 rounded-2xl bg-[var(--primary)] px-4 text-sm font-semibold text-white hover:bg-[var(--primary-hover)]"
          >
            <Plus className="h-5 w-5" />
            <span>{t.addProduct}</span>
          </button>
        </div>

        {/* Search & Filters */}
        <div className="card-surface rounded-3xl p-4 space-y-3">
          <div className="relative">
            <Search className="pointer-events-none absolute left-3.5 top-3.5 h-5 w-5 text-[var(--text-muted)]" />
            <input
              type="search"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder={t.searchPlaceholder}
              className="min-h-[48px] w-full rounded-xl border border-[var(--border-soft)] bg-[var(--bg-page)] pl-11 pr-4 text-base focus:border-[var(--primary)] focus:outline-none"
            />
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <button
              type="button"
              onClick={() => setCategoryFilter("ALL")}
              className={`min-h-[40px] rounded-xl px-3 text-xs font-semibold ${
                categoryFilter === "ALL"
                  ? "bg-[var(--primary)] text-white"
                  : "bg-[var(--bg-muted)] text-[var(--text-ink)]"
              }`}
            >
              {t.allCategories}
            </button>

            {categories.map((cat) => (
              <button
                key={cat}
                type="button"
                onClick={() => setCategoryFilter(cat)}
                className={`min-h-[40px] rounded-xl px-3 text-xs font-semibold ${
                  categoryFilter === cat
                    ? "bg-[var(--primary)] text-white"
                    : "bg-[var(--bg-muted)] text-[var(--text-ink)]"
                }`}
              >
                {cat}
              </button>
            ))}

            <button
              type="button"
              onClick={() => setLowStockOnly((prev) => !prev)}
              className={`min-h-[40px] rounded-xl px-3 text-xs font-semibold ${
                lowStockOnly
                  ? "bg-[var(--coral)] text-white"
                  : "border border-[var(--border-soft)] bg-[var(--bg-card)] text-[var(--coral)]"
              }`}
            >
              {t.lowStockOnly}
            </button>
          </div>
        </div>

        {/* Product List */}
        {loading ? (
          <SkeletonCard rows={4} />
        ) : filteredProducts.length === 0 ? (
          <div className="card-surface rounded-3xl p-8 text-center text-sm text-[var(--text-muted)]">
            No matching products found.
          </div>
        ) : (
          <div className="space-y-3">
            {filteredProducts.map((product) => (
              <div
                key={product.id}
                className={`card-surface rounded-3xl p-4 space-y-3 ${
                  product.isLowStock ? "border-[var(--coral)]" : ""
                }`}
              >
                <div className="flex items-start justify-between gap-3">
                  <div>
                    <div className="flex items-center gap-2">
                      <h3 className="text-base font-bold">{product.name}</h3>
                      {product.isLowStock && (
                        <span className="inline-flex items-center gap-1 rounded-lg bg-[var(--coral-soft)] px-2 py-0.5 text-[11px] font-bold text-[var(--coral)]">
                          <AlertTriangle className="h-3 w-3" />
                          Low
                        </span>
                      )}
                    </div>
                    <p className="text-xs text-[var(--text-muted)]">
                      {product.category} • Buy {formatPKR(product.purchasePrice)} /{" "}
                      Sell {formatPKR(product.sellingPrice)}
                    </p>
                  </div>

                  <div className="text-right">
                    <p
                      className={`text-lg font-extrabold ${
                        product.isLowStock
                          ? "text-[var(--coral)]"
                          : "text-[var(--primary)]"
                      }`}
                    >
                      {formatQty(product.quantity)} {product.unit}
                    </p>
                    <p className="text-[11px] text-[var(--text-muted)]">
                      Alert ≤ {formatQty(product.lowStockThreshold)}{" "}
                      {product.unit}
                    </p>
                  </div>
                </div>

                {/* Quick Manual Controls (Fallback) */}
                <div className="flex flex-wrap items-center gap-2 pt-1">
                  <button
                    type="button"
                    onClick={() => openManualTxModal(product, "PURCHASE")}
                    className="min-h-[44px] flex-1 rounded-xl bg-[var(--primary-soft)] px-3 text-xs font-bold text-[var(--primary)]"
                  >
                    + Stock
                  </button>
                  <button
                    type="button"
                    onClick={() => openManualTxModal(product, "SALE")}
                    className="min-h-[44px] flex-1 rounded-xl bg-[var(--amber-soft)] px-3 text-xs font-bold text-[var(--amber-hover)]"
                  >
                    - Sale
                  </button>
                  <button
                    type="button"
                    onClick={() => openManualTxModal(product, "ADJUSTMENT")}
                    className="min-h-[44px] rounded-xl bg-[var(--bg-muted)] px-3 text-xs font-semibold"
                  >
                    Adjust
                  </button>
                  <button
                    type="button"
                    aria-label={`Edit ${product.name}`}
                    onClick={() => openEditProductModal(product)}
                    className="flex min-h-[44px] min-w-[44px] items-center justify-center rounded-xl border border-[var(--border-soft)]"
                  >
                    <Edit3 className="h-4 w-4" />
                  </button>
                  <button
                    type="button"
                    aria-label={`Delete ${product.name}`}
                    onClick={() => void handleDeleteProduct(product)}
                    className="flex min-h-[44px] min-w-[44px] items-center justify-center rounded-xl border border-[var(--border-soft)] text-[var(--coral)]"
                  >
                    <Trash2 className="h-4 w-4" />
                  </button>
                </div>
              </div>
            ))}
          </div>
        )}
      </div>

      {/* Add/Edit Product Modal */}
      {productModalOpen && (
        <div className="fixed inset-0 z-50 flex items-end justify-center bg-black/50 p-4 sm:items-center">
          <div className="card-surface w-full max-w-md rounded-3xl p-5 space-y-4 max-h-[90vh] overflow-y-auto">
            <div className="flex items-center justify-between">
              <h3 className="text-lg font-bold">
                {editingProduct ? "Edit Product" : "New Product"}
              </h3>
              <button
                type="button"
                onClick={() => setProductModalOpen(false)}
                className="flex min-h-[44px] min-w-[44px] items-center justify-center rounded-xl"
              >
                <X className="h-5 w-5" />
              </button>
            </div>

            <form onSubmit={handleSaveProduct} className="space-y-3">
              <div>
                <label className="mb-1 block text-xs font-semibold">Name</label>
                <input
                  required
                  value={pName}
                  onChange={(e) => setPName(e.target.value)}
                  className="min-h-[48px] w-full rounded-xl border border-[var(--border-soft)] bg-[var(--bg-page)] px-3"
                />
              </div>

              <div>
                <label className="mb-1 block text-xs font-semibold">
                  Urdu / Roman Aliases (comma separated)
                </label>
                <input
                  value={pAliases}
                  onChange={(e) => setPAliases(e.target.value)}
                  placeholder="aata, atta, آٹا"
                  className="min-h-[48px] w-full rounded-xl border border-[var(--border-soft)] bg-[var(--bg-page)] px-3"
                />
              </div>

              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="mb-1 block text-xs font-semibold">
                    Category
                  </label>
                  <input
                    required
                    value={pCategory}
                    onChange={(e) => setPCategory(e.target.value)}
                    className="min-h-[48px] w-full rounded-xl border border-[var(--border-soft)] bg-[var(--bg-page)] px-3"
                  />
                </div>
                <div>
                  <label className="mb-1 block text-xs font-semibold">
                    Unit
                  </label>
                  <select
                    value={pUnit}
                    onChange={(e) => setPUnit(e.target.value as CanonicalUnit)}
                    className="min-h-[48px] w-full rounded-xl border border-[var(--border-soft)] bg-[var(--bg-page)] px-3"
                  >
                    {CANONICAL_UNITS.map((u) => (
                      <option key={u} value={u}>
                        {u}
                      </option>
                    ))}
                  </select>
                </div>
              </div>

              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="mb-1 block text-xs font-semibold">
                    Current Qty
                  </label>
                  <input
                    type="number"
                    step="any"
                    min="0"
                    required
                    value={pQty}
                    onChange={(e) => setPQty(e.target.value)}
                    className="min-h-[48px] w-full rounded-xl border border-[var(--border-soft)] bg-[var(--bg-page)] px-3"
                  />
                </div>
                <div>
                  <label className="mb-1 block text-xs font-semibold">
                    Low Stock Alert
                  </label>
                  <input
                    type="number"
                    step="any"
                    min="0"
                    required
                    value={pThresh}
                    onChange={(e) => setPThresh(e.target.value)}
                    className="min-h-[48px] w-full rounded-xl border border-[var(--border-soft)] bg-[var(--bg-page)] px-3"
                  />
                </div>
              </div>

              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="mb-1 block text-xs font-semibold">
                    Buy Price (PKR)
                  </label>
                  <input
                    type="number"
                    step="any"
                    min="0"
                    required
                    value={pBuy}
                    onChange={(e) => setPBuy(e.target.value)}
                    className="min-h-[48px] w-full rounded-xl border border-[var(--border-soft)] bg-[var(--bg-page)] px-3"
                  />
                </div>
                <div>
                  <label className="mb-1 block text-xs font-semibold">
                    Sell Price (PKR)
                  </label>
                  <input
                    type="number"
                    step="any"
                    min="0"
                    required
                    value={pSell}
                    onChange={(e) => setPSell(e.target.value)}
                    className="min-h-[48px] w-full rounded-xl border border-[var(--border-soft)] bg-[var(--bg-page)] px-3"
                  />
                </div>
              </div>

              <button
                type="submit"
                disabled={savingProduct}
                className="min-h-[48px] w-full rounded-2xl bg-[var(--primary)] font-bold text-white disabled:opacity-60"
              >
                {savingProduct ? "Saving..." : "Save Product"}
              </button>
            </form>
          </div>
        </div>
      )}

      {/* Manual Transaction Modal */}
      {txModalProduct && (
        <div className="fixed inset-0 z-50 flex items-end justify-center bg-black/50 p-4 sm:items-center">
          <div className="card-surface w-full max-w-md rounded-3xl p-5 space-y-4">
            <div className="flex items-center justify-between">
              <div>
                <h3 className="text-lg font-bold">{t.manualEntry}</h3>
                <p className="text-xs text-[var(--text-muted)]">
                  {txModalProduct.name} • In stock:{" "}
                  {formatQty(txModalProduct.quantity)} {txModalProduct.unit}
                </p>
              </div>
              <button
                type="button"
                onClick={() => setTxModalProduct(null)}
                className="flex min-h-[44px] min-w-[44px] items-center justify-center rounded-xl"
              >
                <X className="h-5 w-5" />
              </button>
            </div>

            <form onSubmit={handleSaveManualTx} className="space-y-3">
              <div className="grid grid-cols-3 gap-2">
                {(["PURCHASE", "SALE", "ADJUSTMENT"] as const).map((typeOpt) => (
                  <button
                    key={typeOpt}
                    type="button"
                    onClick={() => setTxType(typeOpt)}
                    className={`min-h-[44px] rounded-xl text-xs font-bold ${
                      txType === typeOpt
                        ? "bg-[var(--primary)] text-white"
                        : "bg-[var(--bg-muted)] text-[var(--text-ink)]"
                    }`}
                  >
                    {typeOpt}
                  </button>
                ))}
              </div>

              {txType === "ADJUSTMENT" && (
                <select
                  value={txAdjDir}
                  onChange={(e) =>
                    setTxAdjDir(e.target.value as "ADD" | "SUBTRACT" | "SET")
                  }
                  className="min-h-[48px] w-full rounded-xl border border-[var(--border-soft)] bg-[var(--bg-page)] px-3 text-sm font-semibold"
                >
                  <option value="ADD">Add to Stock (+)</option>
                  <option value="SUBTRACT">Remove from Stock (-)</option>
                  <option value="SET">Set Exact Stock (=)</option>
                </select>
              )}

              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="mb-1 block text-xs font-semibold">
                    Quantity
                  </label>
                  <input
                    type="number"
                    step="any"
                    min="0"
                    required
                    value={txQty}
                    onChange={(e) => setTxQty(e.target.value)}
                    className="min-h-[48px] w-full rounded-xl border border-[var(--border-soft)] bg-[var(--bg-page)] px-3"
                  />
                </div>
                <div>
                  <label className="mb-1 block text-xs font-semibold">
                    Unit
                  </label>
                  <select
                    value={txUnit}
                    onChange={(e) => setTxUnit(e.target.value as CanonicalUnit)}
                    className="min-h-[48px] w-full rounded-xl border border-[var(--border-soft)] bg-[var(--bg-page)] px-3"
                  >
                    {CANONICAL_UNITS.map((u) => (
                      <option key={u} value={u}>
                        {u}
                      </option>
                    ))}
                  </select>
                </div>
              </div>

              {txType !== "ADJUSTMENT" && (
                <div>
                  <label className="mb-1 block text-xs font-semibold">
                    {txType === "PURCHASE"
                      ? "Total Cost (PKR, optional)"
                      : "Total Revenue (PKR, optional)"}
                  </label>
                  <input
                    type="number"
                    step="any"
                    min="0"
                    value={txAmount}
                    onChange={(e) => setTxAmount(e.target.value)}
                    placeholder="Leave blank for product default rate"
                    className="min-h-[48px] w-full rounded-xl border border-[var(--border-soft)] bg-[var(--bg-page)] px-3"
                  />
                </div>
              )}

              <div>
                <label className="mb-1 block text-xs font-semibold">
                  Note (optional)
                </label>
                <input
                  value={txNote}
                  onChange={(e) => setTxNote(e.target.value)}
                  placeholder="e.g. Wholesale mandi rate"
                  className="min-h-[48px] w-full rounded-xl border border-[var(--border-soft)] bg-[var(--bg-page)] px-3"
                />
              </div>

              <button
                type="submit"
                disabled={savingTx}
                className="min-h-[48px] w-full rounded-2xl bg-[var(--primary)] font-bold text-white disabled:opacity-60"
              >
                {savingTx ? "Saving..." : "Record Transaction"}
              </button>
            </form>
          </div>
        </div>
      )}
    </AppShell>
  );
}
