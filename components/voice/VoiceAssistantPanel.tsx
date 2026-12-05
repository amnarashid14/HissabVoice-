"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import {
  AlertCircle,
  AlertTriangle,
  CheckCircle2,
  FlaskConical,
  Loader2,
  Mic,
  PackagePlus,
  RefreshCw,
  Send,
  Square,
  Volume2,
  X,
} from "lucide-react";
import { STANDARD_UNITS } from "@/lib/utils/units";
import { containsUrduScript, formatCurrency, formatQuantity } from "@/lib/utils/format";
import {
  ProductDTO,
  SampleVoiceCommand,
  VoiceActionType,
  VoiceLanguageCode,
  VoiceParseResult,
} from "@/types";

interface AsrProviderStatus {
  configuredProvider: string;
  activeProvider: string;
  isMock: boolean;
  supportsAutoDetect: boolean;
  fallbackReason: string | null;
}

type VoiceStage =
  | "idle"
  | "recording"
  | "transcribing"
  | "parsing"
  | "preview"
  | "confirming"
  | "success"
  | "error";

interface VoiceAssistantPanelProps {
  products: ProductDTO[];
  asrStatus: AsrProviderStatus;
  sampleCommands: SampleVoiceCommand[];
  onInventoryUpdated: () => Promise<void> | void;
}

const LANGUAGE_OPTIONS: { value: VoiceLanguageCode; label: string; short: string }[] = [
  { value: "AUTO", label: "Auto-detect", short: "Auto" },
  { value: "URDU", label: "اردو (Urdu)", short: "اردو" },
  { value: "ROMAN_URDU", label: "Roman Urdu", short: "Roman" },
  { value: "ENGLISH", label: "English", short: "EN" },
];

const ACTION_LABELS: Record<VoiceActionType, string> = {
  ADD_STOCK: "Add Stock (خریداری / اسٹاک شامل کریں)",
  RECORD_SALE: "Record Sale (فروخت / سیل)",
  CHECK_STOCK: "Check Stock (اسٹاک چیک کریں)",
  SET_LOW_STOCK_THRESHOLD: "Set Low-Stock Alert (کم اسٹاک الرٹ)",
  UNKNOWN_OR_AMBIGUOUS: "Needs Clarification (واضح نہیں)",
};

export function VoiceAssistantPanel({
  products,
  asrStatus,
  sampleCommands,
  onInventoryUpdated,
}: VoiceAssistantPanelProps) {
  const [stage, setStage] = useState<VoiceStage>("idle");
  const [language, setLanguage] = useState<VoiceLanguageCode>("AUTO");
  const [recordingSeconds, setRecordingSeconds] = useState(0);
  const [audioUrl, setAudioUrl] = useState<string | null>(null);
  const [showSampleCommands, setShowSampleCommands] = useState(true);
  const [manualText, setManualText] = useState("");

  // Transcription & Parse state
  const [parseResult, setParseResult] = useState<VoiceParseResult | null>(null);
  const [editableTranscript, setEditableTranscript] = useState("");
  const [transcribeNotice, setTranscribeNotice] = useState<string | null>(null);

  // Editable confirmation fields
  const [selectedAction, setSelectedAction] = useState<VoiceActionType>("ADD_STOCK");
  const [selectedProductId, setSelectedProductId] = useState<string>("");
  const [createNewMode, setCreateNewMode] = useState(false);
  const [newProductName, setNewProductName] = useState("");
  const [newProductCategory, setNewProductCategory] = useState("General");
  const [newProductSellingPrice, setNewProductSellingPrice] = useState("0");
  const [quantityInput, setQuantityInput] = useState("");
  const [unitInput, setUnitInput] = useState("kg");
  const [totalCostInput, setTotalCostInput] = useState("");
  const [totalSellingInput, setTotalSellingInput] = useState("");
  const [thresholdInput, setThresholdInput] = useState("");

  // Outcome messages
  const [resultMessage, setResultMessage] = useState<string | null>(null);
  const [resultProduct, setResultProduct] = useState<ProductDTO | null>(null);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);

  const mediaRecorderRef = useRef<MediaRecorder | null>(null);
  const audioChunksRef = useRef<Blob[]>([]);
  const streamRef = useRef<MediaStream | null>(null);
  const timerRef = useRef<ReturnType<typeof setInterval> | null>(null);
  const cancelledRef = useRef(false);

  const cleanupRecording = useCallback(() => {
    if (timerRef.current) {
      clearInterval(timerRef.current);
      timerRef.current = null;
    }
    if (streamRef.current) {
      streamRef.current.getTracks().forEach((t) => t.stop());
      streamRef.current = null;
    }
    mediaRecorderRef.current = null;
  }, []);

  useEffect(() => {
    return () => {
      cleanupRecording();
      if (audioUrl) URL.revokeObjectURL(audioUrl);
    };
  }, [cleanupRecording, audioUrl]);

  const hydratePreviewForm = useCallback((result: VoiceParseResult) => {
    setParseResult(result);
    setEditableTranscript(result.transcript);
    setSelectedAction(result.parsed.action);

    if (result.matchedProduct) {
      setSelectedProductId(result.matchedProduct.id);
      setCreateNewMode(false);
      setUnitInput(result.parsed.unit || result.matchedProduct.unit);
      setThresholdInput(
        result.parsed.threshold !== null && result.parsed.threshold !== undefined
          ? String(result.parsed.threshold)
          : String(result.matchedProduct.lowStockThreshold)
      );
    } else {
      setSelectedProductId("");
      setCreateNewMode(false);
      setNewProductName(result.parsed.productName || "");
      setUnitInput(result.parsed.unit || "kg");
      setThresholdInput(
        result.parsed.threshold !== null && result.parsed.threshold !== undefined
          ? String(result.parsed.threshold)
          : "5"
      );
    }

    setQuantityInput(
      result.parsed.quantity !== null && result.parsed.quantity !== undefined
        ? String(result.parsed.quantity)
        : ""
    );
    setTotalCostInput(
      result.parsed.totalCost !== null && result.parsed.totalCost !== undefined
        ? String(result.parsed.totalCost)
        : ""
    );
    setTotalSellingInput(
      result.parsed.totalSellingPrice !== null &&
        result.parsed.totalSellingPrice !== undefined
        ? String(result.parsed.totalSellingPrice)
        : ""
    );
    setStage("preview");
  }, []);

  const parseTranscript = useCallback(
    async (payload: {
      voiceCommandId?: string;
      transcript: string;
      language: VoiceLanguageCode;
      isMock?: boolean;
      asrProvider?: string;
    }) => {
      setStage("parsing");
      setErrorMessage(null);

      const res = await fetch("/api/voice/parse", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });

      const json = await res.json();
      if (!res.ok || !json.ok) {
        throw new Error(json.error || "Could not parse voice command.");
      }

      hydratePreviewForm(json.data as VoiceParseResult);
    },
    [hydratePreviewForm]
  );

  const runTranscription = useCallback(
    async (options: {
      audioBlob?: Blob;
      mockCommandId?: string;
      mockTranscript?: string;
    }) => {
      setStage("transcribing");
      setErrorMessage(null);
      setTranscribeNotice(null);

      try {
        let res: Response;
        if (options.audioBlob) {
          const formData = new FormData();
          formData.append("audio", options.audioBlob, "voice-command.webm");
          formData.append("language", language);
          res = await fetch("/api/voice/transcribe", {
            method: "POST",
            body: formData,
          });
        } else {
          res = await fetch("/api/voice/transcribe", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({
              language,
              mockCommandId: options.mockCommandId,
              mockTranscript: options.mockTranscript,
            }),
          });
        }

        const json = await res.json();
        if (!res.ok || !json.ok) {
          throw new Error(json.error || "Transcription failed.");
        }

        const data = json.data as {
          voiceCommandId: string;
          transcript: string;
          detectedLanguage: VoiceLanguageCode;
          provider: string;
          isMock: boolean;
          notice: string | null;
        };

        setTranscribeNotice(data.notice);

        await parseTranscript({
          voiceCommandId: data.voiceCommandId,
          transcript: data.transcript,
          language: data.detectedLanguage || language,
          isMock: data.isMock,
          asrProvider: data.provider,
        });
      } catch (err) {
        setErrorMessage(
          err instanceof Error ? err.message : "Failed to process voice command."
        );
        setStage("error");
      }
    },
    [language, parseTranscript]
  );

  const startRecording = async () => {
    setErrorMessage(null);
    setResultMessage(null);
    setResultProduct(null);
    setTranscribeNotice(null);

    if (audioUrl) {
      URL.revokeObjectURL(audioUrl);
      setAudioUrl(null);
    }

    if (
      typeof window === "undefined" ||
      !navigator.mediaDevices ||
      !navigator.mediaDevices.getUserMedia ||
      typeof MediaRecorder === "undefined"
    ) {
      setErrorMessage(
        "Microphone recording is not supported in this browser. Use Demo Sample Commands or type your command below."
      );
      setStage("error");
      return;
    }

    try {
      cancelledRef.current = false;
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      streamRef.current = stream;

      const mimeType = MediaRecorder.isTypeSupported("audio/webm")
        ? "audio/webm"
        : "";
      const recorder = mimeType
        ? new MediaRecorder(stream, { mimeType })
        : new MediaRecorder(stream);

      audioChunksRef.current = [];
      mediaRecorderRef.current = recorder;

      recorder.ondataavailable = (event) => {
        if (event.data.size > 0) {
          audioChunksRef.current.push(event.data);
        }
      };

      recorder.onstop = () => {
        cleanupRecording();
        if (cancelledRef.current) {
          setStage("idle");
          return;
        }
        const blob = new Blob(audioChunksRef.current, {
          type: recorder.mimeType || "audio/webm",
        });
        const localUrl = URL.createObjectURL(blob);
        setAudioUrl(localUrl);
        void runTranscription({ audioBlob: blob });
      };

      recorder.start();
      setRecordingSeconds(0);
      setStage("recording");

      timerRef.current = setInterval(() => {
        setRecordingSeconds((prev) => {
          if (prev >= 29) {
            recorder.stop();
            return 30;
          }
          return prev + 1;
        });
      }, 1000);
    } catch {
      cleanupRecording();
      setErrorMessage(
        "Microphone permission was denied or unavailable. You can still test the full flow using Demo Sample Commands or text input."
      );
      setStage("error");
    }
  };

  const stopRecording = () => {
    if (mediaRecorderRef.current && mediaRecorderRef.current.state !== "inactive") {
      mediaRecorderRef.current.stop();
    }
  };

  const cancelRecording = () => {
    cancelledRef.current = true;
    if (mediaRecorderRef.current && mediaRecorderRef.current.state !== "inactive") {
      mediaRecorderRef.current.stop();
    } else {
      cleanupRecording();
      setStage("idle");
    }
  };

  const handleSampleClick = (cmd: SampleVoiceCommand) => {
    setResultMessage(null);
    setResultProduct(null);
    if (audioUrl) {
      URL.revokeObjectURL(audioUrl);
      setAudioUrl(null);
    }
    void runTranscription({ mockCommandId: cmd.id });
  };

  const handleManualTextSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    if (!manualText.trim()) return;
    setResultMessage(null);
    setResultProduct(null);
    void runTranscription({ mockTranscript: manualText.trim() });
  };

  const handleReparseEditedTranscript = async () => {
    if (!parseResult || !editableTranscript.trim()) return;
    try {
      await parseTranscript({
        voiceCommandId: parseResult.voiceCommandId,
        transcript: editableTranscript.trim(),
        language,
        isMock: parseResult.isMock,
        asrProvider: parseResult.asrProvider,
      });
    } catch (err) {
      setErrorMessage(
        err instanceof Error ? err.message : "Could not re-parse edited transcript."
      );
      setStage("error");
    }
  };

  const handleConfirm = async () => {
    if (!parseResult) return;

    if (selectedAction === "UNKNOWN_OR_AMBIGUOUS") {
      setErrorMessage("Please select an action before confirming.");
      return;
    }

    if (!createNewMode && !selectedProductId) {
      setErrorMessage("Please select a product or choose 'Create new product'.");
      return;
    }

    if (createNewMode && !newProductName.trim()) {
      setErrorMessage("Please enter a name for the new product.");
      return;
    }

    setStage("confirming");
    setErrorMessage(null);

    try {
      const body: Record<string, unknown> = {
        voiceCommandId: parseResult.voiceCommandId,
        action: selectedAction,
        unit: unitInput.trim() || "kg",
      };

      if (createNewMode) {
        body.createProduct = {
          name: newProductName.trim(),
          category: newProductCategory.trim() || "General",
          unit: unitInput.trim() || "kg",
          purchaseCost:
            selectedAction === "ADD_STOCK" &&
            totalCostInput &&
            Number(quantityInput) > 0
              ? Number((Number(totalCostInput) / Number(quantityInput)).toFixed(2))
              : 0,
          sellingPrice: Number(newProductSellingPrice) || 0,
          lowStockThreshold: Number(thresholdInput) || 5,
        };
      } else {
        body.productId = selectedProductId;
      }

      if (selectedAction === "ADD_STOCK" || selectedAction === "RECORD_SALE") {
        const qty = Number(quantityInput);
        if (!qty || qty <= 0) {
          throw new Error("Please enter a quantity greater than 0.");
        }
        body.quantity = qty;
        if (selectedAction === "ADD_STOCK" && totalCostInput.trim() !== "") {
          body.totalCost = Number(totalCostInput);
        }
        if (selectedAction === "RECORD_SALE" && totalSellingInput.trim() !== "") {
          body.totalSellingPrice = Number(totalSellingInput);
        }
      }

      if (selectedAction === "SET_LOW_STOCK_THRESHOLD") {
        const thr = Number(thresholdInput);
        if (Number.isNaN(thr) || thr < 0) {
          throw new Error("Please enter a valid non-negative threshold.");
        }
        body.threshold = thr;
      }

      const res = await fetch("/api/voice/confirm", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(body),
      });

      const json = await res.json();
      if (!res.ok || !json.ok) {
        throw new Error(json.error || "Could not confirm action.");
      }

      setResultMessage(json.data.message);
      setResultProduct(json.data.product ?? null);
      setStage("success");
      await onInventoryUpdated();
    } catch (err) {
      setErrorMessage(
        err instanceof Error ? err.message : "Failed to save inventory update."
      );
      setStage("preview");
    }
  };

  const handleCancelPreview = async () => {
    if (parseResult?.voiceCommandId) {
      await fetch("/api/voice/cancel", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ voiceCommandId: parseResult.voiceCommandId }),
      }).catch(() => undefined);
    }
    setParseResult(null);
    setErrorMessage(null);
    setTranscribeNotice(null);
    setStage("idle");
  };

  const resetToIdle = () => {
    setParseResult(null);
    setResultMessage(null);
    setResultProduct(null);
    setErrorMessage(null);
    setTranscribeNotice(null);
    setManualText("");
    setStage("idle");
  };

  const filteredSamples =
    language === "AUTO"
      ? sampleCommands
      : sampleCommands.filter((c) => c.language === language);

  return (
    <section
      aria-label="Voice inventory assistant"
      className="enter-once rounded-2xl border border-[#e5dfd3] bg-white p-4 shadow-xs sm:p-6"
    >
      {/* Header + Language Preference */}
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <div className="flex flex-wrap items-center gap-2">
            <h2 className="text-lg font-bold tracking-tight text-zinc-900 sm:text-xl">
              Voice Stock Assistant
            </h2>
            {asrStatus.isMock ? (
              <span className="inline-flex items-center gap-1 rounded-full border border-amber-300 bg-amber-50 px-2.5 py-0.5 text-xs font-semibold text-amber-950">
                <FlaskConical className="h-3.5 w-3.5" aria-hidden="true" />
                Demo / Mock Voice Mode
              </span>
            ) : (
              <span className="inline-flex items-center gap-1 rounded-full border border-emerald-300 bg-emerald-50 px-2.5 py-0.5 text-xs font-semibold text-emerald-950">
                <Volume2 className="h-3.5 w-3.5" aria-hidden="true" />
                Live ASR ({asrStatus.activeProvider})
              </span>
            )}
          </div>
          <p className="mt-1 text-sm text-zinc-600">
            Speak naturally in Urdu, Roman Urdu, or English. Nothing changes until you confirm.
          </p>
        </div>

        {/* Language Toggle Pills */}
        <div
          className="flex flex-wrap gap-1.5 rounded-xl bg-[#f0ece3] p-1"
          role="group"
          aria-label="Voice language preference"
        >
          {LANGUAGE_OPTIONS.map((opt) => {
            const active = language === opt.value;
            return (
              <button
                key={opt.value}
                type="button"
                onClick={() => setLanguage(opt.value)}
                className={`btn-tactile min-h-[40px] rounded-lg px-3 py-1.5 text-xs font-semibold sm:text-sm ${
                  active
                    ? "bg-white text-emerald-800 shadow-xs ring-1 ring-[#e5dfd3]"
                    : "text-zinc-600 hover:text-zinc-900"
                }`}
              >
                {opt.label}
              </button>
            );
          })}
        </div>
      </div>

      {/* Clear 3-step workflow indicator */}
      <ol className="mt-4 grid grid-cols-3 gap-2 rounded-xl border border-[#e5dfd3] bg-[#faf8f4] p-2 text-xs">
        <li
          className={`flex items-center justify-center gap-1.5 rounded-lg px-2 py-1.5 font-semibold ${
            stage === "idle" || stage === "recording" || stage === "transcribing" || stage === "parsing"
              ? "bg-white text-emerald-900 shadow-xs ring-1 ring-[#e5dfd3]"
              : "text-zinc-500"
          }`}
        >
          <span className="font-mono-num inline-flex h-5 w-5 items-center justify-center rounded-full bg-emerald-700 text-[11px] font-bold text-white">
            1
          </span>
          <span className="truncate">Speak or pick</span>
        </li>
        <li
          className={`flex items-center justify-center gap-1.5 rounded-lg px-2 py-1.5 font-semibold ${
            stage === "preview"
              ? "bg-white text-emerald-900 shadow-xs ring-1 ring-[#e5dfd3]"
              : "text-zinc-500"
          }`}
        >
          <span className="font-mono-num inline-flex h-5 w-5 items-center justify-center rounded-full bg-zinc-200 text-[11px] font-bold text-zinc-800">
            2
          </span>
          <span className="truncate">Review &amp; edit</span>
        </li>
        <li
          className={`flex items-center justify-center gap-1.5 rounded-lg px-2 py-1.5 font-semibold ${
            stage === "confirming" || stage === "success"
              ? "bg-white text-emerald-900 shadow-xs ring-1 ring-[#e5dfd3]"
              : "text-zinc-500"
          }`}
        >
          <span className="font-mono-num inline-flex h-5 w-5 items-center justify-center rounded-full bg-zinc-200 text-[11px] font-bold text-zinc-800">
            3
          </span>
          <span className="truncate">Confirm update</span>
        </li>
      </ol>

      {asrStatus.fallbackReason && (
        <div className="mt-3 flex items-start gap-2 rounded-xl border border-amber-200 bg-amber-50 px-3.5 py-2.5 text-xs text-amber-900">
          <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
          <span>{asrStatus.fallbackReason}</span>
        </div>
      )}

      {/* Primary Action / Recording / Processing Area */}
      <div className="mt-5">
        {stage === "idle" && (
          <div className="flex flex-col items-center gap-4 rounded-2xl border border-dashed border-emerald-300 bg-emerald-50/40 px-4 py-6 text-center">
            <button
              type="button"
              onClick={startRecording}
              className="btn-tactile group flex min-h-[64px] w-full max-w-sm items-center justify-center gap-3 rounded-2xl bg-emerald-700 px-6 py-4 text-base font-bold text-white shadow-sm hover:bg-emerald-800 sm:text-lg"
            >
              <span className="flex h-10 w-10 items-center justify-center rounded-full bg-white/15">
                <Mic className="h-6 w-6" aria-hidden="true" />
              </span>
              <span>Speak to update stock</span>
            </button>
            <p className="text-xs text-stone-600 sm:text-sm">
              Example: <span className="font-medium text-stone-800">&ldquo;Aaj 10 kilo aata khareeda, 2000 rupay ka&rdquo;</span>
            </p>
          </div>
        )}

        {stage === "recording" && (
          <div className="flex flex-col items-center gap-4 rounded-2xl border-2 border-red-400 bg-red-50 px-4 py-6 text-center">
            <div className="flex items-center gap-2.5 text-red-800">
              <span className="relative flex h-3.5 w-3.5">
                <span className="absolute inline-flex h-full w-full animate-ping rounded-full bg-red-500 opacity-75" />
                <span className="relative inline-flex h-3.5 w-3.5 rounded-full bg-red-600" />
              </span>
              <span className="text-base font-bold">
                Recording... ({recordingSeconds}s / 30s)
              </span>
            </div>
            <p className="text-sm text-red-900">
              Speak clearly into your microphone, then tap Stop.
            </p>
            <div className="flex w-full max-w-sm gap-3">
              <button
                type="button"
                onClick={stopRecording}
                className="flex min-h-[52px] flex-1 items-center justify-center gap-2 rounded-xl bg-red-600 px-4 py-3 text-sm font-bold text-white shadow-sm hover:bg-red-700"
              >
                <Square className="h-4 w-4 fill-current" aria-hidden="true" />
                Stop &amp; Transcribe
              </button>
              <button
                type="button"
                onClick={cancelRecording}
                className="flex min-h-[52px] items-center justify-center gap-1.5 rounded-xl border border-stone-300 bg-white px-4 py-3 text-sm font-semibold text-stone-800 hover:bg-stone-100"
              >
                <X className="h-4 w-4" aria-hidden="true" />
                Cancel
              </button>
            </div>
          </div>
        )}

        {(stage === "transcribing" || stage === "parsing" || stage === "confirming") && (
          <div className="flex flex-col items-center justify-center gap-3 rounded-2xl border border-stone-200 bg-stone-50 px-4 py-8 text-center">
            <Loader2 className="h-8 w-8 animate-spin text-emerald-700" aria-hidden="true" />
            <p className="text-base font-semibold text-stone-900">
              {stage === "transcribing"
                ? "Transcribing voice command..."
                : stage === "parsing"
                  ? "Understanding inventory action..."
                  : "Updating inventory safely..."}
            </p>
          </div>
        )}

        {/* Preview & Confirmation Card */}
        {stage === "preview" && parseResult && (
          <div className="rounded-2xl border-2 border-emerald-600 bg-stone-50/70 p-4 sm:p-5">
            <div className="flex flex-wrap items-center justify-between gap-2 border-b border-stone-200 pb-3">
              <div>
                <h3 className="text-base font-bold text-stone-900">
                  Review &amp; Confirm Command
                </h3>
                <p className="text-xs text-stone-600">
                  Verify or fix any misheard item, quantity, or unit before saving.
                </p>
              </div>
              {parseResult.isMock ? (
                <span className="inline-flex items-center gap-1 rounded-full border border-amber-300 bg-amber-100 px-2.5 py-1 text-xs font-semibold text-amber-950">
                  <FlaskConical className="h-3.5 w-3.5" aria-hidden="true" />
                  Demo Mock Transcript
                </span>
              ) : (
                <span className="inline-flex items-center gap-1 rounded-full border border-emerald-300 bg-emerald-100 px-2.5 py-1 text-xs font-semibold text-emerald-950">
                  Live Speech Recognition
                </span>
              )}
            </div>

            {transcribeNotice && (
              <div className="mt-3 rounded-xl border border-amber-200 bg-amber-50 px-3 py-2 text-xs text-amber-900">
                {transcribeNotice}
              </div>
            )}

            {audioUrl && (
              <div className="mt-3 rounded-xl border border-stone-200 bg-white p-3">
                <p className="mb-1.5 text-xs font-semibold text-stone-600">
                  Recorded Audio Playback
                </p>
                <audio controls src={audioUrl} className="w-full h-9" />
              </div>
            )}

            {/* Preserved Editable Transcript */}
            <div className="mt-4">
              <label
                htmlFor="voice-transcript-edit"
                className="block text-xs font-semibold uppercase tracking-wide text-stone-600"
              >
                Original Transcript ({parseResult.language})
              </label>
              <div className="mt-1.5 flex flex-col gap-2 sm:flex-row">
                <input
                  id="voice-transcript-edit"
                  type="text"
                  dir={containsUrduScript(editableTranscript) ? "rtl" : "ltr"}
                  value={editableTranscript}
                  onChange={(e) => setEditableTranscript(e.target.value)}
                  className={`min-h-[46px] flex-1 rounded-xl border border-stone-300 bg-white px-3.5 py-2 text-base font-medium text-stone-900 focus:border-emerald-600 focus:outline-none ${
                    containsUrduScript(editableTranscript) ? "urdu-text text-right" : ""
                  }`}
                />
                <button
                  type="button"
                  onClick={handleReparseEditedTranscript}
                  className="inline-flex min-h-[46px] items-center justify-center gap-1.5 rounded-xl border border-stone-300 bg-white px-4 py-2 text-sm font-semibold text-stone-800 hover:bg-stone-100"
                >
                  <RefreshCw className="h-4 w-4" aria-hidden="true" />
                  Re-parse
                </button>
              </div>
            </div>

            {/* Clarification / Ambiguity Notice */}
            {(parseResult.clarificationMessage || errorMessage) && (
              <div className="mt-4 flex items-start gap-2.5 rounded-xl border border-amber-300 bg-amber-50 p-3.5 text-sm text-amber-950">
                <AlertTriangle className="mt-0.5 h-5 w-5 shrink-0 text-amber-700" aria-hidden="true" />
                <div>
                  <p className="font-semibold">
                    {errorMessage || parseResult.clarificationMessage}
                  </p>
                  <p className="mt-0.5 text-xs text-amber-900">
                    No inventory changes have been saved yet.
                  </p>
                </div>
              </div>
            )}

            {/* Structured Editable Action Fields */}
            <div className="mt-4 grid gap-4 sm:grid-cols-2">
              <div>
                <label className="block text-xs font-semibold uppercase tracking-wide text-stone-600">
                  Detected Action
                </label>
                <select
                  value={selectedAction}
                  onChange={(e) => setSelectedAction(e.target.value as VoiceActionType)}
                  className="mt-1.5 min-h-[48px] w-full rounded-xl border border-stone-300 bg-white px-3 py-2 text-sm font-semibold text-stone-900 focus:border-emerald-600 focus:outline-none"
                >
                  {(
                    [
                      "ADD_STOCK",
                      "RECORD_SALE",
                      "CHECK_STOCK",
                      "SET_LOW_STOCK_THRESHOLD",
                      "UNKNOWN_OR_AMBIGUOUS",
                    ] as VoiceActionType[]
                  ).map((act) => (
                    <option key={act} value={act}>
                      {ACTION_LABELS[act]}
                    </option>
                  ))}
                </select>
              </div>

              <div>
                <div className="flex items-center justify-between">
                  <label className="block text-xs font-semibold uppercase tracking-wide text-stone-600">
                    Product
                  </label>
                  <button
                    type="button"
                    onClick={() => {
                      setCreateNewMode((v) => !v);
                      if (!newProductName && parseResult.parsed.productName) {
                        setNewProductName(parseResult.parsed.productName);
                      }
                    }}
                    className="inline-flex items-center gap-1 text-xs font-semibold text-emerald-700 hover:underline"
                  >
                    <PackagePlus className="h-3.5 w-3.5" aria-hidden="true" />
                    {createNewMode ? "Pick Existing Product" : "Create New Product"}
                  </button>
                </div>

                {!createNewMode ? (
                  <select
                    value={selectedProductId}
                    onChange={(e) => {
                      const id = e.target.value;
                      setSelectedProductId(id);
                      const prod = products.find((p) => p.id === id);
                      if (prod) {
                        setUnitInput(prod.unit);
                      }
                    }}
                    className="mt-1.5 min-h-[48px] w-full rounded-xl border border-stone-300 bg-white px-3 py-2 text-sm font-semibold text-stone-900 focus:border-emerald-600 focus:outline-none"
                  >
                    <option value="">-- Select a product --</option>
                    {parseResult.candidateProducts.length > 0 && (
                      <optgroup label="Suggested Matches">
                        {parseResult.candidateProducts.map((cand) => (
                          <option key={`cand-${cand.id}`} value={cand.id}>
                            {cand.name} ({formatQuantity(cand.quantity, cand.unit)})
                          </option>
                        ))}
                      </optgroup>
                    )}
                    <optgroup label="All Shop Products">
                      {products.map((prod) => (
                        <option key={prod.id} value={prod.id}>
                          {prod.name} ({formatQuantity(prod.quantity, prod.unit)})
                        </option>
                      ))}
                    </optgroup>
                  </select>
                ) : (
                  <div className="mt-1.5 space-y-2 rounded-xl border border-emerald-200 bg-white p-3">
                    <input
                      type="text"
                      placeholder="New product name (e.g., Desi Ghee)"
                      value={newProductName}
                      onChange={(e) => setNewProductName(e.target.value)}
                      className="min-h-[42px] w-full rounded-lg border border-stone-300 px-3 text-sm"
                    />
                    <div className="grid grid-cols-2 gap-2">
                      <input
                        type="text"
                        placeholder="Category"
                        value={newProductCategory}
                        onChange={(e) => setNewProductCategory(e.target.value)}
                        className="min-h-[40px] rounded-lg border border-stone-300 px-3 text-sm"
                      />
                      <input
                        type="number"
                        min="0"
                        placeholder="Selling price"
                        value={newProductSellingPrice}
                        onChange={(e) => setNewProductSellingPrice(e.target.value)}
                        className="min-h-[40px] rounded-lg border border-stone-300 px-3 text-sm"
                      />
                    </div>
                  </div>
                )}
              </div>

              {(selectedAction === "ADD_STOCK" || selectedAction === "RECORD_SALE") && (
                <>
                  <div>
                    <label className="block text-xs font-semibold uppercase tracking-wide text-stone-600">
                      Quantity
                    </label>
                    <input
                      type="number"
                      step="any"
                      min="0"
                      value={quantityInput}
                      onChange={(e) => setQuantityInput(e.target.value)}
                      placeholder="Enter quantity"
                      className="mt-1.5 min-h-[48px] w-full rounded-xl border border-stone-300 bg-white px-3.5 py-2 text-base font-semibold text-stone-900 focus:border-emerald-600 focus:outline-none"
                    />
                  </div>

                  <div>
                    <label className="block text-xs font-semibold uppercase tracking-wide text-stone-600">
                      Unit
                    </label>
                    <select
                      value={unitInput}
                      onChange={(e) => setUnitInput(e.target.value)}
                      className="mt-1.5 min-h-[48px] w-full rounded-xl border border-stone-300 bg-white px-3 py-2 text-sm font-semibold text-stone-900 focus:border-emerald-600 focus:outline-none"
                    >
                      {STANDARD_UNITS.map((u) => (
                        <option key={u} value={u}>
                          {u}
                        </option>
                      ))}
                    </select>
                  </div>
                </>
              )}

              {selectedAction === "ADD_STOCK" && (
                <div className="sm:col-span-2">
                  <label className="block text-xs font-semibold uppercase tracking-wide text-stone-600">
                    Total Purchase Cost (Rs. optional)
                  </label>
                  <input
                    type="number"
                    min="0"
                    value={totalCostInput}
                    onChange={(e) => setTotalCostInput(e.target.value)}
                    placeholder="e.g. 2000"
                    className="mt-1.5 min-h-[48px] w-full rounded-xl border border-stone-300 bg-white px-3.5 py-2 text-base font-semibold text-stone-900 focus:border-emerald-600 focus:outline-none"
                  />
                </div>
              )}

              {selectedAction === "RECORD_SALE" && (
                <div className="sm:col-span-2">
                  <label className="block text-xs font-semibold uppercase tracking-wide text-stone-600">
                    Total Sale Amount (Rs. optional — auto-calculates from selling price if empty)
                  </label>
                  <input
                    type="number"
                    min="0"
                    value={totalSellingInput}
                    onChange={(e) => setTotalSellingInput(e.target.value)}
                    placeholder="Auto-calculated if left blank"
                    className="mt-1.5 min-h-[48px] w-full rounded-xl border border-stone-300 bg-white px-3.5 py-2 text-base font-semibold text-stone-900 focus:border-emerald-600 focus:outline-none"
                  />
                </div>
              )}

              {selectedAction === "SET_LOW_STOCK_THRESHOLD" && (
                <div className="sm:col-span-2">
                  <label className="block text-xs font-semibold uppercase tracking-wide text-stone-600">
                    Alert Threshold ({unitInput})
                  </label>
                  <input
                    type="number"
                    min="0"
                    step="any"
                    value={thresholdInput}
                    onChange={(e) => setThresholdInput(e.target.value)}
                    placeholder="e.g. 5"
                    className="mt-1.5 min-h-[48px] w-full rounded-xl border border-stone-300 bg-white px-3.5 py-2 text-base font-semibold text-stone-900 focus:border-emerald-600 focus:outline-none"
                  />
                </div>
              )}
            </div>

            {/* Confirm / Cancel Buttons */}
            <div className="mt-5 flex flex-col gap-3 sm:flex-row">
              <button
                type="button"
                onClick={handleConfirm}
                className="flex min-h-[52px] flex-1 items-center justify-center gap-2 rounded-xl bg-emerald-700 px-5 py-3 text-base font-bold text-white shadow-sm hover:bg-emerald-800"
              >
                <CheckCircle2 className="h-5 w-5" aria-hidden="true" />
                {selectedAction === "CHECK_STOCK"
                  ? "Show Live Stock"
                  : "Confirm & Save Update"}
              </button>
              <button
                type="button"
                onClick={handleCancelPreview}
                className="flex min-h-[52px] items-center justify-center gap-2 rounded-xl border border-stone-300 bg-white px-5 py-3 text-sm font-semibold text-stone-800 hover:bg-stone-100"
              >
                <X className="h-4 w-4" aria-hidden="true" />
                Cancel
              </button>
            </div>
          </div>
        )}

        {/* Success Result Card */}
        {stage === "success" && resultMessage && (
          <div className="rounded-2xl border-2 border-emerald-500 bg-emerald-50 p-5">
            <div className="flex items-start gap-3">
              <CheckCircle2 className="mt-0.5 h-6 w-6 shrink-0 text-emerald-700" aria-hidden="true" />
              <div className="flex-1">
                <h3 className="text-base font-bold text-emerald-950">
                  {resultMessage}
                </h3>
                {resultProduct && (
                  <div className="mt-2 flex flex-wrap items-center gap-3 text-sm text-emerald-900">
                    <span>
                      Current Stock:{" "}
                      <strong>
                        {formatQuantity(resultProduct.quantity, resultProduct.unit)}
                      </strong>
                    </span>
                    <span>•</span>
                    <span>
                      Selling Price: <strong>{formatCurrency(resultProduct.sellingPrice)}</strong>
                    </span>
                    {resultProduct.isLowStock && (
                      <span className="inline-flex items-center gap-1 rounded-full border border-amber-400 bg-amber-100 px-2.5 py-0.5 text-xs font-bold text-amber-950">
                        <AlertTriangle className="h-3.5 w-3.5" aria-hidden="true" />
                        Low Stock Alert (Threshold: {resultProduct.lowStockThreshold}{" "}
                        {resultProduct.unit})
                      </span>
                    )}
                  </div>
                )}
              </div>
            </div>
            <div className="mt-4 flex flex-wrap gap-2">
              <button
                type="button"
                onClick={resetToIdle}
                className="inline-flex min-h-[44px] items-center gap-2 rounded-xl bg-emerald-700 px-4 py-2 text-sm font-bold text-white hover:bg-emerald-800"
              >
                <Mic className="h-4 w-4" aria-hidden="true" />
                New Voice Command
              </button>
            </div>
          </div>
        )}

        {/* Error Card */}
        {stage === "error" && errorMessage && (
          <div className="rounded-2xl border-2 border-red-300 bg-red-50 p-4">
            <div className="flex items-start gap-3">
              <AlertCircle className="mt-0.5 h-5 w-5 shrink-0 text-red-700" aria-hidden="true" />
              <div className="flex-1">
                <p className="text-sm font-semibold text-red-900">{errorMessage}</p>
                <button
                  type="button"
                  onClick={resetToIdle}
                  className="mt-3 inline-flex min-h-[40px] items-center gap-1.5 rounded-lg bg-white px-3.5 py-1.5 text-xs font-semibold text-red-900 ring-1 ring-red-300 hover:bg-red-100"
                >
                  Try Again
                </button>
              </div>
            </div>
          </div>
        )}
      </div>

      {/* Typed Command Fallback + Demo Sample Commands */}
      <div className="mt-5 border-t border-stone-200 pt-4">
        <form onSubmit={handleManualTextSubmit} className="flex flex-col gap-2 sm:flex-row">
          <input
            type="text"
            value={manualText}
            onChange={(e) => setManualText(e.target.value)}
            placeholder="Noisy shop? Type a command in Urdu, Roman Urdu, or English..."
            aria-label="Type a voice command"
            className="min-h-[46px] flex-1 rounded-xl border border-stone-300 bg-stone-50 px-3.5 py-2 text-sm text-stone-900 placeholder:text-stone-500 focus:border-emerald-600 focus:bg-white focus:outline-none"
          />
          <button
            type="submit"
            disabled={!manualText.trim()}
            className="inline-flex min-h-[46px] items-center justify-center gap-2 rounded-xl bg-stone-800 px-4 py-2 text-sm font-semibold text-white hover:bg-stone-900 disabled:cursor-not-allowed disabled:opacity-50"
          >
            <Send className="h-4 w-4" aria-hidden="true" />
            Parse Command
          </button>
        </form>

        <div className="mt-4">
          <div className="flex items-center justify-between">
            <p className="text-xs font-semibold uppercase tracking-wide text-stone-600">
              {asrStatus.isMock
                ? "Demo Sample Commands (Tap to Simulate Voice)"
                : "Quick Sample Commands"}
            </p>
            <button
              type="button"
              onClick={() => setShowSampleCommands((v) => !v)}
              className="text-xs font-semibold text-emerald-700 hover:underline"
            >
              {showSampleCommands ? "Hide examples" : "Show examples"}
            </button>
          </div>

          {showSampleCommands && (
            <div className="mt-2.5 grid gap-2 sm:grid-cols-2 lg:grid-cols-3">
              {filteredSamples.slice(0, 6).map((cmd) => {
                const isUrdu = containsUrduScript(cmd.transcript);
                return (
                  <button
                    key={cmd.id}
                    type="button"
                    onClick={() => handleSampleClick(cmd)}
                    className="btn-tactile flex flex-col items-start rounded-xl border border-[#e5dfd3] bg-[#faf8f4] p-3 text-left hover:border-emerald-500 hover:bg-emerald-50/60"
                  >
                    <div className="flex w-full items-center justify-between gap-2">
                      <span className="rounded-md bg-white px-2 py-0.5 text-[11px] font-semibold text-stone-700 ring-1 ring-stone-200">
                        {cmd.languageLabel}
                      </span>
                      <span className="text-[11px] font-semibold text-emerald-800">
                        {cmd.actionPreview.replace(/_/g, " ")}
                      </span>
                    </div>
                    <p
                      dir={isUrdu ? "rtl" : "ltr"}
                      className={`mt-2 w-full text-sm font-semibold text-stone-900 ${
                        isUrdu ? "urdu-text text-right" : ""
                      }`}
                    >
                      &ldquo;{cmd.transcript}&rdquo;
                    </p>
                    <p className="mt-1 text-xs text-stone-600">{cmd.hint}</p>
                  </button>
                );
              })}
            </div>
          )}
        </div>
      </div>
    </section>
  );
}
