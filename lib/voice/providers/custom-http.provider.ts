import {
  TranscribeAudioInput,
  TranscribeAudioResult,
  VoiceTranscriptionProvider,
} from "@/lib/voice/voice.interface";
import { VoiceLanguageCode } from "@/types";

export class CustomHttpAsrProvider implements VoiceTranscriptionProvider {
  readonly name = "custom-http-asr";
  readonly isMock = false;
  readonly supportsAutoDetect = true;

  private get endpoint(): string | undefined {
    return process.env.CUSTOM_ASR_ENDPOINT?.trim() || undefined;
  }

  private get apiKey(): string | undefined {
    return process.env.CUSTOM_ASR_API_KEY?.trim() || undefined;
  }

  isConfigured(): boolean {
    return Boolean(this.endpoint);
  }

  async transcribe(input: TranscribeAudioInput): Promise<TranscribeAudioResult> {
    if (!this.endpoint) {
      throw new Error("CUSTOM_ASR_ENDPOINT is not configured.");
    }
    if (!input.audioBuffer || input.audioBuffer.length === 0) {
      throw new Error("Audio buffer is required for custom HTTP ASR transcription.");
    }

    const formData = new FormData();
    const mimeType = input.mimeType || "audio/webm";
    const fileName = input.fileName || "voice-command.webm";
    const audioArray = new Uint8Array(input.audioBuffer);
    formData.append("file", new Blob([audioArray], { type: mimeType }), fileName);
    formData.append("language", input.language);

    const headers: Record<string, string> = {};
    if (this.apiKey) {
      headers.Authorization = `Bearer ${this.apiKey}`;
    }

    const response = await fetch(this.endpoint, {
      method: "POST",
      headers,
      body: formData,
    });

    if (!response.ok) {
      const errText = await response.text().catch(() => "");
      throw new Error(
        `Custom ASR endpoint failed (${response.status}): ${errText.slice(0, 200)}`
      );
    }

    const data = (await response.json()) as {
      transcript?: string;
      text?: string;
      language?: string;
      confidence?: number;
    };

    const transcript = (data.transcript || data.text || "").trim();
    if (!transcript) {
      throw new Error("Custom ASR endpoint returned an empty transcript.");
    }

    const normalizedLang: VoiceLanguageCode =
      data.language === "URDU" ||
      data.language === "ROMAN_URDU" ||
      data.language === "ENGLISH"
        ? data.language
        : /[\u0600-\u06FF]/.test(transcript)
          ? "URDU"
          : input.language;

    return {
      transcript,
      detectedLanguage: normalizedLang,
      provider: this.name,
      isMock: false,
      confidence: data.confidence,
    };
  }
}
