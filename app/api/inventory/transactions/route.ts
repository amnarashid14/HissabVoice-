import { TransactionSource, TransactionType } from "@prisma/client";
import { NextRequest } from "next/server";
import { getActiveVendorUser } from "@/lib/services/demo-user";
import {
  listTransactions,
  recordManualTransaction,
} from "@/lib/services/inventory.service";
import { apiError, apiSuccess, handleApiError } from "@/lib/utils/api-response";
import { manualTransactionSchema } from "@/lib/validations/product";

export async function GET(request: NextRequest) {
  try {
    const user = await getActiveVendorUser();
    const { searchParams } = new URL(request.url);
    const productId = searchParams.get("productId") ?? undefined;
    const typeParam = searchParams.get("type");
    const sourceParam = searchParams.get("source");
    const limitParam = searchParams.get("limit");

    const type =
      typeParam === "STOCK_ADDITION" || typeParam === "SALE"
        ? (typeParam as TransactionType)
        : undefined;
    const source =
      sourceParam === "MANUAL" || sourceParam === "VOICE"
        ? (sourceParam as TransactionSource)
        : undefined;
    const limit = limitParam ? Math.min(Math.max(Number(limitParam) || 50, 1), 200) : 50;

    const transactions = await listTransactions(user.id, {
      productId,
      type,
      source,
      limit,
    });

    return apiSuccess({ transactions });
  } catch (error) {
    return handleApiError(error);
  }
}

export async function POST(request: NextRequest) {
  try {
    const user = await getActiveVendorUser();
    const body = await request.json().catch(() => null);
    if (!body) {
      return apiError("Invalid JSON request body.", 400);
    }

    const parsed = manualTransactionSchema.parse(body);
    const result = await recordManualTransaction(user.id, parsed);

    return apiSuccess(result, 201);
  } catch (error) {
    return handleApiError(error);
  }
}
