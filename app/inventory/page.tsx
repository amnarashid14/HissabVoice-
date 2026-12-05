import { InventoryClient } from "@/components/inventory/InventoryClient";
import { getActiveVendorUser } from "@/lib/services/demo-user";
import { listProducts } from "@/lib/services/inventory.service";

export const dynamic = "force-dynamic";

export default async function InventoryPage() {
  const user = await getActiveVendorUser();
  const products = await listProducts(user.id);

  return <InventoryClient initialProducts={products} />;
}
