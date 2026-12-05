import { NextRequest } from "next/server";
import { getActiveVendorUser } from "@/lib/services/demo-user";
import { transcribeAndLogVoiceCommand } from "@/lib/services/voice.service";
import { apiError, apiSuccess, handleApiError } from "@/lib/utils/api-response";
import { voiceLanguageSchema } from "@/lib/validations/voice";
import { getVoiceProvider } from "@/lib/voice/provider-factory";
import { SAMPLE_VOICE_COMMANDS } from "@/lib/voice/sample-commands";
import { VoiceLanguageCode } from "@/types";

export async function GET() {
  try {
    const { status } = getVoiceProvider();
    return apiSuccess({
      providerStatus: status,
      sampleCommands: SAMPLE_VOICE_COMMANDS,
    });
  } catch (error) {
    return handleApiError(error);
  }
}

export async function POST(request: NextRequest) {
  try {
    const user = await getActiveVendorUser();
    const contentType = request.headers.get("content-type") || "";

    let language: VoiceLanguageCode = "AUTO";
    let mockCommandId: string | undefined;
    let mockTranscript: string | undefined;
    let audioBuffer: Buffer | undefined;
    let mimeType: string | undefined;
    let fileName: string | undefined;

    if (contentType.includes("multipart/form-data")) {
      const formData = await request.formData();
      const rawLanguage = formData.get("language");
      if (typeof rawLanguage === "string") {
        language = voiceLanguageSchema.parse(rawLanguage);
      }

      const rawMockId = formData.get("mockCommandId");
      if (typeof rawMockId === "string" && rawMockId.trim()) {
        mockCommandId = rawMockId.trim();
      }

      const rawMockTranscript = formData.get("mockTranscript");
      if (typeof rawMockTranscript === "string" && rawMockTranscript.trim()) {
        mockTranscript = rawMockTranscript.trim();
      }

      const fileEntry = formData.get("audio") ?? formData.get("file");
      if (fileEntry && fileEntry instanceof File && fileEntry.size > 0) {
        if (fileEntry.size > 15 * 1024 * 1024) {
          return apiError("Audio clip is too large (max 15 MB).", 413);
        }
        const arrayBuffer = await fileEntry.arrayBuffer();
        audioBuffer = Buffer.from(arrayBuffer);
        mimeType = fileEntry.type || "audio/webm";
        fileName = fileEntry.name || "voice-command.webm";
      }
    } else {
      const body = (await request.json().catch(() => null)) as {
        language?: string;
        mockCommandId?: string;
        mockTranscript?: string;
      } | null;

      if (!body) {
        return apiError("Expected audio FormData or JSON body.", 400);
      }

      if (body.language) {
        language = voiceLanguageSchema.parse(body.language);
      }
      mockCommandId = body.mockCommandId?.trim() || undefined;
      mockTranscript = body.mockTranscript?.trim() || undefined;
    }

    if (!audioBuffer && !mockCommandId && !mockTranscript) {
      return apiError(
        "Please record an audio command or choose a demo sample command.",
        400
      );
    }

    const result = await transcribeAndLogVoiceCommand(user.id, {
      audioBuffer,
      mimeType,
      fileName,
      language,
      mockCommandId,
      mockTranscript,
    });

    return apiSuccess(result);
  } catch (error) {
    return handleApiError(error);
  }
}
