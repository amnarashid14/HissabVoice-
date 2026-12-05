import { NextResponse } from "next/server";
import { requireAuth } from "@/lib/auth";
import { handleApiError } from "@/lib/errors";
import { getDashboardSummary } from "@/lib/services/dashboard-service";
import { getVoiceProviderStatus } from "@/lib/voice/providers";

export const runtime = "nodejs";

export async function GET() {
  try {
    const user = await requireAuth();
    const summary = await getDashboardSummary(user.id);
    const status = getVoiceProviderStatus();

    return NextResponse.json({
      summary,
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
