"use client";

import { useMemo, useState } from "react";
import {
  AlertTriangle,
  Minus,
  Pencil,
  Plus,
  Search,
  Trash2,
} from "lucide-react";
import { StockStatusBadge } from "@/components/ui/StatusBadge";
import { formatCurrency, formatQuantity } from "@/lib/utils/format";
import { ProductDTO } from "@/types";

interface InventoryTableProps {
  products: ProductDTO[];
  compact?: boolean;
  onAddStock: (product: ProductDTO) => void;
  onRecordSale: (product: ProductDTO) => void;
  onEditProduct?: (product: ProductDTO) => void;
  onDeleteProduct?: (product: ProductDTO) => void;
}

export function InventoryTable({
  products,
  compact = false,
  onAddStock,
  onRecordSale,
  onEditProduct,
  onDeleteProduct,
}: InventoryTableProps) {
  const [search, setSearch] = useState("");
  const [category, setCategory] = useState("ALL");
  const [lowStockOnly, setLowStockOnly] = useState(false);

  const categories = useMemo(() => {
    const unique = Array.from(new Set(products.map((p) => p.category))).sort();
    return ["ALL", ...unique];
  }, [products]);

  const filtered = useMemo(() => {
    const q = search.trim().toLowerCase();
    return products.filter((p) => {
      if (category !== "ALL" && p.category !== category) return false;
      if (lowStockOnly && !p.isLowStock) return false;
      if (!q) return true;
      return (
        p.name.toLowerCase().includes(q) ||
        p.category.toLowerCase().includes(q) ||
        p.aliases.some((a) => a.toLowerCase().includes(q))
      );
    });
  }, [products, search, category, lowStockOnly]);

  return (
    <div className="space-y-4">
      {/* Search & Filters */}
      <div className="flex flex-col gap-2.5 sm:flex-row sm:items-center">
        <div className="relative flex-1">
          <Search
            className="pointer-events-none absolute left-3.5 top-1/2 h-4 w-4 -translate-y-1/2 text-stone-400"
            aria-hidden="true"
          />
          <input
            type="search"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Search products (e.g. aata, آٹا, oil, sugar)..."
            aria-label="Search inventory"
            className="min-h-[46px] w-full rounded-xl border border-stone-300 bg-white pl-10 pr-3.5 text-sm text-stone-900 placeholder:text-stone-500 focus:border-emerald-600 focus:outline-none"
          />
        </div>

        <div className="flex gap-2">
          <select
            value={category}
            onChange={(e) => setCategory(e.target.value)}
            aria-label="Filter by category"
            className="min-h-[46px] flex-1 rounded-xl border border-stone-300 bg-white px-3 text-sm font-medium text-stone-800 focus:border-emerald-600 focus:outline-none sm:flex-none"
          >
            {categories.map((cat) => (
              <option key={cat} value={cat}>
                {cat === "ALL" ? "All Categories" : cat}
              </option>
            ))}
          </select>

          <button
            type="button"
            onClick={() => setLowStockOnly((v) => !v)}
            className={`inline-flex min-h-[46px] items-center gap-1.5 rounded-xl border px-3.5 text-sm font-semibold transition ${
              lowStockOnly
                ? "border-amber-500 bg-amber-100 text-amber-950"
                : "border-stone-300 bg-white text-stone-700 hover:bg-stone-50"
            }`}
          >
            <AlertTriangle className="h-4 w-4 shrink-0" aria-hidden="true" />
            Low Stock
          </button>
        </div>
      </div>

      {filtered.length === 0 ? (
        <div className="rounded-2xl border border-dashed border-stone-300 bg-stone-50 p-8 text-center">
          <p className="text-sm font-semibold text-stone-700">
            No products match your filter.
          </p>
          <p className="mt-1 text-xs text-stone-500">
            Try clearing the search box or adding a new product.
          </p>
        </div>
      ) : (
        <>
          {/* Mobile Cards */}
          <div className="grid gap-3 md:hidden">
            {filtered.map((product) => (
              <div
                key={product.id}
                className="rounded-2xl border border-[#e5dfd3] bg-white p-4 shadow-xs"
              >
                <div className="flex items-start justify-between gap-2">
                  <div>
                    <h3 className="text-base font-bold text-zinc-900">
                      {product.name}
                    </h3>
                    <p className="text-xs text-zinc-500">{product.category}</p>
                  </div>
                  <StockStatusBadge
                    quantity={product.quantity}
                    lowStockThreshold={product.lowStockThreshold}
                  />
                </div>

                <div className="mt-3 grid grid-cols-3 gap-2 rounded-xl bg-[#faf8f4] p-2.5 text-xs">
                  <div>
                    <span className="block text-zinc-500">Stock</span>
                    <span className="font-mono-num text-sm font-bold text-zinc-900">
                      {formatQuantity(product.quantity, product.unit)}
                    </span>
                  </div>
                  <div>
                    <span className="block text-zinc-500">Sell Price</span>
                    <span className="font-mono-num font-semibold text-zinc-900">
                      {formatCurrency(product.sellingPrice)}
                    </span>
                  </div>
                  <div>
                    <span className="block text-zinc-500">Alert At</span>
                    <span className="font-mono-num font-semibold text-zinc-900">
                      {formatQuantity(product.lowStockThreshold, product.unit)}
                    </span>
                  </div>
                </div>

                <div className="mt-3 flex flex-wrap gap-2">
                  <button
                    type="button"
                    onClick={() => onAddStock(product)}
                    className="btn-tactile flex min-h-[44px] flex-1 items-center justify-center gap-1 rounded-xl bg-emerald-50 px-3 text-xs font-bold text-emerald-950 ring-1 ring-emerald-300 hover:bg-emerald-100"
                  >
                    <Plus className="h-4 w-4" aria-hidden="true" />
                    Add
                  </button>
                  <button
                    type="button"
                    onClick={() => onRecordSale(product)}
                    className="btn-tactile flex min-h-[44px] flex-1 items-center justify-center gap-1 rounded-xl bg-sky-50 px-3 text-xs font-bold text-sky-950 ring-1 ring-sky-300 hover:bg-sky-100"
                  >
                    <Minus className="h-4 w-4" aria-hidden="true" />
                    Sale
                  </button>
                  {!compact && onEditProduct && (
                    <button
                      type="button"
                      onClick={() => onEditProduct(product)}
                      aria-label={`Edit ${product.name}`}
                      className="btn-tactile flex min-h-[44px] min-w-[44px] items-center justify-center rounded-xl border border-[#e5dfd3] px-3 text-zinc-700 hover:bg-stone-100"
                    >
                      <Pencil className="h-4 w-4" />
                    </button>
                  )}
                  {!compact && onDeleteProduct && (
                    <button
                      type="button"
                      onClick={() => onDeleteProduct(product)}
                      aria-label={`Delete ${product.name}`}
                      className="btn-tactile flex min-h-[44px] min-w-[44px] items-center justify-center rounded-xl border border-red-200 px-3 text-red-700 hover:bg-red-50"
                    >
                      <Trash2 className="h-4 w-4" />
                    </button>
                  )}
                </div>
              </div>
            ))}
          </div>

          {/* Desktop Table */}
          <div className="hidden overflow-x-auto rounded-2xl border border-[#e5dfd3] bg-white shadow-xs md:block">
            <table className="w-full border-collapse text-left text-sm">
              <thead>
                <tr className="border-b border-[#e5dfd3] bg-[#faf8f4] text-xs font-semibold uppercase tracking-wide text-zinc-600">
                  <th className="px-4 py-3">Product</th>
                  <th className="px-4 py-3">Category</th>
                  <th className="px-4 py-3">Stock</th>
                  {!compact && <th className="px-4 py-3">Cost / Unit</th>}
                  <th className="px-4 py-3">Sell Price</th>
                  <th className="px-4 py-3">Status</th>
                  <th className="px-4 py-3 text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-stone-100">
                {filtered.map((product) => (
                  <tr key={product.id} className="hover:bg-[#faf8f4]">
                    <td className="px-4 py-3.5">
                      <div className="font-bold text-zinc-900">{product.name}</div>
                      {!compact && product.aliases.length > 0 && (
                        <div className="text-xs text-zinc-500">
                          {product.aliases.slice(0, 4).join(", ")}
                        </div>
                      )}
                    </td>
                    <td className="px-4 py-3.5 text-zinc-600">{product.category}</td>
                    <td className="font-mono-num px-4 py-3.5 font-bold text-zinc-900">
                      {formatQuantity(product.quantity, product.unit)}
                    </td>
                    {!compact && (
                      <td className="font-mono-num px-4 py-3.5 text-zinc-700">
                        {formatCurrency(product.purchaseCost)}
                      </td>
                    )}
                    <td className="font-mono-num px-4 py-3.5 font-medium text-zinc-900">
                      {formatCurrency(product.sellingPrice)}
                    </td>
                    <td className="px-4 py-3.5">
                      <StockStatusBadge
                        quantity={product.quantity}
                        lowStockThreshold={product.lowStockThreshold}
                      />
                    </td>
                    <td className="px-4 py-3.5">
                      <div className="flex items-center justify-end gap-1.5">
                        <button
                          type="button"
                          onClick={() => onAddStock(product)}
                          className="inline-flex min-h-[36px] items-center gap-1 rounded-lg bg-emerald-50 px-2.5 text-xs font-bold text-emerald-900 ring-1 ring-emerald-300 hover:bg-emerald-100"
                        >
                          <Plus className="h-3.5 w-3.5" aria-hidden="true" />
                          Stock
                        </button>
                        <button
                          type="button"
                          onClick={() => onRecordSale(product)}
                          className="inline-flex min-h-[36px] items-center gap-1 rounded-lg bg-sky-50 px-2.5 text-xs font-bold text-sky-900 ring-1 ring-sky-300 hover:bg-sky-100"
                        >
                          <Minus className="h-3.5 w-3.5" aria-hidden="true" />
                          Sale
                        </button>
                        {!compact && onEditProduct && (
                          <button
                            type="button"
                            onClick={() => onEditProduct(product)}
                            aria-label={`Edit ${product.name}`}
                            className="flex h-9 w-9 items-center justify-center rounded-lg border border-stone-200 text-stone-700 hover:bg-stone-100"
                          >
                            <Pencil className="h-4 w-4" />
                          </button>
                        )}
                        {!compact && onDeleteProduct && (
                          <button
                            type="button"
                            onClick={() => onDeleteProduct(product)}
                            aria-label={`Delete ${product.name}`}
                            className="flex h-9 w-9 items-center justify-center rounded-lg border border-red-200 text-red-700 hover:bg-red-50"
                          >
                            <Trash2 className="h-4 w-4" />
                          </button>
                        )}
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </>
      )}
    </div>
  );
}
