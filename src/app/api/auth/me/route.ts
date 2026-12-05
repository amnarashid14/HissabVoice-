import { NextRequest, NextResponse } from "next/server";
import { z } from "zod";
import { getSessionUser, requireAuth } from "@/lib/auth";
import { handleApiError } from "@/lib/errors";
import { prisma } from "@/lib/prisma";
import { getVoiceProviderStatus } from "@/lib/voice/providers";

export const runtime = "nodejs";

export async function GET() {
  try {
    const user = await getSessionUser();
    const status = getVoiceProviderStatus();
    return NextResponse.json({
      user,
      voiceStatus: {
        provider: status.activeProvider,
        configuredProvider: status.configuredProvider,
        geminiModel: status.geminiModel,
        demoMode: status.demoMode,
        fallbackReason: status.fallbackReason ?? null,
      },
    });
  } catch (error) {
    return handleApiError(error);
  }
}

const updateProfileSchema = z.object({
  name: z.string().trim().min(2).max(80).optional(),
  shopName: z.string().trim().min(2).max(100).optional(),
  preferredLang: z.enum(["en", "ur"]).optional(),
});

export async function PATCH(req: NextRequest) {
  try {
    const user = await requireAuth();
    const body: unknown = await req.json();
    const input = updateProfileSchema.parse(body);

    const updated = await prisma.user.update({
      where: { id: user.id },
      data: {
        name: input.name,
        shopName: input.shopName,
        preferredLang: input.preferredLang,
      },
      select: {
        id: true,
        name: true,
        shopName: true,
        email: true,
        preferredLang: true,
      },
    });

    return NextResponse.json({ user: updated });
  } catch (error) {
    return handleApiError(error);
  }
}
