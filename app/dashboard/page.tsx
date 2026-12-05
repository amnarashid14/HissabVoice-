import { DashboardClient } from "@/components/dashboard/DashboardClient";
import { getActiveVendorUser } from "@/lib/services/demo-user";
import {
  getInventorySummary,
  listProducts,
} from "@/lib/services/inventory.service";
import { getVoiceProvider } from "@/lib/voice/provider-factory";
import { SAMPLE_VOICE_COMMANDS } from "@/lib/voice/sample-commands";

export const dynamic = "force-dynamic";

export default async function DashboardPage() {
  const user = await getActiveVendorUser();
  const [summary, products] = await Promise.all([
    getInventorySummary(user.id),
    listProducts(user.id),
  ]);
  const { status } = getVoiceProvider();

  return (
    <DashboardClient
      initialSummary={summary}
      initialProducts={products}
      asrStatus={status}
      sampleCommands={SAMPLE_VOICE_COMMANDS}
    />
  );
}
