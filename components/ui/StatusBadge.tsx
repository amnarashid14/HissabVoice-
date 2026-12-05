import {
  AlertTriangle,
  ArrowDownLeft,
  ArrowUpRight,
  CheckCircle2,
  Mic,
  PenLine,
  XCircle,
} from "lucide-react";

export function StockStatusBadge({
  quantity,
  lowStockThreshold,
}: {
  quantity: number;
  lowStockThreshold: number;
}) {
  if (quantity <= 0) {
    return (
      <span className="inline-flex items-center gap-1.5 rounded-full border border-red-300 bg-red-50 px-2.5 py-1 text-xs font-semibold text-red-900">
        <XCircle className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
        Out of Stock
      </span>
    );
  }

  if (quantity <= lowStockThreshold) {
    return (
      <span className="inline-flex items-center gap-1.5 rounded-full border border-amber-300 bg-amber-50 px-2.5 py-1 text-xs font-semibold text-amber-950">
        <AlertTriangle className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
        Low Stock
      </span>
    );
  }

  return (
    <span className="inline-flex items-center gap-1.5 rounded-full border border-emerald-300 bg-emerald-50 px-2.5 py-1 text-xs font-semibold text-emerald-950">
      <CheckCircle2 className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
      In Stock
    </span>
  );
}

export function TransactionTypeBadge({
  type,
}: {
  type: "STOCK_ADDITION" | "SALE";
}) {
  if (type === "STOCK_ADDITION") {
    return (
      <span className="inline-flex items-center gap-1 rounded-full border border-emerald-300 bg-emerald-50 px-2.5 py-0.5 text-xs font-semibold text-emerald-950">
        <ArrowDownLeft className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
        Stock Added
      </span>
    );
  }

  return (
    <span className="inline-flex items-center gap-1 rounded-full border border-sky-300 bg-sky-50 px-2.5 py-0.5 text-xs font-semibold text-sky-950">
      <ArrowUpRight className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
      Sale
    </span>
  );
}

export function SourceBadge({ source }: { source: "MANUAL" | "VOICE" }) {
  if (source === "VOICE") {
    return (
      <span className="inline-flex items-center gap-1 rounded-md border border-teal-300 bg-teal-50 px-2 py-0.5 text-xs font-semibold text-teal-950">
        <Mic className="h-3 w-3 shrink-0" aria-hidden="true" />
        Voice
      </span>
    );
  }

  return (
    <span className="inline-flex items-center gap-1 rounded-md border border-stone-300 bg-stone-100 px-2 py-0.5 text-xs font-medium text-stone-700">
      <PenLine className="h-3 w-3 shrink-0" aria-hidden="true" />
      Manual
    </span>
  );
}
