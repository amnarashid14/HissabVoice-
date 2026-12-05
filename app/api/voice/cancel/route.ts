import { NextRequest } from "next/server";
import { getActiveVendorUser } from "@/lib/services/demo-user";
import { cancelVoiceCommand } from "@/lib/services/voice.service";
import { apiError, apiSuccess, handleApiError } from "@/lib/utils/api-response";
import { cancelVoiceCommandSchema } from "@/lib/validations/voice";

export async function POST(request: NextRequest) {
  try {
    const user = await getActiveVendorUser();
    const body = await request.json().catch(() => null);
    if (!body) {
      return apiError("Invalid JSON request body.", 400);
    }

    const parsed = cancelVoiceCommandSchema.parse(body);
    const updated = await cancelVoiceCommand(user.id, parsed.voiceCommandId);

    if (!updated) {
      return apiError("Voice command not found.", 404);
    }

    return apiSuccess({
      voiceCommandId: updated.id,
      status: updated.status,
    });
  } catch (error) {
    return handleApiError(error);
  }
}
