import { getActiveVendorUser } from "@/lib/services/demo-user";
import { getInventorySummary } from "@/lib/services/inventory.service";
import { apiSuccess, handleApiError } from "@/lib/utils/api-response";

export async function GET() {
  try {
    const user = await getActiveVendorUser();
    const summary = await getInventorySummary(user.id);
    return apiSuccess({ summary });
  } catch (error) {
    return handleApiError(error);
  }
}
