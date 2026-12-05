import {
  Prisma,
  TransactionSource,
  TransactionType,
  type InventoryTransaction,
  type Product,
} from "@prisma/client";
import { z } from "zod";
import { BadRequestError, NotFoundError, UnprocessableError } from "../errors";
import { prisma } from "../prisma";
import {
  CANONICAL_UNITS,
  convertQuantity,
  normalizeUnit,
  roundCurrency,
  roundQuantity,
} from "../units";
import { serializeProduct, type SerializedProduct } from "./product-service";

export const manualTransactionSchema = z.object({
  productId: z.string().min(1, "Product is required"),
  type: z.enum(["PURCHASE", "SALE", "ADJUSTMENT"]),
  quantity: z.coerce.number().finite(),
  unit: z
    .string()
    .trim()
    .transform((val, ctx) => {
      const normalized = normalizeUnit(val);
      if (!normalized) {
        ctx.addIssue({
          code: z.ZodIssueCode.custom,
          message: `Unit must be one of: ${CANONICAL_UNITS.join(", ")}`,
        });
        return z.NEVER;
      }
      return normalized;
    }),
  totalCost: z.coerce.number().finite().min(0).nullable().optional(),
  totalRevenue: z.coerce.number().finite().min(0).nullable().optional(),
  unitPrice: z.coerce.number().finite().min(0).nullable().optional(),
  adjustmentDirection: z.enum(["ADD", "SUBTRACT", "SET"]).optional(),
  note: z.string().trim().max(300).optional(),
});

export type ManualTransactionInput = z.infer<typeof manualTransactionSchema>;

export interface SerializedTransaction {
  id: string;
  userId: string;
  productId: string;
  productName: string;
  productUnit: string;
  type: TransactionType;
  quantity: number;
  unit: string;
  totalCost: number | null;
  totalRevenue: number | null;
  source: TransactionSource;
  voiceCommandId: string | null;
  note: string | null;
  createdAt: string;
}

export function serializeTransaction(
  tx: InventoryTransaction & { product?: Pick<Product, "name" | "unit"> }
): SerializedTransaction {
  return {
    id: tx.id,
    userId: tx.userId,
    productId: tx.productId,
    productName: tx.product?.name ?? "",
    productUnit: tx.product?.unit ?? tx.unit,
    type: tx.type,
    quantity: Number(tx.quantity),
    unit: tx.unit,
    totalCost: tx.totalCost !== null ? Number(tx.totalCost) : null,
    totalRevenue: tx.totalRevenue !== null ? Number(tx.totalRevenue) : null,
    source: tx.source,
    voiceCommandId: tx.voiceCommandId,
    note: tx.note,
    createdAt: tx.createdAt.toISOString(),
  };
}

export interface MutationParams {
  userId: string;
  productId: string;
  type: "PURCHASE" | "SALE" | "ADJUSTMENT" | "SET_LOW_STOCK_THRESHOLD";
  quantity: number;
  unit: string;
  totalCost?: number | null;
  totalRevenue?: number | null;
  unitPrice?: number | null;
  adjustmentDirection?: "ADD" | "SUBTRACT" | "SET";
  source: TransactionSource;
  voiceCommandId?: string | null;
  note?: string | null;
}

export interface MutationResult {
  product: SerializedProduct;
  transaction: SerializedTransaction | null;
}

/**
 * Pure stock-math calculation shared by tests and DB transactions.
 */
export function computeStockMutation(params: {
  currentQuantity: number;
  productUnit: string;
  productPurchasePrice: number;
  productSellingPrice: number;
  mutationType: "PURCHASE" | "SALE" | "ADJUSTMENT" | "SET_LOW_STOCK_THRESHOLD";
  inputQuantity: number;
  inputUnit: string;
  totalCost?: number | null;
  totalRevenue?: number | null;
  unitPrice?: number | null;
  adjustmentDirection?: "ADD" | "SUBTRACT" | "SET";
}): {
  convertedQty: number;
  nextQuantity: number;
  nextPurchasePrice: number;
  nextLowStockThreshold?: number;
  resolvedTotalCost: number | null;
  resolvedTotalRevenue: number | null;
} {
  const {
    currentQuantity,
    productUnit,
    productPurchasePrice,
    productSellingPrice,
    mutationType,
    inputQuantity,
    inputUnit,
    totalCost,
    totalRevenue,
    unitPrice,
    adjustmentDirection,
  } = params;

  const convertedQty = convertQuantity(inputQuantity, inputUnit, productUnit);

  if (mutationType === "SET_LOW_STOCK_THRESHOLD") {
    if (convertedQty < 0) {
      throw new BadRequestError("Low stock threshold cannot be negative");
    }
    return {
      convertedQty,
      nextQuantity: currentQuantity,
      nextPurchasePrice: productPurchasePrice,
      nextLowStockThreshold: convertedQty,
      resolvedTotalCost: null,
      resolvedTotalRevenue: null,
    };
  }

  if (mutationType === "PURCHASE") {
    if (convertedQty <= 0) {
      throw new BadRequestError("Purchase quantity must be greater than zero");
    }
    const nextQuantity = roundQuantity(currentQuantity + convertedQty);
    let resolvedTotalCost: number | null = null;
    if (totalCost !== undefined && totalCost !== null) {
      resolvedTotalCost = roundCurrency(totalCost);
    } else if (unitPrice !== undefined && unitPrice !== null) {
      resolvedTotalCost = roundCurrency(unitPrice * inputQuantity);
    } else if (productPurchasePrice > 0) {
      resolvedTotalCost = roundCurrency(productPurchasePrice * convertedQty);
    }

    const nextPurchasePrice =
      resolvedTotalCost !== null && convertedQty > 0
        ? roundCurrency(resolvedTotalCost / convertedQty)
        : productPurchasePrice;

    return {
      convertedQty,
      nextQuantity,
      nextPurchasePrice,
      resolvedTotalCost,
      resolvedTotalRevenue: null,
    };
  }

  if (mutationType === "SALE") {
    if (convertedQty <= 0) {
      throw new BadRequestError("Sale quantity must be greater than zero");
    }
    const nextQuantity = roundQuantity(currentQuantity - convertedQty);
    if (nextQuantity < 0) {
      throw new UnprocessableError(
        `Insufficient stock: available ${currentQuantity} ${productUnit}, cannot sell ${convertedQty} ${productUnit}`
      );
    }

    let resolvedTotalRevenue: number | null = null;
    if (totalRevenue !== undefined && totalRevenue !== null) {
      resolvedTotalRevenue = roundCurrency(totalRevenue);
    } else if (unitPrice !== undefined && unitPrice !== null) {
      resolvedTotalRevenue = roundCurrency(unitPrice * inputQuantity);
    } else if (productSellingPrice > 0) {
      resolvedTotalRevenue = roundCurrency(productSellingPrice * convertedQty);
    }

    return {
      convertedQty,
      nextQuantity,
      nextPurchasePrice: productPurchasePrice,
      resolvedTotalCost: null,
      resolvedTotalRevenue,
    };
  }

  // ADJUSTMENT
  let nextQuantity: number;
  let loggedQty = convertedQty;
  if (adjustmentDirection === "SET") {
    if (convertedQty < 0) {
      throw new UnprocessableError("Adjusted stock cannot be negative");
    }
    nextQuantity = convertedQty;
    loggedQty = roundQuantity(Math.abs(convertedQty - currentQuantity));
  } else if (adjustmentDirection === "SUBTRACT") {
    if (convertedQty <= 0) {
      throw new BadRequestError("Adjustment quantity must be greater than zero");
    }
    nextQuantity = roundQuantity(currentQuantity - convertedQty);
  } else {
    // ADD or signed delta
    nextQuantity = roundQuantity(currentQuantity + convertedQty);
    loggedQty = roundQuantity(Math.abs(convertedQty));
  }

  if (nextQuantity < 0) {
    throw new UnprocessableError(
      `Adjustment would result in negative stock (${nextQuantity} ${productUnit})`
    );
  }

  return {
    convertedQty: loggedQty,
    nextQuantity,
    nextPurchasePrice: productPurchasePrice,
    resolvedTotalCost: null,
    resolvedTotalRevenue: null,
  };
}

/**
 * Shared mutation executor inside an existing Prisma transaction.
 * Used identically by BOTH manual endpoints and voice confirm endpoints.
 */
export async function applyInventoryMutation(
  tx: Prisma.TransactionClient,
  params: MutationParams
): Promise<MutationResult> {
  const product = await tx.product.findFirst({
    where: { id: params.productId, userId: params.userId },
  });
  if (!product) {
    throw new NotFoundError("Product not found");
  }

  const computed = computeStockMutation({
    currentQuantity: Number(product.quantity),
    productUnit: product.unit,
    productPurchasePrice: Number(product.purchasePrice),
    productSellingPrice: Number(product.sellingPrice),
    mutationType: params.type,
    inputQuantity: params.quantity,
    inputUnit: params.unit,
    totalCost: params.totalCost,
    totalRevenue: params.totalRevenue,
    unitPrice: params.unitPrice,
    adjustmentDirection: params.adjustmentDirection,
  });

  if (params.type === "SET_LOW_STOCK_THRESHOLD") {
    const updatedProduct = await tx.product.update({
      where: { id: product.id },
      data: {
        lowStockThreshold: computed.nextLowStockThreshold,
      },
    });
    return {
      product: serializeProduct(updatedProduct),
      transaction: null,
    };
  }

  const updatedProduct = await tx.product.update({
    where: { id: product.id },
    data: {
      quantity: computed.nextQuantity,
      purchasePrice: computed.nextPurchasePrice,
    },
  });

  const createdTx = await tx.inventoryTransaction.create({
    data: {
      userId: params.userId,
      productId: product.id,
      type: params.type,
      quantity: computed.convertedQty,
      unit: product.unit,
      totalCost: computed.resolvedTotalCost,
      totalRevenue: computed.resolvedTotalRevenue,
      source: params.source,
      voiceCommandId: params.voiceCommandId ?? null,
      note: params.note ?? null,
    },
    include: {
      product: {
        select: { name: true, unit: true },
      },
    },
  });

  return {
    product: serializeProduct(updatedProduct),
    transaction: serializeTransaction(createdTx),
  };
}

export async function recordManualTransaction(
  userId: string,
  input: ManualTransactionInput
): Promise<MutationResult> {
  return prisma.$transaction(async (tx) => {
    return applyInventoryMutation(tx, {
      userId,
      productId: input.productId,
      type: input.type,
      quantity: input.quantity,
      unit: input.unit,
      totalCost: input.totalCost ?? null,
      totalRevenue: input.totalRevenue ?? null,
      unitPrice: input.unitPrice ?? null,
      adjustmentDirection: input.adjustmentDirection,
      source: TransactionSource.MANUAL,
      note: input.note ?? null,
    });
  });
}

export interface TransactionFilters {
  type?: TransactionType;
  productId?: string;
  source?: TransactionSource;
  date?: string; // YYYY-MM-DD
  limit?: number;
}

export async function listTransactions(
  userId: string,
  filters: TransactionFilters = {}
): Promise<SerializedTransaction[]> {
  const where: Prisma.InventoryTransactionWhereInput = { userId };

  if (filters.type) where.type = filters.type;
  if (filters.productId) where.productId = filters.productId;
  if (filters.source) where.source = filters.source;

  if (filters.date) {
    const start = new Date(`${filters.date}T00:00:00.000Z`);
    const end = new Date(`${filters.date}T23:59:59.999Z`);
    if (!Number.isNaN(start.getTime())) {
      where.createdAt = { gte: start, lte: end };
    }
  }

  const rows = await prisma.inventoryTransaction.findMany({
    where,
    include: {
      product: {
        select: { name: true, unit: true },
      },
    },
    orderBy: { createdAt: "desc" },
    take: Math.min(filters.limit ?? 100, 250),
  });

  return rows.map(serializeTransaction);
}
