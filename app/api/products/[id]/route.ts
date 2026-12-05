import { NextRequest } from "next/server";
import { getActiveVendorUser } from "@/lib/services/demo-user";
import {
  deleteProduct,
  getProductById,
  listTransactions,
  updateProduct,
} from "@/lib/services/inventory.service";
import { apiError, apiSuccess, handleApiError } from "@/lib/utils/api-response";
import { updateProductSchema } from "@/lib/validations/product";

type RouteContext = {
  params: Promise<{ id: string }>;
};

export async function GET(_request: NextRequest, context: RouteContext) {
  try {
    const { id } = await context.params;
    const user = await getActiveVendorUser();
    const product = await getProductById(user.id, id);

    if (!product) {
      return apiError("Product not found.", 404);
    }

    const transactions = await listTransactions(user.id, {
      productId: id,
      limit: 20,
    });

    return apiSuccess({ product, transactions });
  } catch (error) {
    return handleApiError(error);
  }
}

export async function PATCH(request: NextRequest, context: RouteContext) {
  try {
    const { id } = await context.params;
    const user = await getActiveVendorUser();
    const body = await request.json().catch(() => null);
    if (!body) {
      return apiError("Invalid JSON request body.", 400);
    }

    const parsed = updateProductSchema.parse(body);
    const product = await updateProduct(user.id, id, parsed);

    if (!product) {
      return apiError("Product not found.", 404);
    }

    return apiSuccess({ product });
  } catch (error) {
    return handleApiError(error);
  }
}

export async function DELETE(_request: NextRequest, context: RouteContext) {
  try {
    const { id } = await context.params;
    const user = await getActiveVendorUser();
    const deleted = await deleteProduct(user.id, id);

    if (!deleted) {
      return apiError("Product not found.", 404);
    }

    return apiSuccess({ deletedId: id });
  } catch (error) {
    return handleApiError(error);
  }
}
