import { Prisma } from "@prisma/client";
import { prisma } from "@/lib/prisma";
import {
  toProductDTO,
  toTransactionDTO,
} from "@/lib/services/inventory.service";
import { resolveProductCandidates } from "@/lib/services/product-matcher";
import { ConfirmVoiceActionInput } from "@/lib/validations/voice";
import { parseVoiceTranscript } from "@/lib/voice/parser";
import { getVoiceProvider } from "@/lib/voice/provider-factory";
import { MockVoiceProvider } from "@/lib/voice/providers/mock.provider";
import { TranscribeAudioInput } from "@/lib/voice/voice.interface";
import { VoiceLanguageCode, VoiceParseResult } from "@/types";

export async function transcribeAndLogVoiceCommand(
  userId: string,
  input: TranscribeAudioInput
) {
  // Sample commands and typed text fallbacks explicitly route to MockVoiceProvider
  // (marked isMock: true) so real ASR providers are only invoked for actual audio.
  const useMockFallback =
    !input.audioBuffer && Boolean(input.mockCommandId || input.mockTranscript);
  const provider = useMockFallback
    ? new MockVoiceProvider()
    : getVoiceProvider().provider;
  const result = await provider.transcribe(input);

  const command = await prisma.voiceCommand.create({
    data: {
      originalTranscript: result.transcript,
      language: result.detectedLanguage,
      status: "TRANSCRIBED",
      asrProvider: result.provider,
      isMock: result.isMock,
      userId,
    },
  });

  return {
    voiceCommandId: command.id,
    transcript: result.transcript,
    detectedLanguage: result.detectedLanguage,
    provider: result.provider,
    isMock: result.isMock,
    notice: result.notice ?? null,
  };
}

export async function parseAndResolveVoiceCommand(
  userId: string,
  params: {
    voiceCommandId?: string;
    transcript: string;
    language: VoiceLanguageCode;
    isMock?: boolean;
    asrProvider?: string;
  }
): Promise<VoiceParseResult> {
  const parsed = parseVoiceTranscript(params.transcript, params.language);
  const products = await prisma.product.findMany({
    where: { userId },
    orderBy: { name: "asc" },
  });

  const resolution = resolveProductCandidates(parsed.productName, products);

  const needsClarification =
    parsed.action === "UNKNOWN_OR_AMBIGUOUS" ||
    parsed.missingFields.length > 0 ||
    resolution.status !== "EXACT_MATCH";

  let clarificationMessage: string | null = parsed.clarificationPrompt;
  if (!clarificationMessage) {
    if (resolution.status === "MULTIPLE_MATCHES") {
      clarificationMessage = `Multiple products matched "${parsed.productName}". Please select the exact item below.`;
    } else if (resolution.status === "NOT_FOUND") {
      clarificationMessage = `No product named "${parsed.productName}" was found. Select an existing product or create a new one.`;
    } else if (resolution.status === "NO_PRODUCT_NAME") {
      clarificationMessage = "Please choose which product this command refers to.";
    }
  }

  const nextStatus = needsClarification ? "CLARIFICATION_NEEDED" : "PARSED";

  let commandRecord;
  if (params.voiceCommandId) {
    const existing = await prisma.voiceCommand.findFirst({
      where: { id: params.voiceCommandId, userId },
    });
    if (existing) {
      commandRecord = await prisma.voiceCommand.update({
        where: { id: existing.id },
        data: {
          originalTranscript: params.transcript,
          language: parsed.detectedLanguage,
          parsedAction: parsed as unknown as Prisma.InputJsonValue,
          status: nextStatus,
        },
      });
    }
  }

  if (!commandRecord) {
    commandRecord = await prisma.voiceCommand.create({
      data: {
        originalTranscript: params.transcript,
        language: parsed.detectedLanguage,
        parsedAction: parsed as unknown as Prisma.InputJsonValue,
        status: nextStatus,
        asrProvider: params.asrProvider ?? "manual-transcript",
        isMock: params.isMock ?? true,
        userId,
      },
    });
  }

  return {
    voiceCommandId: commandRecord.id,
    transcript: commandRecord.originalTranscript,
    language: parsed.detectedLanguage,
    isMock: commandRecord.isMock,
    asrProvider: commandRecord.asrProvider,
    parsed,
    resolutionStatus: resolution.status,
    matchedProduct: resolution.matchedProduct,
    candidateProducts: resolution.candidateProducts,
    requiresConfirmation: parsed.action !== "CHECK_STOCK",
    canExecuteImmediately:
      parsed.action === "CHECK_STOCK" &&
      resolution.status === "EXACT_MATCH" &&
      !needsClarification,
    clarificationMessage,
  };
}

export async function confirmVoiceAction(
  userId: string,
  input: ConfirmVoiceActionInput
) {
  return prisma.$transaction(async (tx) => {
    const command = await tx.voiceCommand.findFirst({
      where: { id: input.voiceCommandId, userId },
    });

    if (!command) {
      throw new Error("VOICE_COMMAND_NOT_FOUND");
    }

    if (command.status === "CONFIRMED") {
      throw new Error("ALREADY_CONFIRMED");
    }

    let product = input.productId
      ? await tx.product.findFirst({ where: { id: input.productId, userId } })
      : null;

    if (!product && input.createProduct) {
      const existingByName = await tx.product.findFirst({
        where: {
          userId,
          name: { equals: input.createProduct.name, mode: "insensitive" },
        },
      });

      if (existingByName) {
        product = existingByName;
      } else {
        product = await tx.product.create({
          data: {
            name: input.createProduct.name,
            aliases: [input.createProduct.name.toLowerCase()],
            category: input.createProduct.category,
            quantity: 0,
            unit: input.createProduct.unit,
            purchaseCost: input.createProduct.purchaseCost,
            sellingPrice: input.createProduct.sellingPrice,
            lowStockThreshold: input.createProduct.lowStockThreshold,
            userId,
          },
        });
      }
    }

    if (!product) {
      throw new Error("PRODUCT_REQUIRED");
    }

    if (input.action === "CHECK_STOCK") {
      await tx.voiceCommand.update({
        where: { id: command.id },
        data: { status: "CONFIRMED" },
      });

      const dto = toProductDTO(product);
      return {
        action: input.action,
        message: `${dto.name}: ${dto.quantity} ${dto.unit} currently in stock${
          dto.isLowStock ? " (Low stock alert!)" : ""
        }.`,
        product: dto,
        transaction: null,
      };
    }

    if (input.action === "SET_LOW_STOCK_THRESHOLD") {
      if (input.threshold === null || input.threshold === undefined || input.threshold < 0) {
        throw new Error("INVALID_THRESHOLD");
      }

      const updated = await tx.product.update({
        where: { id: product.id },
        data: { lowStockThreshold: input.threshold },
      });

      await tx.voiceCommand.update({
        where: { id: command.id },
        data: { status: "CONFIRMED" },
      });

      const dto = toProductDTO(updated);
      return {
        action: input.action,
        message: `Low-stock alert for ${dto.name} set to ${dto.lowStockThreshold} ${dto.unit}.`,
        product: dto,
        transaction: null,
      };
    }

    // Inventory-changing actions: ADD_STOCK or RECORD_SALE
    if (!input.quantity || input.quantity <= 0) {
      throw new Error("INVALID_QUANTITY");
    }

    if (input.action === "RECORD_SALE" && product.quantity < input.quantity) {
      throw new Error(
        `INSUFFICIENT_STOCK:Only ${product.quantity} ${product.unit} of ${product.name} in stock.`
      );
    }

    const nextQuantity =
      input.action === "ADD_STOCK"
        ? product.quantity + input.quantity
        : product.quantity - input.quantity;

    const unit = input.unit || product.unit;
    const totalCost =
      input.action === "ADD_STOCK"
        ? input.totalCost ?? product.purchaseCost * input.quantity
        : null;
    const totalSellingPrice =
      input.action === "RECORD_SALE"
        ? input.totalSellingPrice ?? product.sellingPrice * input.quantity
        : null;

    // Update unit purchaseCost if vendor supplied totalCost on ADD_STOCK
    const updatedPurchaseCost =
      input.action === "ADD_STOCK" &&
      input.totalCost !== null &&
      input.totalCost !== undefined &&
      input.totalCost > 0
        ? Number((input.totalCost / input.quantity).toFixed(2))
        : product.purchaseCost;

    const updatedProduct = await tx.product.update({
      where: { id: product.id },
      data: {
        quantity: nextQuantity,
        purchaseCost: updatedPurchaseCost,
      },
    });

    const transaction = await tx.inventoryTransaction.create({
      data: {
        productId: product.id,
        type: input.action === "ADD_STOCK" ? "STOCK_ADDITION" : "SALE",
        quantity: input.quantity,
        unit,
        totalCost,
        totalSellingPrice,
        source: "VOICE",
        voiceCommandId: command.id,
      },
      include: {
        product: { select: { name: true } },
        voiceCommand: { select: { originalTranscript: true } },
      },
    });

    await tx.voiceCommand.update({
      where: { id: command.id },
      data: { status: "CONFIRMED" },
    });

    const productDTO = toProductDTO(updatedProduct);
    return {
      action: input.action,
      message:
        input.action === "ADD_STOCK"
          ? `Added ${input.quantity} ${unit} of ${productDTO.name}. New stock: ${productDTO.quantity} ${productDTO.unit}.`
          : `Recorded sale of ${input.quantity} ${unit} of ${productDTO.name}. Remaining stock: ${productDTO.quantity} ${productDTO.unit}.`,
      product: productDTO,
      transaction: toTransactionDTO(transaction),
    };
  });
}

export async function cancelVoiceCommand(userId: string, voiceCommandId: string) {
  const existing = await prisma.voiceCommand.findFirst({
    where: { id: voiceCommandId, userId },
  });

  if (!existing) {
    return null;
  }

  return prisma.voiceCommand.update({
    where: { id: existing.id },
    data: { status: "CANCELLED" },
  });
}
