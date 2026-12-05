"use client";

import { useMemo, useState } from "react";
import { TransactionList } from "@/components/transactions/TransactionList";
import { InventoryTransactionDTO } from "@/types";

export function TransactionsClient({
  initialTransactions,
}: {
  initialTransactions: InventoryTransactionDTO[];
}) {
  const [typeFilter, setTypeFilter] = useState<"ALL" | "STOCK_ADDITION" | "SALE">("ALL");
  const [sourceFilter, setSourceFilter] = useState<"ALL" | "VOICE" | "MANUAL">("ALL");

  const filtered = useMemo(() => {
    return initialTransactions.filter((tx) => {
      if (typeFilter !== "ALL" && tx.type !== typeFilter) return false;
      if (sourceFilter !== "ALL" && tx.source !== sourceFilter) return false;
      return true;
    });
  }, [initialTransactions, typeFilter, sourceFilter]);

  return (
    <div className="space-y-5">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h1 className="text-2xl font-extrabold text-stone-900">
            Stock Movement History
          </h1>
          <p className="text-sm text-stone-600">
            Every stock addition and sale, including original voice transcripts.
          </p>
        </div>

        <div className="flex flex-wrap gap-2">
          <select
            value={typeFilter}
            onChange={(e) =>
              setTypeFilter(e.target.value as "ALL" | "STOCK_ADDITION" | "SALE")
            }
            aria-label="Filter by transaction type"
            className="min-h-[44px] rounded-xl border border-stone-300 bg-white px-3 text-sm font-semibold text-stone-800"
          >
            <option value="ALL">All Types</option>
            <option value="STOCK_ADDITION">Stock Additions</option>
            <option value="SALE">Sales</option>
          </select>

          <select
            value={sourceFilter}
            onChange={(e) =>
              setSourceFilter(e.target.value as "ALL" | "VOICE" | "MANUAL")
            }
            aria-label="Filter by source"
            className="min-h-[44px] rounded-xl border border-stone-300 bg-white px-3 text-sm font-semibold text-stone-800"
          >
            <option value="ALL">Voice &amp; Manual</option>
            <option value="VOICE">Voice Only</option>
            <option value="MANUAL">Manual Only</option>
          </select>
        </div>
      </div>

      <TransactionList transactions={filtered} />
    </div>
  );
}
