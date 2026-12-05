import { NextResponse } from "next/server";
import { requireAuth } from "@/lib/auth";
import { handleApiError } from "@/lib/errors";
import { prisma } from "@/lib/prisma";

export const runtime = "nodejs";

export async function GET() {
  try {
    const user = await requireAuth();
    const commands = await prisma.voiceCommand.findMany({
      where: { userId: user.id },
      orderBy: { createdAt: "desc" },
      take: 30,
      select: {
        id: true,
        originalTranscript: true,
        detectedLanguage: true,
        status: true,
        providerUsed: true,
        createdAt: true,
        confirmedAt: true,
      },
    });
    return NextResponse.json({ commands });
  } catch (error) {
    return handleApiError(error);
  }
}
