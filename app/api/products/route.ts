import { NextRequest } from "next/server";
import { getActiveVendorUser } from "@/lib/services/demo-user";
import { createProduct, listProducts } from "@/lib/services/inventory.service";
import { apiError, apiSuccess, handleApiError } from "@/lib/utils/api-response";
import { createProductSchema } from "@/lib/validations/product";

export async function GET(request: NextRequest) {
  try {
    const user = await getActiveVendorUser();
    const { searchParams } = new URL(request.url);
    const search = searchParams.get("search") ?? undefined;
    const category = searchParams.get("category") ?? undefined;
    const lowStockOnly = searchParams.get("lowStockOnly") === "true";

    const products = await listProducts(user.id, {
      search,
      category,
      lowStockOnly,
    });

    return apiSuccess({ products });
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

    const parsed = createProductSchema.parse(body);
    const product = await createProduct(user.id, parsed);

    return apiSuccess({ product }, 201);
  } catch (error) {
    return handleApiError(error);
  }
}
