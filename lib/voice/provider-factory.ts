import { CustomHttpAsrProvider } from "@/lib/voice/providers/custom-http.provider";
import { MockVoiceProvider } from "@/lib/voice/providers/mock.provider";
import { OpenAIWhisperProvider } from "@/lib/voice/providers/openai-whisper.provider";
import { VoiceTranscriptionProvider } from "@/lib/voice/voice.interface";

export interface AsrProviderStatus {
  configuredProvider: string;
  activeProvider: string;
  isMock: boolean;
  supportsAutoDetect: boolean;
  fallbackReason: string | null;
}

export function getVoiceProvider(): {
  provider: VoiceTranscriptionProvider;
  status: AsrProviderStatus;
} {
  const configured = (process.env.VOICE_ASR_PROVIDER || "mock").trim().toLowerCase();

  if (configured === "openai-whisper") {
    const openai = new OpenAIWhisperProvider();
    if (openai.isConfigured()) {
      return {
        provider: openai,
        status: {
          configuredProvider: configured,
          activeProvider: openai.name,
          isMock: false,
          supportsAutoDetect: openai.supportsAutoDetect,
          fallbackReason: null,
        },
      };
    }

    const mock = new MockVoiceProvider();
    return {
      provider: mock,
      status: {
        configuredProvider: configured,
        activeProvider: mock.name,
        isMock: true,
        supportsAutoDetect: true,
        fallbackReason:
          "VOICE_ASR_PROVIDER is set to openai-whisper, but OPENAI_API_KEY is missing. Falling back to Demo/Mock mode.",
      },
    };
  }

  if (configured === "custom-http") {
    const custom = new CustomHttpAsrProvider();
    if (custom.isConfigured()) {
      return {
        provider: custom,
        status: {
          configuredProvider: configured,
          activeProvider: custom.name,
          isMock: false,
          supportsAutoDetect: custom.supportsAutoDetect,
          fallbackReason: null,
        },
      };
    }

    const mock = new MockVoiceProvider();
    return {
      provider: mock,
      status: {
        configuredProvider: configured,
        activeProvider: mock.name,
        isMock: true,
        supportsAutoDetect: true,
        fallbackReason:
          "VOICE_ASR_PROVIDER is set to custom-http, but CUSTOM_ASR_ENDPOINT is missing. Falling back to Demo/Mock mode.",
      },
    };
  }

  const mock = new MockVoiceProvider();
  return {
    provider: mock,
    status: {
      configuredProvider: configured || "mock",
      activeProvider: mock.name,
      isMock: true,
      supportsAutoDetect: true,
      fallbackReason: null,
    },
  };
}
