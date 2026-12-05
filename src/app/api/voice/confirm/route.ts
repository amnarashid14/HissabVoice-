import { NextRequest, NextResponse } from "next/server";
import { requireAuth } from "@/lib/auth";
import { handleApiError } from "@/lib/errors";
import { checkRateLimit } from "@/lib/rate-limit";
import {
  confirmVoiceCommand,
  confirmVoiceCommandSchema,
} from "@/lib/services/voice-service";

export const runtime = "nodejs";

export async function POST(req: NextRequest) {
  try {
    const user = await requireAuth();
    checkRateLimit({
      key: `voice:confirm:${user.id}`,
      limit: 30,
      windowMs: 60_000,
    });

    const body: unknown = await req.json();
    const input = confirmVoiceCommandSchema.parse(body);

    const result = await confirmVoiceCommand(user.id, input);
    return NextResponse.json(result);
  } catch (error) {
    return handleApiError(error);
  }
}
