import {
  SourceBadge,
  TransactionTypeBadge,
} from "@/components/ui/StatusBadge";
import {
  containsUrduScript,
  formatCurrency,
  formatQuantity,
  formatRelativeTime,
} from "@/lib/utils/format";
import { InventoryTransactionDTO } from "@/types";

export function TransactionList({
  transactions,
}: {
  transactions: InventoryTransactionDTO[];
}) {
  if (transactions.length === 0) {
    return (
      <div className="rounded-2xl border border-dashed border-stone-300 bg-stone-50 p-6 text-center text-sm text-stone-600">
        No stock movements recorded yet.
      </div>
    );
  }

  return (
    <ul className="divide-y divide-stone-100 rounded-2xl border border-[#e5dfd3] bg-white shadow-xs">
      {transactions.map((tx) => {
        const amount =
          tx.type === "STOCK_ADDITION" ? tx.totalCost : tx.totalSellingPrice;
        const isUrdu = tx.transcript ? containsUrduScript(tx.transcript) : false;

        return (
          <li key={tx.id} className="p-4">
            <div className="flex flex-wrap items-start justify-between gap-2">
              <div>
                <div className="flex flex-wrap items-center gap-2">
                  <span className="font-bold text-stone-900">
                    {tx.productName}
                  </span>
                  <TransactionTypeBadge type={tx.type} />
                  <SourceBadge source={tx.source} />
                </div>
                {tx.transcript && (
                  <p
                    dir={isUrdu ? "rtl" : "ltr"}
                    className={`mt-1.5 text-xs text-stone-600 ${
                      isUrdu ? "urdu-text text-right" : ""
                    }`}
                  >
                    &ldquo;{tx.transcript}&rdquo;
                  </p>
                )}
              </div>

              <div className="text-right">
                <p className="font-mono-num text-sm font-bold text-zinc-900">
                  {tx.type === "STOCK_ADDITION" ? "+" : "-"}
                  {formatQuantity(tx.quantity, tx.unit)}
                </p>
                <div className="mt-0.5 flex items-center justify-end gap-2 text-xs text-zinc-500">
                  {amount !== null && amount > 0 && (
                    <span className="font-mono-num font-semibold text-zinc-700">
                      {formatCurrency(amount)}
                    </span>
                  )}
                  <span>{formatRelativeTime(tx.createdAt)}</span>
                </div>
              </div>
            </div>
          </li>
        );
      })}
    </ul>
  );
}
