import { VoiceLanguageCode } from "@/types";

export interface TranscribeAudioInput {
  audioBuffer?: Buffer;
  mimeType?: string;
  fileName?: string;
  language: VoiceLanguageCode;
  mockCommandId?: string;
  mockTranscript?: string;
}

export interface TranscribeAudioResult {
  transcript: string;
  detectedLanguage: VoiceLanguageCode;
  provider: string;
  isMock: boolean;
  confidence?: number;
  notice?: string;
}

export interface VoiceTranscriptionProvider {
  readonly name: string;
  readonly isMock: boolean;
  readonly supportsAutoDetect: boolean;
  isConfigured(): boolean;
  transcribe(input: TranscribeAudioInput): Promise<TranscribeAudioResult>;
}
