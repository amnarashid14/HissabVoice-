import { NextRequest } from "next/server";
import { getActiveVendorUser } from "@/lib/services/demo-user";
import { confirmVoiceAction } from "@/lib/services/voice.service";
import { apiError, apiSuccess, handleApiError } from "@/lib/utils/api-response";
import { confirmVoiceActionSchema } from "@/lib/validations/voice";

export async function POST(request: NextRequest) {
  try {
    const user = await getActiveVendorUser();
    const body = await request.json().catch(() => null);
    if (!body) {
      return apiError("Invalid JSON request body.", 400);
    }

    const parsed = confirmVoiceActionSchema.parse(body);
    const result = await confirmVoiceAction(user.id, parsed);

    return apiSuccess(result);
  } catch (error) {
    return handleApiError(error);
  }
}
