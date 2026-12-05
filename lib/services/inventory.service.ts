import { Prisma, TransactionSource, TransactionType } from "@prisma/client";
import { prisma } from "@/lib/prisma";
import {
  CreateProductInput,
  ManualTransactionInput,
  UpdateProductInput,
} from "@/lib/validations/product";
import {
  InventorySummaryDTO,
  InventoryTransactionDTO,
  ProductDTO,
} from "@/types";

export function toProductDTO(product: {
  id: string;
  name: string;
  aliases: string[];
  category: string;
  quantity: number;
  unit: string;
  purchaseCost: number;
  sellingPrice: number;
  lowStockThreshold: number;
  createdAt: Date;
  updatedAt: Date;
}): ProductDTO {
  return {
    id: product.id,
    name: product.name,
    aliases: product.aliases,
    category: product.category,
    quantity: product.quantity,
    unit: product.unit,
    purchaseCost: product.purchaseCost,
    sellingPrice: product.sellingPrice,
    lowStockThreshold: product.lowStockThreshold,
    isLowStock: product.quantity <= product.lowStockThreshold,
    isOutOfStock: product.quantity <= 0,
    createdAt: product.createdAt.toISOString(),
    updatedAt: product.updatedAt.toISOString(),
  };
}

export function toTransactionDTO(tx: {
  id: string;
  productId: string;
  type: TransactionType;
  quantity: number;
  unit: string;
  totalCost: number | null;
  totalSellingPrice: number | null;
  source: TransactionSource;
  voiceCommandId: string | null;
  createdAt: Date;
  product: { name: string };
  voiceCommand?: { originalTranscript: string } | null;
}): InventoryTransactionDTO {
  return {
    id: tx.id,
    productId: tx.productId,
    productName: tx.product.name,
    type: tx.type,
    quantity: tx.quantity,
    unit: tx.unit,
    totalCost: tx.totalCost,
    totalSellingPrice: tx.totalSellingPrice,
    source: tx.source,
    voiceCommandId: tx.voiceCommandId,
    transcript: tx.voiceCommand?.originalTranscript ?? null,
    createdAt: tx.createdAt.toISOString(),
  };
}

export async function listProducts(
  userId: string,
  filters?: {
    search?: string;
    category?: string;
    lowStockOnly?: boolean;
  }
): Promise<ProductDTO[]> {
  const where: Prisma.ProductWhereInput = { userId };

  if (filters?.category && filters.category !== "ALL") {
    where.category = filters.category;
  }

  if (filters?.search?.trim()) {
    const q = filters.search.trim();
    where.OR = [
      { name: { contains: q, mode: "insensitive" } },
      { category: { contains: q, mode: "insensitive" } },
      { aliases: { hasSome: [q.toLowerCase(), q] } },
    ];
  }

  const products = await prisma.product.findMany({
    where,
    orderBy: [{ name: "asc" }],
  });

  let dtos = products.map(toProductDTO);

  if (filters?.search?.trim()) {
    const qLower = filters.search.trim().toLowerCase();
    // Also support partial alias match in memory cleanly
    const allUserProducts =
      dtos.length > 0
        ? dtos
        : (
            await prisma.product.findMany({
              where: {
                userId,
                ...(filters?.category && filters.category !== "ALL"
                  ? { category: filters.category }
                  : {}),
              },
              orderBy: { name: "asc" },
            })
          )
            .filter(
              (p) =>
                p.name.toLowerCase().includes(qLower) ||
                p.category.toLowerCase().includes(qLower) ||
                p.aliases.some((a) => a.toLowerCase().includes(qLower))
            )
            .map(toProductDTO);
    dtos = allUserProducts;
  }

  if (filters?.lowStockOnly) {
    dtos = dtos.filter((p) => p.isLowStock);
  }

  return dtos;
}

export async function getProductById(userId: string, id: string) {
  const product = await prisma.product.findFirst({
    where: { id, userId },
  });
  return product ? toProductDTO(product) : null;
}

export async function createProduct(userId: string, input: CreateProductInput) {
  const normalizedAliases = Array.from(
    new Set(
      [input.name.toLowerCase(), ...(input.aliases ?? [])]
        .map((a) => a.trim())
        .filter(Boolean)
    )
  );

  const product = await prisma.product.create({
    data: {
      name: input.name,
      aliases: normalizedAliases,
      category: input.category,
      quantity: input.quantity,
      unit: input.unit,
      purchaseCost: input.purchaseCost,
      sellingPrice: input.sellingPrice,
      lowStockThreshold: input.lowStockThreshold,
      userId,
    },
  });

  return toProductDTO(product);
}

export async function updateProduct(
  userId: string,
  id: string,
  input: UpdateProductInput
) {
  const existing = await prisma.product.findFirst({
    where: { id, userId },
  });

  if (!existing) {
    return null;
  }

  const updated = await prisma.product.update({
    where: { id },
    data: {
      ...(input.name !== undefined ? { name: input.name } : {}),
      ...(input.aliases !== undefined ? { aliases: input.aliases } : {}),
      ...(input.category !== undefined ? { category: input.category } : {}),
      ...(input.quantity !== undefined ? { quantity: input.quantity } : {}),
      ...(input.unit !== undefined ? { unit: input.unit } : {}),
      ...(input.purchaseCost !== undefined ? { purchaseCost: input.purchaseCost } : {}),
      ...(input.sellingPrice !== undefined ? { sellingPrice: input.sellingPrice } : {}),
      ...(input.lowStockThreshold !== undefined
        ? { lowStockThreshold: input.lowStockThreshold }
        : {}),
    },
  });

  return toProductDTO(updated);
}

export async function deleteProduct(userId: string, id: string): Promise<boolean> {
  const existing = await prisma.product.findFirst({
    where: { id, userId },
  });
  if (!existing) return false;

  await prisma.product.delete({ where: { id } });
  return true;
}

export async function recordManualTransaction(
  userId: string,
  input: ManualTransactionInput
) {
  return prisma.$transaction(async (tx) => {
    const product = await tx.product.findFirst({
      where: { id: input.productId, userId },
    });

    if (!product) {
      throw new Error("PRODUCT_NOT_FOUND");
    }

    if (input.type === "SALE" && product.quantity < input.quantity) {
      throw new Error(
        `INSUFFICIENT_STOCK:Only ${product.quantity} ${product.unit} of ${product.name} available.`
      );
    }

    const nextQuantity =
      input.type === "STOCK_ADDITION"
        ? product.quantity + input.quantity
        : product.quantity - input.quantity;

    const unit = input.unit || product.unit;
    const computedCost =
      input.type === "STOCK_ADDITION"
        ? input.totalCost ?? product.purchaseCost * input.quantity
        : null;
    const computedSellingPrice =
      input.type === "SALE"
        ? input.totalSellingPrice ?? product.sellingPrice * input.quantity
        : null;

    const updatedProduct = await tx.product.update({
      where: { id: product.id },
      data: { quantity: nextQuantity },
    });

    const transaction = await tx.inventoryTransaction.create({
      data: {
        productId: product.id,
        type: input.type,
        quantity: input.quantity,
        unit,
        totalCost: computedCost,
        totalSellingPrice: computedSellingPrice,
        source: "MANUAL",
      },
      include: {
        product: { select: { name: true } },
        voiceCommand: { select: { originalTranscript: true } },
      },
    });

    return {
      product: toProductDTO(updatedProduct),
      transaction: toTransactionDTO(transaction),
    };
  });
}

export async function listTransactions(
  userId: string,
  options?: {
    productId?: string;
    type?: TransactionType;
    source?: TransactionSource;
    limit?: number;
  }
): Promise<InventoryTransactionDTO[]> {
  const transactions = await prisma.inventoryTransaction.findMany({
    where: {
      product: { userId },
      ...(options?.productId ? { productId: options.productId } : {}),
      ...(options?.type ? { type: options.type } : {}),
      ...(options?.source ? { source: options.source } : {}),
    },
    include: {
      product: { select: { name: true } },
      voiceCommand: { select: { originalTranscript: true } },
    },
    orderBy: { createdAt: "desc" },
    take: options?.limit ?? 50,
  });

  return transactions.map(toTransactionDTO);
}

export async function getInventorySummary(userId: string): Promise<InventorySummaryDTO> {
  const [products, recentTx] = await Promise.all([
    prisma.product.findMany({
      where: { userId },
      orderBy: { name: "asc" },
    }),
    listTransactions(userId, { limit: 8 }),
  ]);

  const productDTOs = products.map(toProductDTO);
  const lowStockProducts = productDTOs
    .filter((p) => p.isLowStock)
    .sort((a, b) => a.quantity - b.quantity);

  const totalInventoryValue = productDTOs.reduce(
    (sum, p) => sum + p.quantity * p.purchaseCost,
    0
  );

  const totalStockUnits = productDTOs.reduce((sum, p) => sum + p.quantity, 0);

  return {
    totalProducts: productDTOs.length,
    totalStockUnits: Number(totalStockUnits.toFixed(2)),
    lowStockCount: lowStockProducts.length,
    outOfStockCount: productDTOs.filter((p) => p.isOutOfStock).length,
    totalInventoryValue: Math.round(totalInventoryValue),
    recentTransactionsCount: recentTx.length,
    lowStockProducts,
    recentTransactions: recentTx,
  };
}
