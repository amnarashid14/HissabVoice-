import { z } from "zod";

export const createProductSchema = z.object({
  name: z.string().trim().min(1, "Product name is required").max(120),
  aliases: z.array(z.string().trim().min(1).max(80)).max(20).optional().default([]),
  category: z.string().trim().min(1, "Category is required").max(60),
  quantity: z.coerce.number().min(0, "Quantity cannot be negative").max(1_000_000),
  unit: z.string().trim().min(1, "Unit is required").max(30),
  purchaseCost: z.coerce.number().min(0, "Purchase cost cannot be negative").max(10_000_000),
  sellingPrice: z.coerce.number().min(0, "Selling price cannot be negative").max(10_000_000),
  lowStockThreshold: z.coerce
    .number()
    .min(0, "Low-stock threshold cannot be negative")
    .max(1_000_000),
});

export const updateProductSchema = createProductSchema.partial().refine(
  (data) => Object.keys(data).length > 0,
  { message: "At least one field must be provided for update" }
);

export const manualTransactionSchema = z.object({
  productId: z.string().trim().min(1, "Product is required"),
  type: z.enum(["STOCK_ADDITION", "SALE"]),
  quantity: z.coerce.number().positive("Quantity must be greater than zero").max(1_000_000),
  unit: z.string().trim().min(1, "Unit is required").max(30).optional(),
  totalCost: z.coerce.number().min(0).max(100_000_000).optional().nullable(),
  totalSellingPrice: z.coerce.number().min(0).max(100_000_000).optional().nullable(),
});

export type CreateProductInput = z.infer<typeof createProductSchema>;
export type UpdateProductInput = z.infer<typeof updateProductSchema>;
export type ManualTransactionInput = z.infer<typeof manualTransactionSchema>;
