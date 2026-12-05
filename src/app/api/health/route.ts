import { NextResponse } from "next/server";
import { prisma } from "@/lib/prisma";
import { getVoiceProviderStatus } from "@/lib/voice/providers";

export const runtime = "nodejs";

export async function GET() {
  try {
    await prisma.$queryRaw`SELECT 1`;
    const status = getVoiceProviderStatus();
    return NextResponse.json({
      ok: true,
      database: "connected",
      voiceProvider: status.activeProvider,
      configuredProvider: status.configuredProvider,
      geminiModel: status.geminiModel,
      demoMode: status.demoMode,
      fallbackReason: status.fallbackReason ?? null,
    });
  } catch (error) {
    console.error("Health check error:", error);
    return NextResponse.json(
      {
        ok: false,
        database: "error",
      },
      { status: 503 }
    );
  }
}
