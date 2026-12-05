import {
  TranscribeAudioInput,
  TranscribeAudioResult,
  VoiceTranscriptionProvider,
} from "@/lib/voice/voice.interface";
import { VoiceLanguageCode } from "@/types";

function mapToWhisperLanguage(lang: VoiceLanguageCode): string | undefined {
  switch (lang) {
    case "URDU":
      return "ur";
    case "ENGLISH":
      return "en";
    case "ROMAN_URDU":
    case "AUTO":
    default:
      // Leaving language undefined lets Whisper auto-detect Urdu / English / code-switching.
      return undefined;
  }
}

export class OpenAIWhisperProvider implements VoiceTranscriptionProvider {
  readonly name = "openai-whisper";
  readonly isMock = false;
  readonly supportsAutoDetect = true;

  private get apiKey(): string | undefined {
    return process.env.OPENAI_API_KEY?.trim() || undefined;
  }

  private get model(): string {
    return process.env.OPENAI_ASR_MODEL?.trim() || "whisper-1";
  }

  private get baseUrl(): string {
    return (process.env.OPENAI_ASR_BASE_URL?.trim() || "https://api.openai.com/v1").replace(
      /\/+$/,
      ""
    );
  }

  isConfigured(): boolean {
    return Boolean(this.apiKey);
  }

  async transcribe(input: TranscribeAudioInput): Promise<TranscribeAudioResult> {
    if (!this.apiKey) {
      throw new Error("OPENAI_API_KEY is not configured.");
    }
    if (!input.audioBuffer || input.audioBuffer.length === 0) {
      throw new Error("Audio buffer is required for OpenAI Whisper transcription.");
    }

    const formData = new FormData();
    const mimeType = input.mimeType || "audio/webm";
    const fileName = input.fileName || "voice-command.webm";
    const audioArray = new Uint8Array(input.audioBuffer);
    const blob = new Blob([audioArray], { type: mimeType });

    formData.append("file", blob, fileName);
    formData.append("model", this.model);
    formData.append("response_format", "verbose_json");

    const whisperLang = mapToWhisperLanguage(input.language);
    if (whisperLang) {
      formData.append("language", whisperLang);
    }

    // Domain prompt biases transcription toward local Pakistani kiryana / market vocabulary
    // while allowing Urdu script, Roman Urdu, and English code-switching.
    formData.append(
      "prompt",
      "BolStock shop inventory command in Urdu, Roman Urdu, or English: aata, cheeni, chawal, daal, oil, anday, doodh, chai, kilo, packet, bottle, rupay, khareeda, bik gaye."
    );

    const response = await fetch(`${this.baseUrl}/audio/transcriptions`, {
      method: "POST",
      headers: {
        Authorization: `Bearer ${this.apiKey}`,
      },
      body: formData,
    });

    if (!response.ok) {
      const errText = await response.text().catch(() => "");
      throw new Error(
        `OpenAI ASR request failed (${response.status}): ${errText.slice(0, 200)}`
      );
    }

    const data = (await response.json()) as {
      text?: string;
      language?: string;
    };

    const transcript = data.text?.trim() || "";
    if (!transcript) {
      throw new Error("OpenAI ASR returned an empty transcript.");
    }

    let detectedLanguage: VoiceLanguageCode = input.language;
    if (data.language === "ur" || data.language === "urdu") {
      detectedLanguage = /[\u0600-\u06FF]/.test(transcript) ? "URDU" : "ROMAN_URDU";
    } else if (data.language === "en" || data.language === "english") {
      detectedLanguage = "ENGLISH";
    }

    return {
      transcript,
      detectedLanguage,
      provider: `${this.name}:${this.model}`,
      isMock: false,
    };
  }
}
