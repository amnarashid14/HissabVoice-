import { getEnv } from "../../env";
import type { ProductHint } from "../types";
import { GeminiProvider } from "./gemini-provider";
import { MockProvider } from "./mock-provider";
import {
  ProviderCallError,
  type AudioCommandProviderResult,
  type ParseResult,
  type VoiceProviderName,
} from "./types";

export interface VoiceProviderStatus {
  configuredProvider: VoiceProviderName;
  activeProvider: VoiceProviderName;
  geminiModel: string;
  demoMode: boolean;
  fallbackReason?: string;
}

export function getVoiceProviderStatus(): VoiceProviderStatus {
  const env = getEnv();

  if (env.VOICE_PROVIDER === "mock") {
    return {
      configuredProvider: "mock",
      activeProvider: "mock",
      geminiModel: env.GEMINI_MODEL,
      demoMode: true,
    };
  }

  if (env.VOICE_PROVIDER === "web-speech") {
    if (!env.GEMINI_API_KEY.trim()) {
      return {
        configuredProvider: "web-speech",
        activeProvider: "mock",
        geminiModel: env.GEMINI_MODEL,
        demoMode: true,
        fallbackReason:
          "Browser Web Speech selected, but GEMINI_API_KEY is missing for text parsing; Demo Mode parser will be used.",
      };
    }
    return {
      configuredProvider: "web-speech",
      activeProvider: "web-speech",
      geminiModel: env.GEMINI_MODEL,
      demoMode: false,
    };
  }

  if (!env.GEMINI_API_KEY.trim()) {
    return {
      configuredProvider: "gemini",
      activeProvider: "mock",
      geminiModel: env.GEMINI_MODEL,
      demoMode: true,
      fallbackReason:
        "GEMINI_API_KEY is not configured; using Browser Web Speech (if available) or Demo Mode (MockProvider).",
    };
  }

  return {
    configuredProvider: "gemini",
    activeProvider: "gemini",
    geminiModel: env.GEMINI_MODEL,
    demoMode: false,
  };
}

/**
 * Tier 1 -> Tier 2 / Tier 3 fallback for uploaded audio:
 * 1) GeminiProvider (ONE call: audio + product hints -> {transcript, detectedLanguage, actions[]})
 * 2) If audio call fails or hits 429 rate limit, signals client to fall through to
 *    Browser Web Speech API (and also returns MockProvider result as Tier 3 fallback).
 * 3) MockProvider (DEMO MODE) when VOICE_PROVIDER=mock or GEMINI_API_KEY is absent.
 */
export async function processAudioWithFallback(
  audioBuffer: Buffer,
  mimeType: string,
  productCatalogHints: ProductHint[],
  languageHint?: string
): Promise<AudioCommandProviderResult> {
  const env = getEnv();
  const mock = new MockProvider();

  if (env.VOICE_PROVIDER === "mock") {
    const mockRes = await mock.processAudioCommand(
      audioBuffer,
      mimeType,
      productCatalogHints,
      languageHint
    );
    return {
      ...mockRes,
      fallbackUsed: false,
      rateLimited: false,
      recommendWebSpeech: false,
    };
  }

  if (env.VOICE_PROVIDER === "web-speech") {
    const mockRes = await mock.processAudioCommand(
      audioBuffer,
      mimeType,
      productCatalogHints,
      languageHint
    );
    return {
      ...mockRes,
      fallbackUsed: true,
      fallbackReason:
        "VOICE_PROVIDER=web-speech: using Browser Web Speech API or Demo Mode fallback.",
      rateLimited: false,
      recommendWebSpeech: true,
    };
  }

  if (!env.GEMINI_API_KEY.trim()) {
    const mockRes = await mock.processAudioCommand(
      audioBuffer,
      mimeType,
      productCatalogHints,
      languageHint
    );
    return {
      ...mockRes,
      fallbackUsed: true,
      fallbackReason:
        "GEMINI_API_KEY is missing; switched to Demo Mode (MockProvider).",
      rateLimited: false,
      recommendWebSpeech: false,
    };
  }

  try {
    const gemini = new GeminiProvider(env.GEMINI_API_KEY, env.GEMINI_MODEL);
    const result = await gemini.processAudioCommand(
      audioBuffer,
      mimeType,
      productCatalogHints,
      languageHint
    );
    return {
      ...result,
      fallbackUsed: false,
      rateLimited: false,
      recommendWebSpeech: false,
    };
  } catch (error) {
    const isRateLimit =
      error instanceof ProviderCallError && error.isRateLimit;
    const reason =
      error instanceof Error ? error.message : "Gemini audio call failed";

    const mockRes = await mock.processAudioCommand(
      audioBuffer,
      mimeType,
      productCatalogHints,
      languageHint
    );

    const notice = isRateLimit
      ? `Gemini rate limit (429) hit on audio call — switched to Browser Web Speech API / Demo Mode.`
      : `Gemini audio unavailable (${reason}) — switched to Browser Web Speech API / Demo Mode.`;

    return {
      ...mockRes,
      fallbackUsed: true,
      fallbackReason: notice,
      rateLimited: isRateLimit,
      recommendWebSpeech: true,
    };
  }
}

/**
 * Text-only parse pipeline (for edited transcripts and Browser Web Speech transcripts):
 * 1) GeminiProvider text-only call (unless VOICE_PROVIDER=mock or no key)
 * 2) Falls back to MockProvider (DEMO MODE) if Gemini fails or hits 429.
 */
export async function parseWithFallback(
  transcript: string,
  productCatalogHints: ProductHint[],
  sourceHint?: "web-speech" | "manual-edit"
): Promise<ParseResult> {
  const env = getEnv();
  const mock = new MockProvider();

  if (env.VOICE_PROVIDER === "mock") {
    const mockRes = await mock.parseTranscript(transcript, productCatalogHints);
    return {
      ...mockRes,
      fallbackUsed: false,
      rateLimited: false,
    };
  }

  if (!env.GEMINI_API_KEY.trim()) {
    const mockRes = await mock.parseTranscript(transcript, productCatalogHints);
    return {
      ...mockRes,
      fallbackUsed: true,
      fallbackReason:
        sourceHint === "web-speech"
          ? "Browser Web Speech transcript parsed with Demo Mode (GEMINI_API_KEY missing)."
          : "GEMINI_API_KEY is missing; using Demo Mode (MockProvider) parser.",
      rateLimited: false,
    };
  }

  try {
    const gemini = new GeminiProvider(env.GEMINI_API_KEY, env.GEMINI_MODEL);
    const result = await gemini.parseTranscript(transcript, productCatalogHints);
    return {
      ...result,
      providerUsed: sourceHint === "web-speech" ? "web-speech" : "gemini",
      fallbackUsed: sourceHint === "web-speech",
      fallbackReason:
        sourceHint === "web-speech"
          ? "Transcript captured via Browser Web Speech API and parsed by Gemini."
          : undefined,
      rateLimited: false,
    };
  } catch (error) {
    const isRateLimit =
      error instanceof ProviderCallError && error.isRateLimit;
    const reason =
      error instanceof Error ? error.message : "Gemini text parsing failed";

    const mockRes = await mock.parseTranscript(transcript, productCatalogHints);
    const notice = isRateLimit
      ? "Gemini rate limit (429) hit — fell back to Demo Mode (MockProvider) parser."
      : `Gemini text parser unavailable (${reason}) — fell back to Demo Mode (MockProvider).`;

    return {
      ...mockRes,
      fallbackUsed: true,
      fallbackReason: notice,
      rateLimited: isRateLimit,
    };
  }
}
