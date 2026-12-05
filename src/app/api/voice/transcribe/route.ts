import { NextRequest, NextResponse } from "next/server";
import { requireAuth } from "@/lib/auth";
import { BadRequestError, handleApiError } from "@/lib/errors";
import { checkRateLimit } from "@/lib/rate-limit";
import { processAudioVoiceCommand } from "@/lib/services/voice-service";

export const runtime = "nodejs";

const MAX_AUDIO_BYTES = 2 * 1024 * 1024; // 2 MB cap (30s compressed audio)

const ALLOWED_AUDIO_PREFIXES = [
  "audio/webm",
  "audio/mp4",
  "audio/m4a",
  "audio/x-m4a",
  "audio/aac",
  "audio/ogg",
  "audio/mpeg",
  "audio/mp3",
  "audio/wav",
  "audio/x-wav",
  "video/webm",
];

export async function POST(req: NextRequest) {
  try {
    const user = await requireAuth();
    checkRateLimit({
      key: `voice:transcribe:${user.id}`,
      limit: 20,
      windowMs: 60_000,
    });

    const formData = await req.formData();
    const audioFile = formData.get("audio");
    const languageHintRaw = formData.get("languageHint");
    const languageHint =
      typeof languageHintRaw === "string" ? languageHintRaw : undefined;

    if (!(audioFile instanceof File)) {
      throw new BadRequestError("Audio file is required");
    }

    if (audioFile.size <= 0) {
      throw new BadRequestError("Recorded audio is empty");
    }

    if (audioFile.size > MAX_AUDIO_BYTES) {
      throw new BadRequestError(
        "Audio recording is too large (max 2 MB / 30 seconds)"
      );
    }

    const mimeType = audioFile.type || "audio/webm";
    const baseMime = mimeType.split(";")[0]?.trim().toLowerCase() ?? "";
    if (
      baseMime &&
      !ALLOWED_AUDIO_PREFIXES.some((prefix) => baseMime.startsWith(prefix))
    ) {
      throw new BadRequestError(`Unsupported audio format: ${baseMime}`);
    }

    const arrayBuffer = await audioFile.arrayBuffer();
    const buffer = Buffer.from(arrayBuffer);

    const result = await processAudioVoiceCommand(
      user.id,
      buffer,
      mimeType,
      languageHint
    );

    return NextResponse.json(result);
  } catch (error) {
    return handleApiError(error);
  }
}
