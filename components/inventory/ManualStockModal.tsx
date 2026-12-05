"use client";

import { useEffect, useState } from "react";
import { ArrowDownLeft, ArrowUpRight, Loader2, X } from "lucide-react";
import { formatQuantity } from "@/lib/utils/format";
import { ProductDTO } from "@/types";

interface ManualStockModalProps {
  open: boolean;
  product: ProductDTO | null;
  initialType: "STOCK_ADDITION" | "SALE";
  onClose: () => void;
  onSaved: () => Promise<void> | void;
}

export function ManualStockModal({
  open,
  product,
  initialType,
  onClose,
  onSaved,
}: ManualStockModalProps) {
  const [type, setType] = useState<"STOCK_ADDITION" | "SALE">(initialType);
  const [quantity, setQuantity] = useState("1");
  const [amount, setAmount] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!open) return;
    setType(initialType);
    setQuantity("1");
    setAmount("");
    setError(null);
  }, [open, initialType, product]);

  if (!open || !product) return null;

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setSubmitting(true);
    setError(null);

    try {
      const qty = Number(quantity);
      if (!qty || qty <= 0) {
        throw new Error("Quantity must be greater than 0.");
      }

      const payload: Record<string, unknown> = {
        productId: product.id,
        type,
        quantity: qty,
        unit: product.unit,
      };

      if (amount.trim() !== "") {
        if (type === "STOCK_ADDITION") {
          payload.totalCost = Number(amount);
        } else {
          payload.totalSellingPrice = Number(amount);
        }
      }

      const res = await fetch("/api/inventory/transactions", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });

      const json = await res.json();
      if (!res.ok || !json.ok) {
        throw new Error(json.error || "Could not record transaction.");
      }

      await onSaved();
      onClose();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Transaction failed.");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div
      className="fixed inset-0 z-50 flex items-end justify-center bg-black/50 p-0 sm:items-center sm:p-4"
      role="dialog"
      aria-modal="true"
      aria-labelledby="manual-stock-modal-title"
    >
      <div className="w-full max-w-md rounded-t-2xl bg-white p-5 shadow-xl sm:rounded-2xl sm:p-6">
        <div className="flex items-center justify-between border-b border-stone-200 pb-3">
          <div>
            <h2 id="manual-stock-modal-title" className="text-lg font-bold text-stone-900">
              Update Stock Manually
            </h2>
            <p className="text-xs text-stone-600">
              {product.name} • Current:{" "}
              <strong>{formatQuantity(product.quantity, product.unit)}</strong>
            </p>
          </div>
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

          <div className="grid grid-cols-2 gap-2">
            <button
              type="button"
              onClick={() => setType("STOCK_ADDITION")}
              className={`flex min-h-[48px] items-center justify-center gap-1.5 rounded-xl border text-sm font-bold transition ${
                type === "STOCK_ADDITION"
                  ? "border-emerald-600 bg-emerald-50 text-emerald-900"
                  : "border-stone-200 bg-white text-stone-700"
              }`}
            >
              <ArrowDownLeft className="h-4 w-4" aria-hidden="true" />
              Add Stock
            </button>
            <button
              type="button"
              onClick={() => setType("SALE")}
              className={`flex min-h-[48px] items-center justify-center gap-1.5 rounded-xl border text-sm font-bold transition ${
                type === "SALE"
                  ? "border-sky-600 bg-sky-50 text-sky-900"
                  : "border-stone-200 bg-white text-stone-700"
              }`}
            >
              <ArrowUpRight className="h-4 w-4" aria-hidden="true" />
              Record Sale
            </button>
          </div>

          <div>
            <label className="block text-xs font-semibold uppercase tracking-wide text-stone-600">
              Quantity ({product.unit})
            </label>
            <input
              type="number"
              step="any"
              min="0.01"
              required
              value={quantity}
              onChange={(e) => setQuantity(e.target.value)}
              className="mt-1 min-h-[48px] w-full rounded-xl border border-stone-300 px-3.5 text-base font-bold focus:border-emerald-600 focus:outline-none"
            />
          </div>

          <div>
            <label className="block text-xs font-semibold uppercase tracking-wide text-stone-600">
              {type === "STOCK_ADDITION"
                ? "Total Cost Paid (Rs. optional)"
                : "Total Sale Price (Rs. optional)"}
            </label>
            <input
              type="number"
              min="0"
              step="any"
              value={amount}
              onChange={(e) => setAmount(e.target.value)}
              placeholder="Auto-calculated if left blank"
              className="mt-1 min-h-[46px] w-full rounded-xl border border-stone-300 px-3.5 text-sm font-medium focus:border-emerald-600 focus:outline-none"
            />
          </div>

          <div className="flex gap-3 pt-2">
            <button
              type="submit"
              disabled={submitting}
              className="flex min-h-[48px] flex-1 items-center justify-center gap-2 rounded-xl bg-emerald-700 px-4 text-sm font-bold text-white hover:bg-emerald-800 disabled:opacity-60"
            >
              {submitting && <Loader2 className="h-4 w-4 animate-spin" />}
              {type === "STOCK_ADDITION" ? "Save Stock Addition" : "Save Sale"}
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
