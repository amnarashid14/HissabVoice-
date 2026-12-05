"use client";

import { useEffect, useState } from "react";
import { Loader2, X } from "lucide-react";
import { STANDARD_UNITS } from "@/lib/utils/units";
import { ProductDTO } from "@/types";

interface ProductFormModalProps {
  open: boolean;
  product?: ProductDTO | null;
  onClose: () => void;
  onSaved: () => Promise<void> | void;
}

const DEFAULT_CATEGORIES = [
  "Grains & Flour",
  "Staples",
  "Oils & Ghee",
  "Dairy & Eggs",
  "Pulses",
  "Beverages",
  "Spices",
  "Snacks",
  "General",
];

export function ProductFormModal({
  open,
  product,
  onClose,
  onSaved,
}: ProductFormModalProps) {
  const isEditing = Boolean(product);
  const [name, setName] = useState("");
  const [aliasesText, setAliasesText] = useState("");
  const [category, setCategory] = useState("General");
  const [quantity, setQuantity] = useState("0");
  const [unit, setUnit] = useState("kg");
  const [purchaseCost, setPurchaseCost] = useState("0");
  const [sellingPrice, setSellingPrice] = useState("0");
  const [lowStockThreshold, setLowStockThreshold] = useState("5");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!open) return;
    if (product) {
      setName(product.name);
      setAliasesText(product.aliases.join(", "));
      setCategory(product.category);
      setQuantity(String(product.quantity));
      setUnit(product.unit);
      setPurchaseCost(String(product.purchaseCost));
      setSellingPrice(String(product.sellingPrice));
      setLowStockThreshold(String(product.lowStockThreshold));
    } else {
      setName("");
      setAliasesText("");
      setCategory("General");
      setQuantity("0");
      setUnit("kg");
      setPurchaseCost("0");
      setSellingPrice("0");
      setLowStockThreshold("5");
    }
    setError(null);
  }, [open, product]);

  if (!open) return null;

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setSubmitting(true);
    setError(null);

    try {
      const aliases = aliasesText
        .split(",")
        .map((a) => a.trim())
        .filter(Boolean);

      const payload = {
        name: name.trim(),
        aliases,
        category: category.trim() || "General",
        quantity: Number(quantity),
        unit,
        purchaseCost: Number(purchaseCost),
        sellingPrice: Number(sellingPrice),
        lowStockThreshold: Number(lowStockThreshold),
      };

      const res = await fetch(
        isEditing && product ? `/api/products/${product.id}` : "/api/products",
        {
          method: isEditing ? "PATCH" : "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(payload),
        }
      );

      const json = await res.json();
      if (!res.ok || !json.ok) {
        throw new Error(json.error || "Failed to save product.");
      }

      await onSaved();
      onClose();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not save product.");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div
      className="fixed inset-0 z-50 flex items-end justify-center bg-black/50 p-0 sm:items-center sm:p-4"
      role="dialog"
      aria-modal="true"
      aria-labelledby="product-modal-title"
    >
      <div className="max-h-[92vh] w-full max-w-lg overflow-y-auto rounded-t-2xl bg-white p-5 shadow-xl sm:rounded-2xl sm:p-6">
        <div className="flex items-center justify-between border-b border-stone-200 pb-3">
          <h2 id="product-modal-title" className="text-lg font-bold text-stone-900">
            {isEditing ? "Edit Product" : "Add New Product"}
          </h2>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close modal"
            className="flex h-10 w-10 items-center justify-center rounded-xl text-stone-500 hover:bg-stone-100"
          >
            <X className="h-5 w-5" />
          </button>
        </div>

        <form onSubmit={handleSubmit} className="mt-4 space-y-4">
          {error && (
            <div className="rounded-xl border border-red-300 bg-red-50 px-3.5 py-2.5 text-sm font-medium text-red-900">
              {error}
            </div>
          )}

          <div>
            <label className="block text-xs font-semibold uppercase tracking-wide text-stone-600">
              Product Name *
            </label>
            <input
              type="text"
              required
              value={name}
              onChange={(e) => setName(e.target.value)}
              placeholder="e.g., Aata (Chakki Flour)"
              className="mt-1 min-h-[46px] w-full rounded-xl border border-stone-300 px-3.5 text-sm font-medium focus:border-emerald-600 focus:outline-none"
            />
          </div>

          <div>
            <label className="block text-xs font-semibold uppercase tracking-wide text-stone-600">
              Voice Aliases (Urdu / Roman Urdu / English, comma-separated)
            </label>
            <input
              type="text"
              value={aliasesText}
              onChange={(e) => setAliasesText(e.target.value)}
              placeholder="e.g., aata, flour, آٹا"
              className="mt-1 min-h-[44px] w-full rounded-xl border border-stone-300 px-3.5 text-sm focus:border-emerald-600 focus:outline-none"
            />
          </div>

          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="block text-xs font-semibold uppercase tracking-wide text-stone-600">
                Category
              </label>
              <select
                value={
                  DEFAULT_CATEGORIES.includes(category) ? category : "General"
                }
                onChange={(e) => setCategory(e.target.value)}
                className="mt-1 min-h-[46px] w-full rounded-xl border border-stone-300 bg-white px-3 text-sm font-medium focus:border-emerald-600 focus:outline-none"
              >
                {DEFAULT_CATEGORIES.map((cat) => (
                  <option key={cat} value={cat}>
                    {cat}
                  </option>
                ))}
              </select>
            </div>

            <div>
              <label className="block text-xs font-semibold uppercase tracking-wide text-stone-600">
                Unit
              </label>
              <select
                value={unit}
                onChange={(e) => setUnit(e.target.value)}
                className="mt-1 min-h-[46px] w-full rounded-xl border border-stone-300 bg-white px-3 text-sm font-medium focus:border-emerald-600 focus:outline-none"
              >
                {STANDARD_UNITS.map((u) => (
                  <option key={u} value={u}>
                    {u}
                  </option>
                ))}
              </select>
            </div>
          </div>

          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="block text-xs font-semibold uppercase tracking-wide text-stone-600">
                Current Stock ({unit})
              </label>
              <input
                type="number"
                step="any"
                min="0"
                required
                value={quantity}
                onChange={(e) => setQuantity(e.target.value)}
                className="mt-1 min-h-[46px] w-full rounded-xl border border-stone-300 px-3.5 text-sm font-semibold focus:border-emerald-600 focus:outline-none"
              />
            </div>

            <div>
              <label className="block text-xs font-semibold uppercase tracking-wide text-stone-600">
                Low-Stock Alert At ({unit})
              </label>
              <input
                type="number"
                step="any"
                min="0"
                required
                value={lowStockThreshold}
                onChange={(e) => setLowStockThreshold(e.target.value)}
                className="mt-1 min-h-[46px] w-full rounded-xl border border-stone-300 px-3.5 text-sm font-semibold focus:border-emerald-600 focus:outline-none"
              />
            </div>
          </div>

          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="block text-xs font-semibold uppercase tracking-wide text-stone-600">
                Purchase Cost / {unit} (Rs.)
              </label>
              <input
                type="number"
                step="any"
                min="0"
                required
                value={purchaseCost}
                onChange={(e) => setPurchaseCost(e.target.value)}
                className="mt-1 min-h-[46px] w-full rounded-xl border border-stone-300 px-3.5 text-sm font-semibold focus:border-emerald-600 focus:outline-none"
              />
            </div>

            <div>
              <label className="block text-xs font-semibold uppercase tracking-wide text-stone-600">
                Selling Price / {unit} (Rs.)
              </label>
              <input
                type="number"
                step="any"
                min="0"
                required
                value={sellingPrice}
                onChange={(e) => setSellingPrice(e.target.value)}
                className="mt-1 min-h-[46px] w-full rounded-xl border border-stone-300 px-3.5 text-sm font-semibold focus:border-emerald-600 focus:outline-none"
              />
            </div>
          </div>

          <div className="flex gap-3 pt-2">
            <button
              type="submit"
              disabled={submitting}
              className="flex min-h-[48px] flex-1 items-center justify-center gap-2 rounded-xl bg-emerald-700 px-4 text-sm font-bold text-white hover:bg-emerald-800 disabled:opacity-60"
            >
              {submitting && <Loader2 className="h-4 w-4 animate-spin" />}
              {isEditing ? "Save Changes" : "Add Product"}
            </button>
            <button
              type="button"
              onClick={onClose}
              className="min-h-[48px] rounded-xl border border-stone-300 px-4 text-sm font-semibold text-stone-700 hover:bg-stone-100"
            >
              Cancel
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}
