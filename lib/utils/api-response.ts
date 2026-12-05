import { NextResponse } from "next/server";
import { ZodError } from "zod";

export function apiSuccess<T>(data: T, status = 200) {
  return NextResponse.json({ ok: true, data }, { status });
}

export function apiError(message: string, status = 400, details?: unknown) {
  return NextResponse.json(
    {
      ok: false,
      error: message,
      ...(details !== undefined ? { details } : {}),
    },
    { status }
  );
}

export function handleApiError(error: unknown) {
  if (error instanceof ZodError) {
    return apiError(
      error.issues[0]?.message || "Invalid request payload",
      400,
      error.flatten()
    );
  }

  if (error instanceof Error) {
    if (error.message === "PRODUCT_NOT_FOUND" || error.message === "VOICE_COMMAND_NOT_FOUND") {
      return apiError("Requested record was not found.", 404);
    }
    if (error.message.startsWith("INSUFFICIENT_STOCK:")) {
      return apiError(error.message.replace("INSUFFICIENT_STOCK:", ""), 409);
    }
    if (error.message === "ALREADY_CONFIRMED") {
      return apiError("This voice command has already been confirmed.", 409);
    }
    if (
      error.message === "PRODUCT_REQUIRED" ||
      error.message === "INVALID_QUANTITY" ||
      error.message === "INVALID_THRESHOLD"
    ) {
      return apiError(
        error.message === "PRODUCT_REQUIRED"
          ? "Please select or create a product before confirming."
          : error.message === "INVALID_THRESHOLD"
            ? "Please enter a valid low-stock threshold."
            : "Please enter a valid positive quantity.",
        400
      );
    }

    // Prisma unique constraint error
    if ("code" in error && (error as { code?: string }).code === "P2002") {
      return apiError("A product with this name already exists.", 409);
    }

    console.error("[API Error]", error);
    return apiError(error.message || "Internal server error", 500);
  }

  console.error("[API Unknown Error]", error);
  return apiError("Unexpected server error", 500);
}
