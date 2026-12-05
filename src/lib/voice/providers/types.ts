import type {
  AudioCommandOutput,
  ParsedTranscriptOutput,
  ProductHint,
} from "../types";

export type VoiceProviderName = "gemini" | "web-speech" | "mock";

export class ProviderCallError extends Error {
  public readonly statusCode: number;
  public readonly isRateLimit: boolean;

  constructor(message: string, statusCode = 500, isRateLimit = false) {
    super(message);
    this.name = "ProviderCallError";
    this.statusCode = statusCode;
    this.isRateLimit = isRateLimit;
  }
}

export interface AudioCommandProviderResult {
  output: AudioCommandOutput;
  providerUsed: VoiceProviderName;
  demoMode: boolean;
  fallbackUsed: boolean;
  fallbackReason?: string;
  rateLimited: boolean;
  recommendWebSpeech: boolean;
}

export interface ParseResult {
  parsed: ParsedTranscriptOutput;
  providerUsed: VoiceProviderName;
  demoMode: boolean;
  fallbackUsed: boolean;
  fallbackReason?: string;
  rateLimited: boolean;
}

export interface VoiceProvider {
  readonly name: VoiceProviderName;
  readonly demoMode: boolean;

  /**
   * Single call: takes audio + vendor's product names/aliases and returns
   * { transcript, detectedLanguage, actions[] }.
   */
  processAudioCommand(
    audioBuffer: Buffer,
    mimeType: string,
    productCatalogHints: ProductHint[],
    languageHint?: string
  ): Promise<{
    output: AudioCommandOutput;
    providerUsed: VoiceProviderName;
    demoMode: boolean;
  }>;

  /**
   * Text-only call: parses a transcript (edited by vendor or captured via Web Speech API)
   * into { detectedLanguage, actions[] }.
   */
  parseTranscript(
    transcript: string,
    productCatalogHints: ProductHint[]
  ): Promise<{
    parsed: ParsedTranscriptOutput;
    providerUsed: VoiceProviderName;
    demoMode: boolean;
  }>;
}
