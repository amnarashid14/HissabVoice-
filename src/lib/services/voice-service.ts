import { Prisma, TransactionSource, VoiceCommandStatus } from "@prisma/client";
import { randomUUID } from "crypto";
import { z } from "zod";
import { BadRequestError, ConflictError, NotFoundError } from "../errors";
import { prisma } from "../prisma";
import { areUnitsCompatible, CANONICAL_UNITS, normalizeUnit } from "../units";
import { matchProduct, type MatchableProduct } from "../voice/product-matcher";
import {
  parseWithFallback,
  processAudioWithFallback,
} from "../voice/providers";
import type { VoiceProviderName } from "../voice/providers/types";
import type {
  EnrichedVoiceAction,
  ExtractedVoiceAction,
  ProductHint,
  StockCheckResult,
} from "../voice/types";
import {
  applyInventoryMutation,
  serializeTransaction,
  type SerializedTransaction,
} from "./inventory-service";
import { serializeProduct, type SerializedProduct } from "./product-service";

export interface ParseCommandResponse {
  voiceCommandId: string;
  originalTranscript: string;
  detectedLanguage: string;
  providerUsed: VoiceProviderName;
  demoMode: boolean;
  fallbackUsed: boolean;
  fallbackReason?: string;
  rateLimited: boolean;
  recommendWebSpeech: boolean;
  actions: EnrichedVoiceAction[];
  stockChecks: StockCheckResult[];
  requiresConfirmation: boolean;
}

async function loadVendorCatalog(userId: string): Promise<{
  hints: ProductHint[];
  matchable: MatchableProduct[];
}> {
  const products = await prisma.product.findMany({
    where: { userId },
    orderBy: { name: "asc" },
  });

  const hints: ProductHint[] = products.map((p) => ({
    id: p.id,
    name: p.name,
    aliases: p.aliases,
    unit: p.unit,
    category: p.category,
  }));

  const matchable: MatchableProduct[] = products.map((p) => ({
    id: p.id,
    name: p.name,
    aliases: p.aliases,
    unit: p.unit,
    quantity: Number(p.quantity),
    purchasePrice: Number(p.purchasePrice),
    sellingPrice: Number(p.sellingPrice),
    lowStockThreshold: Number(p.lowStockThreshold),
    category: p.category,
  }));

  return { hints, matchable };
}

async function enrichAndSaveVoiceCommand(
  userId: string,
  params: {
    transcript: string;
    detectedLanguage: string;
    rawActions: ExtractedVoiceAction[];
    matchable: MatchableProduct[];
    providerUsed: VoiceProviderName;
    demoMode: boolean;
    fallbackUsed: boolean;
    fallbackReason?: string;
    rateLimited: boolean;
    recommendWebSpeech: boolean;
  }
): Promise<ParseCommandResponse> {
  const enrichedActions: EnrichedVoiceAction[] = [];
  const stockChecks: StockCheckResult[] = [];

  for (const rawAction of params.rawActions) {
    const actionId = randomUUID();
    const match = matchProduct(rawAction.productName, params.matchable);
    const warnings: string[] = [];

    const resolvedUnit =
      rawAction.unit ??
      (match.matchedProduct ? normalizeUnit(match.matchedProduct.unit) : null);

    if (rawAction.type === "UNKNOWN_OR_AMBIGUOUS") {
      warnings.push(
        rawAction.clarificationReason ?? "Action could not be understood clearly."
      );
    }

    if (match.status === "AMBIGUOUS") {
      warnings.push("Multiple products match this name. Please choose one.");
    } else if (match.status === "UNMATCHED" && rawAction.productName) {
      warnings.push(
        `No existing product matched "${rawAction.productName}". Select one or create a new product.`
      );
    }

    if (
      match.matchedProduct &&
      rawAction.unit &&
      !areUnitsCompatible(rawAction.unit, match.matchedProduct.unit)
    ) {
      warnings.push(
        `Unit "${rawAction.unit}" is not compatible with product unit "${match.matchedProduct.unit}".`
      );
    }

    if (
      rawAction.type === "RECORD_SALE" &&
      match.matchedProduct &&
      rawAction.quantity !== null &&
      rawAction.quantity !== undefined &&
      resolvedUnit &&
      areUnitsCompatible(resolvedUnit, match.matchedProduct.unit)
    ) {
      const available = match.matchedProduct.quantity;
      if (
        rawAction.quantity > available &&
        resolvedUnit === match.matchedProduct.unit
      ) {
        warnings.push(
          `Sale (${rawAction.quantity} ${resolvedUnit}) exceeds available stock (${available} ${match.matchedProduct.unit}).`
        );
      }
    }

    if (
      (rawAction.type === "ADD_STOCK" || rawAction.type === "RECORD_SALE") &&
      rawAction.totalCost === null &&
      rawAction.totalRevenue === null &&
      rawAction.unitPrice === null
    ) {
      warnings.push(
        "Price was not mentioned; default product rate will be used if available."
      );
    }

    const requiresConfirmation =
      rawAction.type === "ADD_STOCK" ||
      rawAction.type === "RECORD_SALE" ||
      rawAction.type === "SET_LOW_STOCK_THRESHOLD" ||
      rawAction.type === "UNKNOWN_OR_AMBIGUOUS";

    if (rawAction.type === "CHECK_STOCK") {
      if (match.matchedProduct) {
        const p = match.matchedProduct;
        const isLow = p.quantity <= p.lowStockThreshold;
        stockChecks.push({
          actionId,
          productId: p.id,
          productName: p.name,
          quantity: p.quantity,
          unit: p.unit,
          lowStockThreshold: p.lowStockThreshold,
          isLowStock: isLow,
          spokenTextEn: `You have ${p.quantity} ${p.unit} of ${p.name} in stock.${isLow ? " Low stock alert!" : ""}`,
          spokenTextUr: `آپ کے پاس ${p.name} کا اسٹاک ${p.quantity} ${p.unit} باقی ہے۔${isLow ? " اسٹاک کم ہے!" : ""}`,
        });
      } else {
        const label = rawAction.productName ?? "that item";
        stockChecks.push({
          actionId,
          productId: null,
          productName: label,
          quantity: null,
          unit: null,
          lowStockThreshold: null,
          isLowStock: false,
          spokenTextEn:
            match.status === "AMBIGUOUS"
              ? `Multiple products matched "${label}". Please pick one in Stock.`
              : `Could not find "${label}" in your inventory.`,
          spokenTextUr:
            match.status === "AMBIGUOUS"
              ? `"${label}" سے ملتی جلتی ایک سے زیادہ چیزیں ملیں۔`
              : `آپ کے اسٹاک میں "${label}" نہیں ملا۔`,
        });
      }
    }

    enrichedActions.push({
      ...rawAction,
      unit: resolvedUnit,
      actionId,
      matchStatus: match.status,
      matchedProduct: match.matchedProduct,
      candidates: match.candidates,
      warnings,
      estimatedUnitPrice:
        rawAction.unitPrice ??
        (rawAction.type === "ADD_STOCK"
          ? match.matchedProduct?.purchasePrice ?? null
          : rawAction.type === "RECORD_SALE"
            ? match.matchedProduct?.sellingPrice ?? null
            : null),
      requiresConfirmation,
    });
  }

  const anyNeedsConfirm = enrichedActions.some((a) => a.requiresConfirmation);
  const initialStatus = anyNeedsConfirm
    ? VoiceCommandStatus.PENDING
    : VoiceCommandStatus.CONFIRMED;

  const command = await prisma.voiceCommand.create({
    data: {
      userId,
      originalTranscript: params.transcript,
      detectedLanguage: params.detectedLanguage,
      extractedActions: enrichedActions as unknown as Prisma.InputJsonValue,
      status: initialStatus,
      providerUsed: params.providerUsed,
      confirmedAt: anyNeedsConfirm ? null : new Date(),
    },
  });

  return {
    voiceCommandId: command.id,
    originalTranscript: params.transcript,
    detectedLanguage: params.detectedLanguage,
    providerUsed: params.providerUsed,
    demoMode: params.demoMode,
    fallbackUsed: params.fallbackUsed,
    fallbackReason: params.fallbackReason,
    rateLimited: params.rateLimited,
    recommendWebSpeech: params.recommendWebSpeech,
    actions: enrichedActions,
    stockChecks,
    requiresConfirmation: anyNeedsConfirm,
  };
}

export async function processAudioVoiceCommand(
  userId: string,
  audioBuffer: Buffer,
  mimeType: string,
  languageHint?: string
): Promise<ParseCommandResponse> {
  const { hints, matchable } = await loadVendorCatalog(userId);
  const audioResult = await processAudioWithFallback(
    audioBuffer,
    mimeType,
    hints,
    languageHint
  );

  return enrichAndSaveVoiceCommand(userId, {
    transcript: audioResult.output.transcript,
    detectedLanguage: audioResult.output.detectedLanguage,
    rawActions: audioResult.output.actions,
    matchable,
    providerUsed: audioResult.providerUsed,
    demoMode: audioResult.demoMode,
    fallbackUsed: audioResult.fallbackUsed,
    fallbackReason: audioResult.fallbackReason,
    rateLimited: audioResult.rateLimited,
    recommendWebSpeech: audioResult.recommendWebSpeech,
  });
}

export async function parseAndCreateVoiceCommand(
  userId: string,
  transcript: string,
  sourceHint?: "web-speech" | "manual-edit"
): Promise<ParseCommandResponse> {
  const cleanedTranscript = transcript.trim();
  if (!cleanedTranscript) {
    throw new BadRequestError("Transcript cannot be empty");
  }

  const { hints, matchable } = await loadVendorCatalog(userId);
  const parseResult = await parseWithFallback(
    cleanedTranscript,
    hints,
    sourceHint
  );

  return enrichAndSaveVoiceCommand(userId, {
    transcript: cleanedTranscript,
    detectedLanguage: parseResult.parsed.detectedLanguage,
    rawActions: parseResult.parsed.actions,
    matchable,
    providerUsed: parseResult.providerUsed,
    demoMode: parseResult.demoMode,
    fallbackUsed: parseResult.fallbackUsed,
    fallbackReason: parseResult.fallbackReason,
    rateLimited: parseResult.rateLimited,
    recommendWebSpeech: false,
  });
}

export const confirmedActionInputSchema = z.object({
  actionId: z.string().min(1),
  type: z.enum(["ADD_STOCK", "RECORD_SALE", "SET_LOW_STOCK_THRESHOLD"]),
  productId: z.string().min(1).nullable().optional(),
  createNewProduct: z
    .object({
      name: z.string().trim().min(1).max(100),
      category: z.string().trim().min(1).max(50).default("General"),
      unit: z.enum(CANONICAL_UNITS),
      purchasePrice: z.coerce.number().finite().min(0).default(0),
      sellingPrice: z.coerce.number().finite().min(0).default(0),
      lowStockThreshold: z.coerce.number().finite().min(0).default(5),
    })
    .optional(),
  quantity: z.coerce.number().finite().positive("Quantity must be greater than 0"),
  unit: z
    .string()
    .trim()
    .transform((val, ctx) => {
      const norm = normalizeUnit(val);
      if (!norm) {
        ctx.addIssue({
          code: z.ZodIssueCode.custom,
          message: `Invalid unit: ${val}`,
        });
        return z.NEVER;
      }
      return norm;
    }),
  totalCost: z.coerce.number().finite().min(0).nullable().optional(),
  totalRevenue: z.coerce.number().finite().min(0).nullable().optional(),
  unitPrice: z.coerce.number().finite().min(0).nullable().optional(),
  note: z.string().trim().max(300).optional(),
});

export const confirmVoiceCommandSchema = z.object({
  voiceCommandId: z.string().min(1),
  actions: z
    .array(confirmedActionInputSchema)
    .min(1, "Select at least one action to confirm"),
});

export type ConfirmVoiceCommandInput = z.infer<typeof confirmVoiceCommandSchema>;

export interface ConfirmVoiceCommandResult {
  voiceCommandId: string;
  status: VoiceCommandStatus;
  updatedProducts: SerializedProduct[];
  createdTransactions: SerializedTransaction[];
}

export async function confirmVoiceCommand(
  userId: string,
  input: ConfirmVoiceCommandInput
): Promise<ConfirmVoiceCommandResult> {
  return prisma.$transaction(async (tx) => {
    const claim = await tx.voiceCommand.updateMany({
      where: {
        id: input.voiceCommandId,
        userId,
        status: VoiceCommandStatus.PENDING,
      },
      data: {
        status: VoiceCommandStatus.CONFIRMED,
        confirmedAt: new Date(),
      },
    });

    if (claim.count === 0) {
      const existing = await tx.voiceCommand.findFirst({
        where: { id: input.voiceCommandId, userId },
      });
      if (!existing) {
        throw new NotFoundError("Voice command not found");
      }
      if (existing.status === VoiceCommandStatus.CONFIRMED) {
        throw new ConflictError("This voice command has already been confirmed");
      }
      if (existing.status === VoiceCommandStatus.CANCELLED) {
        throw new ConflictError("This voice command was already cancelled");
      }
      throw new ConflictError(
        `Voice command cannot be confirmed from status ${existing.status}`
      );
    }

    const updatedProductsMap = new Map<string, SerializedProduct>();
    const createdTransactions: SerializedTransaction[] = [];

    for (const action of input.actions) {
      let resolvedProductId = action.productId ?? null;

      if (!resolvedProductId && action.createNewProduct) {
        const dup = await tx.product.findFirst({
          where: {
            userId,
            name: { equals: action.createNewProduct.name, mode: "insensitive" },
          },
        });
        if (dup) {
          resolvedProductId = dup.id;
        } else {
          const createdProd = await tx.product.create({
            data: {
              userId,
              name: action.createNewProduct.name,
              category: action.createNewProduct.category,
              unit: action.createNewProduct.unit,
              quantity: 0,
              purchasePrice: action.createNewProduct.purchasePrice,
              sellingPrice: action.createNewProduct.sellingPrice,
              lowStockThreshold: action.createNewProduct.lowStockThreshold,
              aliases: [action.createNewProduct.name.toLowerCase()],
            },
          });
          resolvedProductId = createdProd.id;
        }
      }

      if (!resolvedProductId) {
        throw new BadRequestError(
          `Action ${action.actionId} must reference an existing product or create a new one`
        );
      }

      const mutationType =
        action.type === "ADD_STOCK"
          ? "PURCHASE"
          : action.type === "RECORD_SALE"
            ? "SALE"
            : "SET_LOW_STOCK_THRESHOLD";

      const result = await applyInventoryMutation(tx, {
        userId,
        productId: resolvedProductId,
        type: mutationType,
        quantity: action.quantity,
        unit: action.unit,
        totalCost: action.totalCost ?? null,
        totalRevenue: action.totalRevenue ?? null,
        unitPrice: action.unitPrice ?? null,
        source: TransactionSource.VOICE,
        voiceCommandId: input.voiceCommandId,
        note: action.note ?? null,
      });

      updatedProductsMap.set(result.product.id, result.product);
      if (result.transaction) {
        createdTransactions.push(result.transaction);
      }
    }

    return {
      voiceCommandId: input.voiceCommandId,
      status: VoiceCommandStatus.CONFIRMED,
      updatedProducts: Array.from(updatedProductsMap.values()),
      createdTransactions,
    };
  });
}

export async function cancelVoiceCommand(
  userId: string,
  voiceCommandId: string
): Promise<{ voiceCommandId: string; status: VoiceCommandStatus }> {
  const existing = await prisma.voiceCommand.findFirst({
    where: { id: voiceCommandId, userId },
  });
  if (!existing) {
    throw new NotFoundError("Voice command not found");
  }
  if (existing.status === VoiceCommandStatus.CONFIRMED) {
    throw new ConflictError("Cannot cancel an already confirmed command");
  }

  const updated = await prisma.voiceCommand.update({
    where: { id: voiceCommandId },
    data: { status: VoiceCommandStatus.CANCELLED },
  });

  return {
    voiceCommandId: updated.id,
    status: updated.status,
  };
}
