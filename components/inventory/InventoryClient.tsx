"use client";

import { useCallback, useState } from "react";
import { Plus } from "lucide-react";
import { InventoryTable } from "@/components/inventory/InventoryTable";
import { ManualStockModal } from "@/components/inventory/ManualStockModal";
import { ProductFormModal } from "@/components/inventory/ProductFormModal";
import { ProductDTO } from "@/types";

export function InventoryClient({
  initialProducts,
}: {
  initialProducts: ProductDTO[];
}) {
  const [products, setProducts] = useState<ProductDTO[]>(initialProducts);
  const [formOpen, setFormOpen] = useState(false);
  const [editingProduct, setEditingProduct] = useState<ProductDTO | null>(null);
  const [manualModalState, setManualModalState] = useState<{
    open: boolean;
    product: ProductDTO | null;
    type: "STOCK_ADDITION" | "SALE";
  }>({
    open: false,
    product: null,
    type: "STOCK_ADDITION",
  });
  const [feedback, setFeedback] = useState<string | null>(null);

  const refreshProducts = useCallback(async () => {
    const res = await fetch("/api/products", { cache: "no-store" });
    if (res.ok) {
      const json = await res.json();
      if (json.ok) setProducts(json.data.products);
    }
  }, []);

  const handleDelete = async (product: ProductDTO) => {
    const confirmed = window.confirm(
      `Delete "${product.name}" and its transaction history?`
    );
    if (!confirmed) return;

    const res = await fetch(`/api/products/${product.id}`, {
      method: "DELETE",
    });
    if (res.ok) {
      setFeedback(`Deleted "${product.name}".`);
      await refreshProducts();
    }
  };

  return (
    <div className="space-y-5">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h1 className="text-2xl font-extrabold text-stone-900">
            Inventory Catalog
          </h1>
          <p className="text-sm text-stone-600">
            Add, edit, search, or manually update stock quantities and alert thresholds.
          </p>
        </div>
        <button
          type="button"
          onClick={() => {
            setEditingProduct(null);
            setFormOpen(true);
          }}
          className="inline-flex min-h-[48px] items-center justify-center gap-2 rounded-xl bg-emerald-700 px-5 text-sm font-bold text-white shadow-sm hover:bg-emerald-800"
        >
          <Plus className="h-5 w-5" aria-hidden="true" />
          Add New Product
        </button>
      </div>

      {feedback && (
        <div className="rounded-xl border border-emerald-300 bg-emerald-50 px-4 py-3 text-sm font-semibold text-emerald-900">
          {feedback}
        </div>
      )}

      <InventoryTable
        products={products}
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
        onEditProduct={(product) => {
          setEditingProduct(product);
          setFormOpen(true);
        }}
        onDeleteProduct={handleDelete}
      />

      <ProductFormModal
        open={formOpen}
        product={editingProduct}
        onClose={() => setFormOpen(false)}
        onSaved={refreshProducts}
      />

      <ManualStockModal
        open={manualModalState.open}
        product={manualModalState.product}
        initialType={manualModalState.type}
        onClose={() =>
          setManualModalState((prev) => ({ ...prev, open: false }))
        }
        onSaved={refreshProducts}
      />
    </div>
  );
}
