import { z } from "zod";

const envSchema = z.object({
  DATABASE_URL: z.string().min(1, "DATABASE_URL is required"),
  SESSION_SECRET: z
    .string()
    .min(16, "SESSION_SECRET must be at least 16 characters"),
  VOICE_PROVIDER: z.enum(["gemini", "web-speech", "mock"]).default("gemini"),
  GEMINI_API_KEY: z.string().optional().default(""),
  GEMINI_MODEL: z.string().trim().min(1).default("gemini-3.1-flash-lite"),
  NODE_ENV: z
    .enum(["development", "test", "production"])
    .default("development"),
});

export type AppEnv = z.infer<typeof envSchema>;

let cachedEnv: AppEnv | null = null;

export function getEnv(): AppEnv {
  if (cachedEnv) {
    return cachedEnv;
  }

  const rawVoiceProvider = (process.env.VOICE_PROVIDER ?? "gemini").toLowerCase();
  const normalizedProvider =
    rawVoiceProvider === "mock"
      ? "mock"
      : rawVoiceProvider === "web-speech"
        ? "web-speech"
        : "gemini";

  const parsed = envSchema.safeParse({
    DATABASE_URL: process.env.DATABASE_URL,
    SESSION_SECRET:
      process.env.SESSION_SECRET ||
      (process.env.NODE_ENV === "test"
        ? "test-session-secret-minimum-32-chars"
        : undefined),
    VOICE_PROVIDER: normalizedProvider,
    GEMINI_API_KEY: process.env.GEMINI_API_KEY ?? "",
    GEMINI_MODEL: process.env.GEMINI_MODEL?.trim() || "gemini-3.1-flash-lite",
    NODE_ENV: process.env.NODE_ENV ?? "development",
  });

  if (!parsed.success) {
    const details = parsed.error.issues
      .map((issue) => `${issue.path.join(".")}: ${issue.message}`)
      .join("; ");
    throw new Error(`Invalid environment configuration: ${details}`);
  }

  cachedEnv = parsed.data;
  return cachedEnv;
}

export function resetEnvCacheForTests(): void {
  cachedEnv = null;
}
