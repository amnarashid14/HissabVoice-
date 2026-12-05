import { z } from "zod";
import { CANONICAL_UNITS } from "../units";

export const voiceActionTypeSchema = z.enum([
  "ADD_STOCK",
  "RECORD_SALE",
  "CHECK_STOCK",
  "SET_LOW_STOCK_THRESHOLD",
  "UNKNOWN_OR_AMBIGUOUS",
]);

export type VoiceActionType = z.infer<typeof voiceActionTypeSchema>;

export const extractedVoiceActionSchema = z.object({
  type: voiceActionTypeSchema,
  productName: z.string().trim().max(120).nullable().optional().default(null),
  quantity: z.number().finite().nonnegative().nullable().optional().default(null),
  unit: z.enum(CANONICAL_UNITS).nullable().optional().default(null),
  totalCost: z.number().finite().nonnegative().nullable().optional().default(null),
  unitPrice: z.number().finite().nonnegative().nullable().optional().default(null),
  totalRevenue: z.number().finite().nonnegative().nullable().optional().default(null),
  confidence: z.number().min(0).max(1).default(0.75),
  rawClause: z.string().trim().max(500).optional().default(""),
  clarificationReason: z.string().trim().max(300).nullable().optional().default(null),
});

export type ExtractedVoiceAction = z.infer<typeof extractedVoiceActionSchema>;

export const parsedTranscriptOutputSchema = z.object({
  detectedLanguage: z
    .enum(["ur", "roman-ur", "en", "mixed"])
    .default("roman-ur"),
  actions: z.array(extractedVoiceActionSchema).min(1),
});

export type ParsedTranscriptOutput = z.infer<typeof parsedTranscriptOutputSchema>;

export const audioCommandOutputSchema = z.object({
  transcript: z.string().trim().min(1),
  detectedLanguage: z
    .enum(["ur", "roman-ur", "en", "mixed"])
    .default("roman-ur"),
  actions: z.array(extractedVoiceActionSchema).min(1),
});

export type AudioCommandOutput = z.infer<typeof audioCommandOutputSchema>;

export interface ProductCandidate {
  id: string;
  name: string;
  unit: string;
  quantity: number;
  purchasePrice: number;
  sellingPrice: number;
  lowStockThreshold: number;
  category: string;
  score: number;
}

export type MatchStatus = "MATCHED" | "AMBIGUOUS" | "UNMATCHED";

export interface EnrichedVoiceAction extends ExtractedVoiceAction {
  actionId: string;
  matchStatus: MatchStatus;
  matchedProduct: ProductCandidate | null;
  candidates: ProductCandidate[];
  warnings: string[];
  estimatedUnitPrice: number | null;
  requiresConfirmation: boolean;
}

export interface ProductHint {
  id: string;
  name: string;
  aliases: string[];
  unit: string;
  category: string;
}

export interface StockCheckResult {
  actionId: string;
  productId: string | null;
  productName: string;
  quantity: number | null;
  unit: string | null;
  lowStockThreshold: number | null;
  isLowStock: boolean;
  spokenTextEn: string;
  spokenTextUr: string;
}
