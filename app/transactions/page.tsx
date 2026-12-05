import { TransactionsClient } from "@/components/transactions/TransactionsClient";
import { getActiveVendorUser } from "@/lib/services/demo-user";
import { listTransactions } from "@/lib/services/inventory.service";

export const dynamic = "force-dynamic";

export default async function TransactionsPage() {
  const user = await getActiveVendorUser();
  const transactions = await listTransactions(user.id, { limit: 100 });

  return <TransactionsClient initialTransactions={transactions} />;
}
