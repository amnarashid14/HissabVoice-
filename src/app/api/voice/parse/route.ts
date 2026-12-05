import { NextRequest, NextResponse } from "next/server";
import { z } from "zod";
import { requireAuth } from "@/lib/auth";
import { handleApiError } from "@/lib/errors";
import { checkRateLimit } from "@/lib/rate-limit";
import { parseAndCreateVoiceCommand } from "@/lib/services/voice-service";

export const runtime = "nodejs";

const parseBodySchema = z.object({
  transcript: z
    .string()
    .trim()
    .min(1, "Please speak or enter a command")
    .max(2000, "Command is too long (max 2000 characters)"),
  sourceHint: z.enum(["web-speech", "manual-edit"]).optional(),
});

export async function POST(req: NextRequest) {
  try {
    const user = await requireAuth();
    checkRateLimit({
      key: `voice:parse:${user.id}`,
      limit: 30,
      windowMs: 60_000,
    });

    const body: unknown = await req.json();
    const input = parseBodySchema.parse(body);

    const result = await parseAndCreateVoiceCommand(
      user.id,
      input.transcript,
      input.sourceHint
    );
    return NextResponse.json(result);
  } catch (error) {
    return handleApiError(error);
  }
}
