import { TransactionSource, TransactionType } from "@prisma/client";
import { NextRequest, NextResponse } from "next/server";
import { z } from "zod";
import { requireAuth } from "@/lib/auth";
import { handleApiError } from "@/lib/errors";
import {
  listTransactions,
  manualTransactionSchema,
  recordManualTransaction,
} from "@/lib/services/inventory-service";

export const runtime = "nodejs";

const filterQuerySchema = z.object({
  type: z.nativeEnum(TransactionType).optional(),
  productId: z.string().min(1).optional(),
  source: z.nativeEnum(TransactionSource).optional(),
  date: z
    .string()
    .regex(/^\d{4}-\d{2}-\d{2}$/, "Date must be YYYY-MM-DD")
    .optional(),
  limit: z.coerce.number().int().min(1).max(250).optional(),
});

export async function GET(req: NextRequest) {
  try {
    const user = await requireAuth();
    const { searchParams } = new URL(req.url);

    const parsed = filterQuerySchema.parse({
      type: searchParams.get("type") || undefined,
      productId: searchParams.get("productId") || undefined,
      source: searchParams.get("source") || undefined,
      date: searchParams.get("date") || undefined,
      limit: searchParams.get("limit") || undefined,
    });

    const transactions = await listTransactions(user.id, parsed);
    return NextResponse.json({ transactions });
  } catch (error) {
    return handleApiError(error);
  }
}

export async function POST(req: NextRequest) {
  try {
    const user = await requireAuth();
    const body: unknown = await req.json();
    const input = manualTransactionSchema.parse(body);
    const result = await recordManualTransaction(user.id, input);
    return NextResponse.json(result, { status: 201 });
  } catch (error) {
    return handleApiError(error);
  }
}
