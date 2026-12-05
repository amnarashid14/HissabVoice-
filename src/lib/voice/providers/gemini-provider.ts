import {
  audioCommandOutputSchema,
  parsedTranscriptOutputSchema,
  type ProductHint,
} from "../types";
import { ProviderCallError, type VoiceProvider } from "./types";

const GEMINI_BASE_URL = "https://generativelanguage.googleapis.com/v1beta/models";

interface GeminiApiResponse {
  candidates?: Array<{
    content?: {
      parts?: Array<{
        text?: string;
      }>;
    };
  }>;
  error?: {
    code?: number;
    status?: string;
    message?: string;
  };
}

function buildCatalogSummary(productCatalogHints: ProductHint[]): string {
  if (productCatalogHints.length === 0) {
    return "(empty catalog)";
  }
  return productCatalogHints
    .slice(0, 80)
    .map(
      (p) =>
        `- ${p.name} (unit: ${p.unit}, aliases: ${p.aliases.join(", ")})`
    )
    .join("\n");
}

function buildParsingRules(catalogSummary: string): string {
  return [
    "One dictation may contain MULTIPLE actions (e.g. '10 kilo aata khareeda 2000 ka, 5 cheeni bik gayi, doodh 3 litre bechay').",
    "",
    "Allowed action `type` values:",
    "- ADD_STOCK (purchases, restocking, khareeda, liya, aaya)",
    "- RECORD_SALE (sales, becha, bik gaya, farokht, sold)",
    "- CHECK_STOCK (stock inquiries, kitna baqi hai, how much left)",
    "- SET_LOW_STOCK_THRESHOLD (low stock alert / threshold setting)",
    "- UNKNOWN_OR_AMBIGUOUS (anything unclear, missing product or missing quantity for add/sale/threshold)",
    "",
    'Allowed `unit` values ONLY: "kg", "g", "litre", "ml", "dozen", "packet", "bottle", "piece", or null.',
    "Convert Urdu number words (das=10, paanch=5, aadha=0.5, paao=0.25, sawa=1.25, dedh=1.5, dhai=2.5, saadhe teen=3.5) and Urdu digits (۱۰=10) into standard numbers.",
    "Never invent a quantity or product name if not present; if missing, use UNKNOWN_OR_AMBIGUOUS with clarificationReason.",
    "",
    "Vendor's existing products and aliases (use these exact names when matching):",
    catalogSummary,
  ].join("\n");
}

export class GeminiProvider implements VoiceProvider {
  public readonly name = "gemini" as const;
  public readonly demoMode = false;
  public readonly model: string;
  private readonly apiKey: string;

  constructor(apiKey: string, model = "gemini-3.1-flash-lite") {
    if (!apiKey.trim()) {
      throw new ProviderCallError(
        "GEMINI_API_KEY is required for GeminiProvider",
        400,
        false
      );
    }
    this.apiKey = apiKey.trim();
    this.model = model.trim() || "gemini-3.1-flash-lite";
  }

  private async callGemini(body: Record<string, unknown>): Promise<string> {
    const controller = new AbortController();
    const timeout = setTimeout(() => controller.abort(), 25000);
    const endpoint = `${GEMINI_BASE_URL}/${encodeURIComponent(this.model)}:generateContent`;

    try {
      const response = await fetch(
        `${endpoint}?key=${encodeURIComponent(this.apiKey)}`,
        {
          method: "POST",
          headers: {
            "Content-Type": "application/json",
          },
          body: JSON.stringify(body),
          signal: controller.signal,
        }
      );

      let json: GeminiApiResponse = {};
      try {
        json = (await response.json()) as GeminiApiResponse;
      } catch {
        // Non-JSON error response
      }

      if (!response.ok) {
        const msg = json.error?.message ?? `Gemini HTTP ${response.status}`;
        const isRateLimit =
          response.status === 429 ||
          json.error?.code === 429 ||
          json.error?.status === "RESOURCE_EXHAUSTED" ||
          /rate limit|quota|resource_exhausted|429/i.test(msg);
        throw new ProviderCallError(msg, response.status, isRateLimit);
      }

      const text = json.candidates?.[0]?.content?.parts?.[0]?.text;
      if (!text) {
        throw new ProviderCallError(
          "Gemini returned an empty response",
          502,
          false
        );
      }
      return text;
    } catch (error) {
      if (error instanceof ProviderCallError) {
        throw error;
      }
      const message =
        error instanceof Error ? error.message : "Gemini network error";
      throw new ProviderCallError(message, 502, false);
    } finally {
      clearTimeout(timeout);
    }
  }

  /**
   * ONE Gemini call taking audio + product names/aliases and returning
   * { transcript, detectedLanguage, actions[] }.
   */
  async processAudioCommand(
    audioBuffer: Buffer,
    mimeType: string,
    productCatalogHints: ProductHint[],
    languageHint?: string
  ) {
    const base64Audio = audioBuffer.toString("base64");
    const cleanMime = mimeType.split(";")[0]?.trim() || "audio/webm";
    const catalogSummary = buildCatalogSummary(productCatalogHints);

    const prompt = [
      "You are the voice assistant for Hisaab Voice, a Pakistani shopkeeper's inventory & sales manager.",
      "Listen to the attached audio (which may be in Urdu, Roman Urdu, English, or code-switched) and in ONE step:",
      "1) Transcribe what the vendor said accurately.",
      "2) Detect the language: 'ur' | 'roman-ur' | 'en' | 'mixed'.",
      "3) Parse the spoken command into an `actions` JSON array.",
      languageHint ? `UI language hint: ${languageHint}.` : "",
      "",
      buildParsingRules(catalogSummary),
      "",
      "Return ONLY valid JSON with this exact shape:",
      JSON.stringify({
        transcript: "Aaj 10 kilo aata khareeda, 2000 rupay ka",
        detectedLanguage: "roman-ur",
        actions: [
          {
            type: "ADD_STOCK",
            productName: "Aata (Wheat Flour)",
            quantity: 10,
            unit: "kg",
            totalCost: 2000,
            unitPrice: 200,
            totalRevenue: null,
            confidence: 0.95,
            rawClause: "10 kilo aata khareeda 2000 rupay ka",
            clarificationReason: null,
          },
        ],
      }),
    ]
      .filter(Boolean)
      .join("\n");

    const rawText = await this.callGemini({
      contents: [
        {
          parts: [
            { text: prompt },
            {
              inlineData: {
                mimeType: cleanMime,
                data: base64Audio,
              },
            },
          ],
        },
      ],
      generationConfig: {
        temperature: 0.1,
        responseMimeType: "application/json",
      },
    });

    const parsedJson: unknown = JSON.parse(rawText);
    const validated = audioCommandOutputSchema.parse(parsedJson);

    return {
      output: validated,
      providerUsed: "gemini" as const,
      demoMode: false,
    };
  }

  /**
   * Text-only Gemini parsing call (used after vendor edits transcript or after Browser Web Speech API).
   */
  async parseTranscript(
    transcript: string,
    productCatalogHints: ProductHint[]
  ) {
    const catalogSummary = buildCatalogSummary(productCatalogHints);

    const prompt = [
      "You are a structured parser for Hisaab Voice, a Pakistani vendor inventory & sales app.",
      "Convert the vendor's transcript into a JSON object with `detectedLanguage` and an `actions` array.",
      "",
      buildParsingRules(catalogSummary),
      "",
      `Transcript: ${JSON.stringify(transcript)}`,
      "",
      "Return ONLY valid JSON with this exact shape:",
      JSON.stringify({
        detectedLanguage: "roman-ur",
        actions: [
          {
            type: "ADD_STOCK",
            productName: "aata",
            quantity: 10,
            unit: "kg",
            totalCost: 2000,
            unitPrice: 200,
            totalRevenue: null,
            confidence: 0.95,
            rawClause: "10 kilo aata khareeda 2000 ka",
            clarificationReason: null,
          },
        ],
      }),
    ].join("\n");

    const rawText = await this.callGemini({
      contents: [{ parts: [{ text: prompt }] }],
      generationConfig: {
        temperature: 0.1,
        responseMimeType: "application/json",
      },
    });

    const parsedJson: unknown = JSON.parse(rawText);
    const validated = parsedTranscriptOutputSchema.parse(parsedJson);

    return {
      parsed: validated,
      providerUsed: "gemini" as const,
      demoMode: false,
    };
  }
}
