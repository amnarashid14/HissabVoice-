import { Prisma, type Product } from "@prisma/client";
import { z } from "zod";
import { ConflictError, NotFoundError } from "../errors";
import { prisma } from "../prisma";
import { CANONICAL_UNITS, normalizeUnit } from "../units";

export const createProductSchema = z.object({
  name: z.string().trim().min(1, "Product name is required").max(100),
  aliases: z.array(z.string().trim().min(1).max(60)).max(20).optional().default([]),
  category: z.string().trim().min(1).max(50).optional().default("General"),
  quantity: z.coerce.number().finite().min(0, "Quantity cannot be negative").default(0),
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
  purchasePrice: z.coerce.number().finite().min(0, "Purchase price cannot be negative").default(0),
  sellingPrice: z.coerce.number().finite().min(0, "Selling price cannot be negative").default(0),
  lowStockThreshold: z.coerce
    .number()
    .finite()
    .min(0, "Low stock threshold cannot be negative")
    .default(5),
});

export const updateProductSchema = createProductSchema.partial();

export type CreateProductInput = z.infer<typeof createProductSchema>;
export type UpdateProductInput = z.infer<typeof updateProductSchema>;

export interface SerializedProduct {
  id: string;
  userId: string;
  name: string;
  aliases: string[];
  category: string;
  quantity: number;
  unit: string;
  purchasePrice: number;
  sellingPrice: number;
  lowStockThreshold: number;
  isLowStock: boolean;
  createdAt: string;
  updatedAt: string;
}

export function serializeProduct(product: Product): SerializedProduct {
  const quantity = Number(product.quantity);
  const lowStockThreshold = Number(product.lowStockThreshold);
  return {
    id: product.id,
    userId: product.userId,
    name: product.name,
    aliases: product.aliases,
    category: product.category,
    quantity,
    unit: product.unit,
    purchasePrice: Number(product.purchasePrice),
    sellingPrice: Number(product.sellingPrice),
    lowStockThreshold,
    isLowStock: quantity <= lowStockThreshold,
    createdAt: product.createdAt.toISOString(),
    updatedAt: product.updatedAt.toISOString(),
  };
}

export interface ProductListFilter {
  search?: string;
  category?: string;
  lowStockOnly?: boolean;
}

export async function listProducts(
  userId: string,
  filter: ProductListFilter = {}
): Promise<SerializedProduct[]> {
  const where: Prisma.ProductWhereInput = { userId };

  if (filter.category && filter.category !== "ALL") {
    where.category = filter.category;
  }

  const rows = await prisma.product.findMany({
    where,
    orderBy: [{ name: "asc" }],
  });

  let serialized = rows.map(serializeProduct);

  if (filter.search && filter.search.trim()) {
    const q = filter.search.trim().toLowerCase();
    serialized = serialized.filter(
      (p) =>
        p.name.toLowerCase().includes(q) ||
        p.category.toLowerCase().includes(q) ||
        p.aliases.some((alias) => alias.toLowerCase().includes(q))
    );
  }

  if (filter.lowStockOnly) {
    serialized = serialized.filter((p) => p.isLowStock);
  }

  return serialized;
}

export async function getProductById(
  userId: string,
  productId: string
): Promise<SerializedProduct> {
  const product = await prisma.product.findFirst({
    where: { id: productId, userId },
  });
  if (!product) {
    throw new NotFoundError("Product not found");
  }
  return serializeProduct(product);
}

export async function createProduct(
  userId: string,
  input: CreateProductInput
): Promise<SerializedProduct> {
  const existing = await prisma.product.findFirst({
    where: {
      userId,
      name: { equals: input.name, mode: "insensitive" },
    },
  });

  if (existing) {
    throw new ConflictError(`A product named "${existing.name}" already exists`);
  }

  const created = await prisma.product.create({
    data: {
      userId,
      name: input.name,
      aliases: input.aliases,
      category: input.category,
      quantity: input.quantity,
      unit: input.unit,
      purchasePrice: input.purchasePrice,
      sellingPrice: input.sellingPrice,
      lowStockThreshold: input.lowStockThreshold,
    },
  });

  return serializeProduct(created);
}

export async function updateProduct(
  userId: string,
  productId: string,
  input: UpdateProductInput
): Promise<SerializedProduct> {
  const existing = await prisma.product.findFirst({
    where: { id: productId, userId },
  });
  if (!existing) {
    throw new NotFoundError("Product not found");
  }

  if (input.name && input.name.toLowerCase() !== existing.name.toLowerCase()) {
    const duplicate = await prisma.product.findFirst({
      where: {
        userId,
        name: { equals: input.name, mode: "insensitive" },
        NOT: { id: productId },
      },
    });
    if (duplicate) {
      throw new ConflictError(`A product named "${duplicate.name}" already exists`);
    }
  }

  const updated = await prisma.product.update({
    where: { id: productId },
    data: {
      name: input.name,
      aliases: input.aliases,
      category: input.category,
      quantity: input.quantity,
      unit: input.unit,
      purchasePrice: input.purchasePrice,
      sellingPrice: input.sellingPrice,
      lowStockThreshold: input.lowStockThreshold,
    },
  });

  return serializeProduct(updated);
}

export async function deleteProduct(
  userId: string,
  productId: string
): Promise<void> {
  const existing = await prisma.product.findFirst({
    where: { id: productId, userId },
  });
  if (!existing) {
    throw new NotFoundError("Product not found");
  }
  await prisma.product.delete({ where: { id: productId } });
}
