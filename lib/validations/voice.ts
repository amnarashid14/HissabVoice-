import { z } from "zod";

export const voiceLanguageSchema = z.enum(["URDU", "ROMAN_URDU", "ENGLISH", "AUTO"]);

export const voiceActionTypeSchema = z.enum([
  "ADD_STOCK",
  "RECORD_SALE",
  "CHECK_STOCK",
  "SET_LOW_STOCK_THRESHOLD",
  "UNKNOWN_OR_AMBIGUOUS",
]);

export const parseVoiceRequestSchema = z.object({
  voiceCommandId: z.string().trim().min(1).optional(),
  transcript: z.string().trim().min(1, "Transcript is required").max(500),
  language: voiceLanguageSchema.optional().default("AUTO"),
  isMock: z.boolean().optional(),
  asrProvider: z.string().trim().max(60).optional(),
});

export const confirmVoiceActionSchema = z.object({
  voiceCommandId: z.string().trim().min(1, "Voice command ID is required"),
  action: z.enum([
    "ADD_STOCK",
    "RECORD_SALE",
    "CHECK_STOCK",
    "SET_LOW_STOCK_THRESHOLD",
  ]),
  productId: z.string().trim().min(1).optional().nullable(),
  createProduct: z
    .object({
      name: z.string().trim().min(1, "Product name is required").max(120),
      category: z.string().trim().min(1).max(60).default("General"),
      unit: z.string().trim().min(1).max(30),
      purchaseCost: z.coerce.number().min(0).default(0),
      sellingPrice: z.coerce.number().min(0).default(0),
      lowStockThreshold: z.coerce.number().min(0).default(5),
    })
    .optional(),
  quantity: z.coerce.number().positive("Quantity must be greater than 0").max(1_000_000).optional().nullable(),
  unit: z.string().trim().min(1).max(30).optional().nullable(),
  totalCost: z.coerce.number().min(0).max(100_000_000).optional().nullable(),
  totalSellingPrice: z.coerce.number().min(0).max(100_000_000).optional().nullable(),
  threshold: z.coerce.number().min(0).max(1_000_000).optional().nullable(),
});

export const cancelVoiceCommandSchema = z.object({
  voiceCommandId: z.string().trim().min(1, "Voice command ID is required"),
  reason: z.string().trim().max(200).optional(),
});

export type ConfirmVoiceActionInput = z.infer<typeof confirmVoiceActionSchema>;
