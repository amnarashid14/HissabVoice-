import { NextRequest, NextResponse } from "next/server";
import { requireAuth } from "@/lib/auth";
import { handleApiError } from "@/lib/errors";
import {
  createProduct,
  createProductSchema,
  listProducts,
} from "@/lib/services/product-service";

export const runtime = "nodejs";

export async function GET(req: NextRequest) {
  try {
    const user = await requireAuth();
    const { searchParams } = new URL(req.url);
    const search = searchParams.get("search") ?? undefined;
    const category = searchParams.get("category") ?? undefined;
    const lowStockOnly = searchParams.get("lowStockOnly") === "true";

    const products = await listProducts(user.id, {
      search,
      category,
      lowStockOnly,
    });

    return NextResponse.json({ products });
  } catch (error) {
    return handleApiError(error);
  }
}

export async function POST(req: NextRequest) {
  try {
    const user = await requireAuth();
    const body: unknown = await req.json();
    const input = createProductSchema.parse(body);
    const product = await createProduct(user.id, input);
    return NextResponse.json({ product }, { status: 201 });
  } catch (error) {
    return handleApiError(error);
  }
}
