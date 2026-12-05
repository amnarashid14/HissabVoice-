import { NextRequest, NextResponse } from "next/server";
import { z } from "zod";
import { requireAuth } from "@/lib/auth";
import { handleApiError } from "@/lib/errors";
import { checkRateLimit } from "@/lib/rate-limit";
import { cancelVoiceCommand } from "@/lib/services/voice-service";

export const runtime = "nodejs";

const cancelSchema = z.object({
  voiceCommandId: z.string().min(1, "voiceCommandId is required"),
});

export async function POST(req: NextRequest) {
  try {
    const user = await requireAuth();
    checkRateLimit({
      key: `voice:cancel:${user.id}`,
      limit: 30,
      windowMs: 60_000,
    });

    const body: unknown = await req.json();
    const input = cancelSchema.parse(body);

    const result = await cancelVoiceCommand(user.id, input.voiceCommandId);
    return NextResponse.json(result);
  } catch (error) {
    return handleApiError(error);
  }
}
