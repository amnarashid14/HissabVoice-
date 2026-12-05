"use client";

import React, { useCallback, useEffect, useRef, useState } from "react";
import {
  AlertTriangle,
  Check,
  CheckCircle2,
  Info,
  Loader2,
  Mic,
  Plus,
  Send,
  Square,
  Volume2,
  X,
} from "lucide-react";
import { AppShell } from "@/components/AppShell";
import { useApp } from "@/components/AppProvider";
import { formatQty, UI_COPY } from "@/lib/i18n";
import type { SerializedProduct } from "@/lib/services/product-service";
import type { ParseCommandResponse } from "@/lib/services/voice-service";
import { CANONICAL_UNITS, type CanonicalUnit } from "@/lib/units";
import type { EnrichedVoiceAction, StockCheckResult } from "@/lib/voice/types";

interface EditablePreviewAction {
  actionId: string;
  selected: boolean;
  type: "ADD_STOCK" | "RECORD_SALE" | "SET_LOW_STOCK_THRESHOLD";
  productId: string;
  createNewMode: boolean;
  newProductName: string;
  newProductCategory: string;
  newProductUnit: CanonicalUnit;
  newProductPurchasePrice: string;
  newProductSellingPrice: string;
  quantity: string;
  unit: CanonicalUnit;
  amount: string;
  rawClause: string;
  warnings: string[];
  matchStatus: EnrichedVoiceAction["matchStatus"];
  candidates: EnrichedVoiceAction["candidates"];
}

interface VoiceHistoryItem {
  id: string;
  originalTranscript: string;
  detectedLanguage: string;
  status: string;
  providerUsed: string;
  createdAt: string;
}

interface BrowserSpeechRecognitionResultItem {
  transcript: string;
}

interface BrowserSpeechRecognitionResult {
  readonly isFinal: boolean;
  readonly length: number;
  [index: number]: BrowserSpeechRecognitionResultItem;
}

interface BrowserSpeechRecognitionEvent {
  readonly results: {
    readonly length: number;
    [index: number]: BrowserSpeechRecognitionResult;
  };
}

interface BrowserSpeechRecognitionErrorEvent {
  readonly error: string;
}

interface BrowserSpeechRecognition {
  lang: string;
  interimResults: boolean;
  continuous: boolean;
  maxAlternatives: number;
  onresult: ((ev: BrowserSpeechRecognitionEvent) => void) | null;
  onerror: ((ev: BrowserSpeechRecognitionErrorEvent) => void) | null;
  onend: (() => void) | null;
  start: () => void;
  stop: () => void;
}

type SpeechRecognitionConstructor = new () => BrowserSpeechRecognition;

const MAX_RECORDING_SECONDS = 30;
const COMPRESSED_AUDIO_BPS = 24_000;

const MIME_CANDIDATES = [
  "audio/webm;codecs=opus",
  "audio/webm",
  "audio/mp4",
  "audio/aac",
  "audio/ogg;codecs=opus",
  "audio/ogg",
];

function pickSupportedMimeType(): string {
  if (typeof window === "undefined" || typeof MediaRecorder === "undefined") {
    return "";
  }
  for (const mime of MIME_CANDIDATES) {
    if (MediaRecorder.isTypeSupported(mime)) {
      return mime;
    }
  }
  return "";
}

function getSpeechRecognitionCtor(): SpeechRecognitionConstructor | null {
  if (typeof window === "undefined") return null;
  const win = window as unknown as {
    SpeechRecognition?: SpeechRecognitionConstructor;
    webkitSpeechRecognition?: SpeechRecognitionConstructor;
  };
  return win.SpeechRecognition ?? win.webkitSpeechRecognition ?? null;
}

function speakAloud(text: string, isUrdu: boolean) {
  if (typeof window === "undefined" || !("speechSynthesis" in window)) {
    return;
  }
  try {
    window.speechSynthesis.cancel();
    const utterance = new SpeechSynthesisUtterance(text);
    const voices = window.speechSynthesis.getVoices();
    const targetPrefix = isUrdu ? "ur" : "en";
    const matchedVoice = voices.find((v) =>
      v.lang.toLowerCase().startsWith(targetPrefix)
    );
    if (matchedVoice) {
      utterance.voice = matchedVoice;
    }
    utterance.lang = isUrdu ? "ur-PK" : "en-PK";
    utterance.rate = 0.95;
    window.speechSynthesis.speak(utterance);
  } catch {
    // Ignore speech synthesis failures on unsupported browsers
  }
}

const SAMPLE_PHRASES = [
  "Aaj 10 kilo aata khareeda, 2000 rupay ka",
  "10 kilo aata khareeda 2000 ka, 5 cheeni bik gayi, doodh 3 litre bechay",
  "Mere paas kitna aata baqi hai?",
  "آج ۱۰ کلو آٹا خریدا ۲۰۰۰ روپے کا",
];

export default function MicPage() {
  const { lang, voiceStatus, pushToast, setVoiceFallbackNotice } = useApp();
  const t = UI_COPY[lang];

  const [products, setProducts] = useState<SerializedProduct[]>([]);
  const [recentCommands, setRecentCommands] = useState<VoiceHistoryItem[]>([]);

  // Capture mode: "audio" (Gemini 1-call / Mock) or "web-speech" (Browser Web Speech API -> Gemini text)
  const [captureMode, setCaptureMode] = useState<"audio" | "web-speech">(
    voiceStatus.configuredProvider === "web-speech" ? "web-speech" : "audio"
  );
  const [speechLang, setSpeechLang] = useState<"ur-PK" | "en-US">(
    lang === "ur" ? "ur-PK" : "ur-PK"
  );
  const [webSpeechSupported, setWebSpeechSupported] = useState(false);

  // Recorder & pipeline state
  const [phase, setPhase] = useState<
    | "idle"
    | "recording"
    | "transcribing"
    | "parsing"
    | "preview"
    | "confirming"
    | "done"
  >("idle");
  const [seconds, setSeconds] = useState(0);
  const [transcript, setTranscript] = useState("");
  const [providerNotice, setProviderNotice] = useState<string | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  // Preview state
  const [previewData, setPreviewData] = useState<ParseCommandResponse | null>(
    null
  );
  const [editableActions, setEditableActions] = useState<
    EditablePreviewAction[]
  >([]);
  const [stockChecks, setStockChecks] = useState<StockCheckResult[]>([]);

  const mediaRecorderRef = useRef<MediaRecorder | null>(null);
  const recognitionRef = useRef<BrowserSpeechRecognition | null>(null);
  const webSpeechTranscriptRef = useRef<string>("");
  const chunksRef = useRef<BlobPart[]>([]);
  const streamRef = useRef<MediaStream | null>(null);
  const timerRef = useRef<ReturnType<typeof setInterval> | null>(null);

  useEffect(() => {
    setWebSpeechSupported(getSpeechRecognitionCtor() !== null);
  }, []);

  useEffect(() => {
    if (voiceStatus.configuredProvider === "web-speech") {
      setCaptureMode("web-speech");
    }
  }, [voiceStatus.configuredProvider]);

  const loadProductsAndHistory = useCallback(async () => {
    try {
      const [prodRes, histRes] = await Promise.all([
        fetch("/api/products", { cache: "no-store" }),
        fetch("/api/voice/history", { cache: "no-store" }),
      ]);
      if (prodRes.ok) {
        const prodJson = (await prodRes.json()) as {
          products: SerializedProduct[];
        };
        setProducts(prodJson.products);
      }
      if (histRes.ok) {
        const histJson = (await histRes.json()) as {
          commands: VoiceHistoryItem[];
        };
        setRecentCommands(histJson.commands);
      }
    } catch {
      // Non-blocking background refresh
    }
  }, []);

  useEffect(() => {
    void loadProductsAndHistory();
    return () => {
      if (timerRef.current) clearInterval(timerRef.current);
      if (streamRef.current) {
        streamRef.current.getTracks().forEach((track) => track.stop());
      }
      if (recognitionRef.current) {
        try {
          recognitionRef.current.stop();
        } catch {
          // Ignore stop on unmount
        }
      }
    };
  }, [loadProductsAndHistory]);

  function stopMediaTracks() {
    if (timerRef.current) {
      clearInterval(timerRef.current);
      timerRef.current = null;
    }
    if (streamRef.current) {
      streamRef.current.getTracks().forEach((track) => track.stop());
      streamRef.current = null;
    }
  }

  function buildEditableActions(
    parsedActions: EnrichedVoiceAction[]
  ): EditablePreviewAction[] {
    return parsedActions
      .filter((a) => a.type !== "CHECK_STOCK")
      .map((a) => {
        const mappedType: EditablePreviewAction["type"] =
          a.type === "RECORD_SALE"
            ? "RECORD_SALE"
            : a.type === "SET_LOW_STOCK_THRESHOLD"
              ? "SET_LOW_STOCK_THRESHOLD"
              : "ADD_STOCK";

        const matchedId = a.matchedProduct?.id ?? "";
        const resolvedUnit: CanonicalUnit =
          a.unit ??
          (a.matchedProduct?.unit as CanonicalUnit | undefined) ??
          "kg";

        const defaultAmount =
          mappedType === "ADD_STOCK"
            ? a.totalCost
            : mappedType === "RECORD_SALE"
              ? a.totalRevenue
              : null;

        return {
          actionId: a.actionId,
          selected: a.type !== "UNKNOWN_OR_AMBIGUOUS",
          type: mappedType,
          productId: matchedId,
          createNewMode:
            a.matchStatus === "UNMATCHED" && Boolean(a.productName),
          newProductName: a.productName ?? "",
          newProductCategory: "General",
          newProductUnit: resolvedUnit,
          newProductPurchasePrice:
            mappedType === "ADD_STOCK" &&
            a.unitPrice !== null &&
            a.unitPrice !== undefined
              ? String(a.unitPrice)
              : "0",
          newProductSellingPrice:
            mappedType === "RECORD_SALE" &&
            a.unitPrice !== null &&
            a.unitPrice !== undefined
              ? String(a.unitPrice)
              : "0",
          quantity:
            a.quantity !== null && a.quantity !== undefined
              ? String(a.quantity)
              : "",
          unit: resolvedUnit,
          amount:
            defaultAmount !== null && defaultAmount !== undefined
              ? String(defaultAmount)
              : "",
          rawClause: a.rawClause,
          warnings: a.warnings,
          matchStatus: a.matchStatus,
          candidates: a.candidates,
        };
      });
  }

  function applyParsedResponse(data: ParseCommandResponse) {
    setVoiceFallbackNotice(
      data.fallbackReason ?? null,
      data.demoMode,
      data.providerUsed
    );
    if (data.fallbackReason) {
      setProviderNotice(data.fallbackReason);
    }
    setTranscript(data.originalTranscript);
    setPreviewData(data);
    setStockChecks(data.stockChecks ?? []);

    if (data.stockChecks && data.stockChecks.length > 0) {
      const useUrduSpeech = lang === "ur" || data.detectedLanguage === "ur";
      const combinedSpeech = data.stockChecks
        .map((c) => (useUrduSpeech ? c.spokenTextUr : c.spokenTextEn))
        .join(". ");
      speakAloud(combinedSpeech, useUrduSpeech);
    }

    const editables = buildEditableActions(data.actions);
    setEditableActions(editables);

    if (editables.length > 0) {
      setPhase("preview");
    } else {
      setPhase("done");
      void loadProductsAndHistory();
    }
  }

  function startWebSpeechRecording() {
    const Ctor = getSpeechRecognitionCtor();
    if (!Ctor) {
      setErrorMsg(
        "Browser Web Speech API is not supported here. Please type your command below."
      );
      return;
    }

    try {
      const recognition = new Ctor();
      recognition.lang = speechLang;
      recognition.interimResults = true;
      recognition.continuous = true;
      recognition.maxAlternatives = 1;
      webSpeechTranscriptRef.current = "";

      recognition.onresult = (event) => {
        let combined = "";
        for (let i = 0; i < event.results.length; i++) {
          const item = event.results[i]?.[0];
          if (item?.transcript) {
            combined += `${item.transcript} `;
          }
        }
        const cleaned = combined.trim();
        webSpeechTranscriptRef.current = cleaned;
        setTranscript(cleaned);
      };

      recognition.onerror = (event) => {
        if (timerRef.current) {
          clearInterval(timerRef.current);
          timerRef.current = null;
        }
        setPhase("idle");
        setErrorMsg(
          `Browser voice capture error (${event.error}). You can type your command or use Demo Mode.`
        );
      };

      recognition.onend = () => {
        if (timerRef.current) {
          clearInterval(timerRef.current);
          timerRef.current = null;
        }
        const captured = webSpeechTranscriptRef.current.trim();
        if (captured) {
          void handleParse(captured, "web-speech");
        } else {
          setPhase("idle");
        }
      };

      recognitionRef.current = recognition;
      setSeconds(0);
      setPhase("recording");
      recognition.start();

      timerRef.current = setInterval(() => {
        setSeconds((prev) => {
          const next = prev + 1;
          if (next >= MAX_RECORDING_SECONDS) {
            stopRecording();
            pushToast("info", "Recording capped at 30 seconds.");
          }
          return next;
        });
      }, 1000);
    } catch (err) {
      setPhase("idle");
      setErrorMsg(
        err instanceof Error
          ? err.message
          : "Could not start Browser Web Speech API."
      );
    }
  }

  async function startAudioRecording() {
    if (
      typeof navigator === "undefined" ||
      !navigator.mediaDevices?.getUserMedia ||
      typeof MediaRecorder === "undefined"
    ) {
      if (webSpeechSupported) {
        setCaptureMode("web-speech");
        startWebSpeechRecording();
        return;
      }
      setErrorMsg(
        "Microphone recording is not supported on this browser. Please type your command below."
      );
      return;
    }

    try {
      let stream: MediaStream;
      try {
        stream = await navigator.mediaDevices.getUserMedia({
          audio: {
            channelCount: 1,
            sampleRate: 16000,
            echoCancellation: true,
            noiseSuppression: true,
          },
        });
      } catch {
        stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      }
      streamRef.current = stream;

      const mimeType = pickSupportedMimeType();
      let recorder: MediaRecorder;
      try {
        recorder = mimeType
          ? new MediaRecorder(stream, {
              mimeType,
              audioBitsPerSecond: COMPRESSED_AUDIO_BPS,
            })
          : new MediaRecorder(stream, {
              audioBitsPerSecond: COMPRESSED_AUDIO_BPS,
            });
      } catch {
        recorder = mimeType
          ? new MediaRecorder(stream, { mimeType })
          : new MediaRecorder(stream);
      }

      chunksRef.current = [];
      recorder.ondataavailable = (ev) => {
        if (ev.data.size > 0) {
          chunksRef.current.push(ev.data);
        }
      };

      recorder.onstop = () => {
        const actualMime = recorder.mimeType || mimeType || "audio/webm";
        const blob = new Blob(chunksRef.current, { type: actualMime });
        stopMediaTracks();
        void uploadCompressedAudio(blob, actualMime);
      };

      mediaRecorderRef.current = recorder;
      setSeconds(0);
      setPhase("recording");
      recorder.start(250);

      timerRef.current = setInterval(() => {
        setSeconds((prev) => {
          const next = prev + 1;
          if (next >= MAX_RECORDING_SECONDS) {
            stopRecording();
            pushToast("info", "Recording capped at 30 seconds.");
          }
          return next;
        });
      }, 1000);
    } catch (err) {
      stopMediaTracks();
      setPhase("idle");
      const msg =
        err instanceof Error ? err.message : "Microphone permission denied";
      setErrorMsg(
        `Could not access microphone (${msg}). You can type your command below.`
      );
    }
  }

  async function startRecording() {
    setErrorMsg(null);
    if (captureMode === "web-speech") {
      startWebSpeechRecording();
    } else {
      await startAudioRecording();
    }
  }

  function stopRecording() {
    if (captureMode === "web-speech") {
      const rec = recognitionRef.current;
      if (rec) {
        setPhase("parsing");
        try {
          rec.stop();
        } catch {
          setPhase("idle");
        }
      } else {
        setPhase("idle");
      }
      return;
    }

    const recorder = mediaRecorderRef.current;
    if (recorder && recorder.state !== "inactive") {
      setPhase("transcribing");
      recorder.stop();
    } else {
      stopMediaTracks();
      setPhase("idle");
    }
  }

  async function uploadCompressedAudio(blob: Blob, mimeType: string) {
    if (blob.size === 0) {
      setPhase("idle");
      setErrorMsg("Recording was empty. Please try speaking again.");
      return;
    }

    setPhase("transcribing");
    try {
      const ext = mimeType.includes("mp4")
        ? "m4a"
        : mimeType.includes("ogg")
          ? "ogg"
          : "webm";
      const formData = new FormData();
      formData.append("audio", blob, `recording.${ext}`);
      formData.append("languageHint", lang);

      const res = await fetch("/api/voice/transcribe", {
        method: "POST",
        body: formData,
      });

      const data = (await res.json()) as ParseCommandResponse & {
        error?: { message?: string };
      };

      if (!res.ok) {
        throw new Error(data.error?.message ?? "Audio processing failed");
      }

      if (data.recommendWebSpeech && webSpeechSupported) {
        setCaptureMode("web-speech");
        const notice =
          data.fallbackReason ??
          "Switched to Browser Web Speech API for your next recording.";
        setProviderNotice(notice);
        pushToast("info", notice);
      }

      applyParsedResponse(data);
    } catch (err) {
      setPhase("idle");
      if (webSpeechSupported) {
        setCaptureMode("web-speech");
        setProviderNotice(
          "Audio upload failed — switched to Browser Web Speech API. Tap Mic to speak or type below."
        );
      }
      setErrorMsg(
        err instanceof Error
          ? err.message
          : "Could not process audio. Try Browser Speech or typing your command."
      );
    }
  }

  async function handleParse(
    commandText?: string,
    sourceHint: "web-speech" | "manual-edit" = "manual-edit"
  ) {
    const textToParse = (commandText ?? transcript).trim();
    if (!textToParse) {
      setErrorMsg("Please record audio or type a command first.");
      return;
    }

    setErrorMsg(null);
    setPhase("parsing");
    try {
      const res = await fetch("/api/voice/parse", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ transcript: textToParse, sourceHint }),
      });

      const data = (await res.json()) as ParseCommandResponse & {
        error?: { message?: string };
      };

      if (!res.ok) {
        throw new Error(data.error?.message ?? "Failed to parse command");
      }

      if (data.rateLimited && data.fallbackReason) {
        pushToast("info", data.fallbackReason);
      }

      applyParsedResponse(data);
    } catch (err) {
      setPhase("idle");
      setErrorMsg(
        err instanceof Error ? err.message : "Failed to parse command"
      );
    }
  }

  function updateEditableAction(
    actionId: string,
    patch: Partial<EditablePreviewAction>
  ) {
    setEditableActions((prev) =>
      prev.map((item) =>
        item.actionId === actionId ? { ...item, ...patch } : item
      )
    );
  }

  async function handleConfirm(onlySelected: boolean) {
    if (!previewData) return;
    const targets = onlySelected
      ? editableActions.filter((a) => a.selected)
      : editableActions;

    if (targets.length === 0) {
      setErrorMsg("Select at least one item to confirm.");
      return;
    }

    for (const item of targets) {
      const qtyNum = Number(item.quantity);
      if (!Number.isFinite(qtyNum) || qtyNum <= 0) {
        setErrorMsg(
          `Please enter a valid quantity greater than 0 for "${item.rawClause || item.newProductName || "item"}".`
        );
        return;
      }
      if (!item.createNewMode && !item.productId) {
        setErrorMsg(
          `Please select a product (or choose Create New) for "${item.rawClause || "item"}".`
        );
        return;
      }
      if (item.createNewMode && !item.newProductName.trim()) {
        setErrorMsg("Please enter a product name for the new product.");
        return;
      }
    }

    setErrorMsg(null);
    setPhase("confirming");

    try {
      const payload = {
        voiceCommandId: previewData.voiceCommandId,
        actions: targets.map((item) => {
          const parsedAmount = item.amount.trim() ? Number(item.amount) : null;
          return {
            actionId: item.actionId,
            type: item.type,
            productId: item.createNewMode ? null : item.productId,
            createNewProduct: item.createNewMode
              ? {
                  name: item.newProductName.trim(),
                  category: item.newProductCategory.trim() || "General",
                  unit: item.newProductUnit,
                  purchasePrice: Number(item.newProductPurchasePrice) || 0,
                  sellingPrice: Number(item.newProductSellingPrice) || 0,
                  lowStockThreshold: 5,
                }
              : undefined,
            quantity: Number(item.quantity),
            unit: item.unit,
            totalCost:
              item.type === "ADD_STOCK" && parsedAmount !== null
                ? parsedAmount
                : null,
            totalRevenue:
              item.type === "RECORD_SALE" && parsedAmount !== null
                ? parsedAmount
                : null,
            note: item.rawClause || undefined,
          };
        }),
      };

      const res = await fetch("/api/voice/confirm", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });

      const data = (await res.json()) as {
        createdTransactions?: unknown[];
        updatedProducts?: SerializedProduct[];
        error?: { message?: string };
      };

      if (!res.ok) {
        throw new Error(data.error?.message ?? "Confirmation failed");
      }

      setPhase("done");
      pushToast(
        "success",
        `Saved ${targets.length} item${targets.length > 1 ? "s" : ""} to your Hisaab!`
      );
      await loadProductsAndHistory();
    } catch (err) {
      setPhase("preview");
      setErrorMsg(
        err instanceof Error ? err.message : "Could not confirm command"
      );
    }
  }

  async function handleCancel() {
    if (previewData) {
      try {
        await fetch("/api/voice/cancel", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ voiceCommandId: previewData.voiceCommandId }),
        });
      } catch {
        // Ignore cancel network errors
      }
    }
    setPreviewData(null);
    setEditableActions([]);
    setStockChecks([]);
    setPhase("idle");
    setErrorMsg(null);
    pushToast("info", "Voice command cancelled.");
    void loadProductsAndHistory();
  }

  const formattedTimer = `${String(Math.floor(seconds / 60)).padStart(2, "0")}:${String(seconds % 60).padStart(2, "0")} / 00:30`;

  return (
    <AppShell>
      <div className="space-y-5">
        {/* Recorder Card */}
        <section className="card-surface rounded-3xl p-6 text-center space-y-5">
          <div>
            <h2 className="text-xl font-bold text-[var(--text-ink)]">
              {t.micPromptTitle}
            </h2>
            <p className="mt-1 text-sm text-[var(--text-muted)]">
              {t.micPromptSub}
            </p>
          </div>

          {/* Capture Mode & Speech Language Selector */}
          <div className="flex flex-wrap items-center justify-center gap-2 text-xs">
            <button
              type="button"
              onClick={() => setCaptureMode("audio")}
              className={`min-h-[38px] rounded-xl px-3 font-semibold ${
                captureMode === "audio"
                  ? "bg-[var(--primary)] text-white"
                  : "bg-[var(--bg-muted)] text-[var(--text-ink)]"
              }`}
            >
              AI Audio (30s compressed)
            </button>
            {webSpeechSupported && (
              <button
                type="button"
                onClick={() => setCaptureMode("web-speech")}
                className={`min-h-[38px] rounded-xl px-3 font-semibold ${
                  captureMode === "web-speech"
                    ? "bg-[var(--primary)] text-white"
                    : "bg-[var(--bg-muted)] text-[var(--text-ink)]"
                }`}
              >
                Browser Speech ({speechLang})
              </button>
            )}
            {captureMode === "web-speech" && (
              <button
                type="button"
                onClick={() =>
                  setSpeechLang((prev) =>
                    prev === "ur-PK" ? "en-US" : "ur-PK"
                  )
                }
                className="min-h-[38px] rounded-xl border border-[var(--border-soft)] px-3 font-semibold"
              >
                Switch to {speechLang === "ur-PK" ? "en-US" : "ur-PK"}
              </button>
            )}
          </div>

          {/* Small fallback / 429 notice */}
          {providerNotice && (
            <div
              role="status"
              className="flex items-start gap-2 rounded-2xl bg-[var(--amber-soft)] px-3.5 py-2.5 text-start text-xs font-medium text-[var(--text-ink)]"
            >
              <Info className="h-4 w-4 shrink-0 text-[var(--amber-hover)] mt-0.5" />
              <span>{providerNotice}</span>
            </div>
          )}

          <div className="flex flex-col items-center justify-center py-2">
            {phase === "recording" ? (
              <button
                type="button"
                onClick={stopRecording}
                aria-label={t.tapToStop}
                className="mic-pulse flex h-28 w-28 items-center justify-center rounded-full bg-[var(--coral)] text-white shadow-xl focus:outline-none focus:ring-4 focus:ring-[var(--coral)]/40"
              >
                <Square className="h-10 w-10 fill-current" />
              </button>
            ) : (
              <button
                type="button"
                disabled={phase === "transcribing" || phase === "parsing"}
                onClick={() => void startRecording()}
                aria-label={t.tapToSpeak}
                className="flex h-28 w-28 items-center justify-center rounded-full bg-[var(--amber)] text-white shadow-xl transition-transform hover:bg-[var(--amber-hover)] active:scale-95 disabled:opacity-60 focus:outline-none focus:ring-4 focus:ring-[var(--amber)]/40"
              >
                {phase === "transcribing" || phase === "parsing" ? (
                  <Loader2 className="h-10 w-10 animate-spin" />
                ) : (
                  <Mic className="h-11 w-11" />
                )}
              </button>
            )}

            {phase === "recording" ? (
              <div className="mt-4 flex flex-col items-center gap-2">
                <span className="font-mono text-base font-bold text-[var(--coral)]">
                  {formattedTimer}
                </span>
                <div
                  className="flex h-7 items-center gap-1.5"
                  aria-hidden="true"
                >
                  {[0, 120, 240, 80, 180, 60, 200].map((delay, idx) => (
                    <span
                      key={idx}
                      style={{ animationDelay: `${delay}ms` }}
                      className="wave-bar inline-block h-6 w-1.5 rounded-full bg-[var(--amber)]"
                    />
                  ))}
                </div>
                <p className="text-sm font-semibold text-[var(--coral)]">
                  {t.tapToStop}
                </p>
              </div>
            ) : phase === "transcribing" || phase === "parsing" ? (
              <p className="mt-3 text-sm font-semibold text-[var(--primary)]">
                {t.processing}
              </p>
            ) : (
              <p className="mt-3 text-sm font-semibold text-[var(--text-muted)]">
                {t.tapToSpeak} (max 30s)
              </p>
            )}
          </div>

          {/* Typed / Editable Transcript Fallback Box */}
          <div className="text-start space-y-2">
            <label
              htmlFor="voice-transcript-box"
              className="block text-sm font-semibold text-[var(--text-ink)]"
            >
              {t.typeCommandLabel}
            </label>
            <textarea
              id="voice-transcript-box"
              rows={3}
              value={transcript}
              onChange={(e) => setTranscript(e.target.value)}
              placeholder={t.typeCommandPlaceholder}
              className="w-full rounded-2xl border border-[var(--border-soft)] bg-[var(--bg-page)] p-3.5 text-base focus:border-[var(--primary)] focus:outline-none"
            />
            <button
              type="button"
              disabled={phase === "parsing" || phase === "transcribing"}
              onClick={() => void handleParse(undefined, "manual-edit")}
              className="flex min-h-[48px] w-full items-center justify-center gap-2 rounded-2xl bg-[var(--primary)] px-4 py-3 text-base font-semibold text-white hover:bg-[var(--primary-hover)] disabled:opacity-60"
            >
              <Send className="h-5 w-5" />
              <span>{t.parseCommand}</span>
            </button>
          </div>

          {/* Quick Demo Phrases */}
          <div className="text-start space-y-2 pt-1">
            <p className="text-xs font-semibold text-[var(--text-muted)]">
              Quick examples (tap to fill & test):
            </p>
            <div className="flex flex-wrap gap-2">
              {SAMPLE_PHRASES.map((phrase) => (
                <button
                  key={phrase}
                  type="button"
                  onClick={() => {
                    setTranscript(phrase);
                    void handleParse(phrase, "manual-edit");
                  }}
                  className="rounded-xl border border-[var(--border-soft)] bg-[var(--bg-page)] px-3 py-2 text-xs font-medium text-[var(--text-ink)] hover:border-[var(--primary)]"
                >
                  {phrase}
                </button>
              ))}
            </div>
          </div>
        </section>

        {/* Error Box */}
        {errorMsg && (
          <div
            role="alert"
            className="flex items-start gap-2.5 rounded-2xl border border-[var(--coral)] bg-[var(--coral-soft)] p-4 text-sm font-medium text-[var(--coral)]"
          >
            <AlertTriangle className="h-5 w-5 shrink-0 mt-0.5" />
            <span>{errorMsg}</span>
          </div>
        )}

        {/* Instant CHECK_STOCK Answers */}
        {stockChecks.length > 0 && (
          <section className="card-surface rounded-3xl p-5 space-y-3 border-[var(--primary)]">
            <div className="flex items-center justify-between">
              <h3 className="text-base font-bold text-[var(--primary)]">
                Instant Stock Check
              </h3>
              <button
                type="button"
                onClick={() => {
                  const isUr =
                    lang === "ur" || previewData?.detectedLanguage === "ur";
                  const speech = stockChecks
                    .map((c) => (isUr ? c.spokenTextUr : c.spokenTextEn))
                    .join(". ");
                  speakAloud(speech, isUr);
                }}
                className="flex min-h-[44px] items-center gap-1.5 rounded-xl bg-[var(--primary-soft)] px-3 text-xs font-semibold text-[var(--primary)]"
              >
                <Volume2 className="h-4 w-4" />
                <span>{t.speakAgain}</span>
              </button>
            </div>

            {stockChecks.map((check) => (
              <div
                key={check.actionId}
                className={`rounded-2xl p-4 ${
                  check.isLowStock
                    ? "bg-[var(--coral-soft)]"
                    : "bg-[var(--primary-soft)]"
                }`}
              >
                <p className="text-base font-bold text-[var(--text-ink)]">
                  {check.productName}
                  {check.quantity !== null && check.unit
                    ? ` — ${formatQty(check.quantity)} ${check.unit}`
                    : ""}
                </p>
                <p className="mt-1 text-sm text-[var(--text-ink)]">
                  {lang === "ur" ? check.spokenTextUr : check.spokenTextEn}
                </p>
              </div>
            ))}
          </section>
        )}

        {/* Preview & Confirmation Cards */}
        {(phase === "preview" || phase === "confirming") && previewData && (
          <section className="space-y-4">
            <div className="card-surface rounded-3xl p-5 space-y-3">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <h3 className="text-base font-bold">
                  Confirm Actions ({editableActions.length})
                </h3>
                <div className="flex items-center gap-2 text-xs">
                  <span className="rounded-lg bg-[var(--bg-muted)] px-2 py-1 font-medium">
                    Lang: {previewData.detectedLanguage}
                  </span>
                  <span
                    className={`rounded-lg px-2 py-1 font-semibold ${
                      previewData.demoMode
                        ? "bg-[var(--amber-soft)] text-[var(--amber-hover)]"
                        : "bg-[var(--primary-soft)] text-[var(--primary)]"
                    }`}
                  >
                    {previewData.demoMode
                      ? "DEMO MODE"
                      : previewData.providerUsed === "web-speech"
                        ? "Web Speech + Gemini"
                        : "Gemini AI"}
                  </span>
                </div>
              </div>
              <p className="rounded-xl bg-[var(--bg-page)] px-3 py-2 text-sm italic text-[var(--text-muted)]">
                &ldquo;{previewData.originalTranscript}&rdquo;
              </p>
              <p className="text-[11px] text-[var(--text-muted)]">
                Need to fix the transcript? Edit it above and tap{" "}
                <span className="font-semibold">{t.parseCommand}</span> to
                re-parse via text.
              </p>
            </div>

            {editableActions.map((item, idx) => (
              <div
                key={item.actionId}
                className={`card-surface rounded-3xl p-5 space-y-4 ${
                  !item.selected ? "opacity-60" : ""
                }`}
              >
                <div className="flex items-center justify-between gap-3">
                  <label className="flex min-h-[44px] cursor-pointer items-center gap-2.5 text-sm font-bold">
                    <input
                      type="checkbox"
                      checked={item.selected}
                      onChange={(e) =>
                        updateEditableAction(item.actionId, {
                          selected: e.target.checked,
                        })
                      }
                      className="h-5 w-5 accent-[var(--primary)]"
                    />
                    <span>Action #{idx + 1}</span>
                  </label>

                  <select
                    aria-label="Action type"
                    value={item.type}
                    onChange={(e) =>
                      updateEditableAction(item.actionId, {
                        type: e.target.value as EditablePreviewAction["type"],
                      })
                    }
                    className="min-h-[44px] rounded-xl border border-[var(--border-soft)] bg-[var(--bg-page)] px-3 text-sm font-semibold"
                  >
                    <option value="ADD_STOCK">Purchase (+ Stock)</option>
                    <option value="RECORD_SALE">Sale (- Stock)</option>
                    <option value="SET_LOW_STOCK_THRESHOLD">
                      Low Stock Alert
                    </option>
                  </select>
                </div>

                {item.warnings.length > 0 && (
                  <div className="space-y-1.5">
                    {item.warnings.map((w, wIdx) => (
                      <div
                        key={wIdx}
                        className="flex items-start gap-2 rounded-xl bg-[var(--amber-soft)] px-3 py-2 text-xs font-medium text-[var(--text-ink)]"
                      >
                        <AlertTriangle className="h-4 w-4 shrink-0 text-[var(--amber-hover)] mt-0.5" />
                        <span>{w}</span>
                      </div>
                    ))}
                  </div>
                )}

                <div className="space-y-2">
                  <div className="flex items-center justify-between">
                    <label className="text-xs font-semibold text-[var(--text-muted)]">
                      Product
                    </label>
                    <button
                      type="button"
                      onClick={() =>
                        updateEditableAction(item.actionId, {
                          createNewMode: !item.createNewMode,
                        })
                      }
                      className="flex items-center gap-1 text-xs font-semibold text-[var(--primary)]"
                    >
                      <Plus className="h-3.5 w-3.5" />
                      <span>
                        {item.createNewMode
                          ? "Pick Existing Product"
                          : "Create New Product"}
                      </span>
                    </button>
                  </div>

                  {item.matchStatus === "AMBIGUOUS" &&
                    item.candidates.length > 0 &&
                    !item.createNewMode && (
                      <div className="flex flex-wrap gap-2">
                        {item.candidates.map((cand) => (
                          <button
                            key={cand.id}
                            type="button"
                            onClick={() =>
                              updateEditableAction(item.actionId, {
                                productId: cand.id,
                                unit: (cand.unit as CanonicalUnit) || item.unit,
                              })
                            }
                            className={`rounded-xl border px-3 py-2 text-xs font-semibold ${
                              item.productId === cand.id
                                ? "border-[var(--primary)] bg-[var(--primary-soft)] text-[var(--primary)]"
                                : "border-[var(--border-soft)] bg-[var(--bg-page)]"
                            }`}
                          >
                            {cand.name} ({formatQty(cand.quantity)} {cand.unit})
                          </button>
                        ))}
                      </div>
                    )}

                  {!item.createNewMode ? (
                    <select
                      aria-label="Select product"
                      value={item.productId}
                      onChange={(e) => {
                        const prod = products.find(
                          (p) => p.id === e.target.value
                        );
                        updateEditableAction(item.actionId, {
                          productId: e.target.value,
                          unit: (prod?.unit as CanonicalUnit) || item.unit,
                        });
                      }}
                      className="min-h-[48px] w-full rounded-xl border border-[var(--border-soft)] bg-[var(--bg-page)] px-3 text-base"
                    >
                      <option value="">-- Choose a product --</option>
                      {products.map((p) => (
                        <option key={p.id} value={p.id}>
                          {p.name} ({formatQty(p.quantity)} {p.unit})
                        </option>
                      ))}
                    </select>
                  ) : (
                    <div className="rounded-2xl border border-[var(--primary)]/40 bg-[var(--primary-soft)]/40 p-3 space-y-2.5">
                      <p className="text-xs font-bold text-[var(--primary)]">
                        New Product Details
                      </p>
                      <input
                        type="text"
                        value={item.newProductName}
                        onChange={(e) =>
                          updateEditableAction(item.actionId, {
                            newProductName: e.target.value,
                          })
                        }
                        placeholder="Product name"
                        className="min-h-[44px] w-full rounded-xl border border-[var(--border-soft)] bg-[var(--bg-card)] px-3 text-sm"
                      />
                      <div className="grid grid-cols-2 gap-2">
                        <input
                          type="text"
                          value={item.newProductCategory}
                          onChange={(e) =>
                            updateEditableAction(item.actionId, {
                              newProductCategory: e.target.value,
                            })
                          }
                          placeholder="Category"
                          className="min-h-[44px] rounded-xl border border-[var(--border-soft)] bg-[var(--bg-card)] px-3 text-sm"
                        />
                        <select
                          value={item.newProductUnit}
                          onChange={(e) =>
                            updateEditableAction(item.actionId, {
                              newProductUnit: e.target.value as CanonicalUnit,
                              unit: e.target.value as CanonicalUnit,
                            })
                          }
                          className="min-h-[44px] rounded-xl border border-[var(--border-soft)] bg-[var(--bg-card)] px-3 text-sm"
                        >
                          {CANONICAL_UNITS.map((u) => (
                            <option key={u} value={u}>
                              {u}
                            </option>
                          ))}
                        </select>
                      </div>
                    </div>
                  )}
                </div>

                <div className="grid grid-cols-3 gap-2.5">
                  <div>
                    <label className="mb-1 block text-xs font-semibold text-[var(--text-muted)]">
                      Quantity
                    </label>
                    <input
                      type="number"
                      step="any"
                      min="0"
                      value={item.quantity}
                      onChange={(e) =>
                        updateEditableAction(item.actionId, {
                          quantity: e.target.value,
                        })
                      }
                      className="min-h-[48px] w-full rounded-xl border border-[var(--border-soft)] bg-[var(--bg-page)] px-3 text-base font-semibold"
                    />
                  </div>

                  <div>
                    <label className="mb-1 block text-xs font-semibold text-[var(--text-muted)]">
                      Unit
                    </label>
                    <select
                      value={item.unit}
                      onChange={(e) =>
                        updateEditableAction(item.actionId, {
                          unit: e.target.value as CanonicalUnit,
                        })
                      }
                      className="min-h-[48px] w-full rounded-xl border border-[var(--border-soft)] bg-[var(--bg-page)] px-2 text-base"
                    >
                      {CANONICAL_UNITS.map((u) => (
                        <option key={u} value={u}>
                          {u}
                        </option>
                      ))}
                    </select>
                  </div>

                  <div>
                    <label className="mb-1 block text-xs font-semibold text-[var(--text-muted)]">
                      {item.type === "ADD_STOCK"
                        ? "Total Cost (PKR)"
                        : item.type === "RECORD_SALE"
                          ? "Total Sale (PKR)"
                          : "Threshold"}
                    </label>
                    {item.type === "SET_LOW_STOCK_THRESHOLD" ? (
                      <div className="flex min-h-[48px] items-center rounded-xl bg-[var(--bg-muted)] px-3 text-xs text-[var(--text-muted)]">
                        Uses Qty
                      </div>
                    ) : (
                      <input
                        type="number"
                        step="any"
                        min="0"
                        value={item.amount}
                        onChange={(e) =>
                          updateEditableAction(item.actionId, {
                            amount: e.target.value,
                          })
                        }
                        placeholder="Auto"
                        className="min-h-[48px] w-full rounded-xl border border-[var(--border-soft)] bg-[var(--bg-page)] px-3 text-base font-semibold"
                      />
                    )}
                  </div>
                </div>
              </div>
            ))}

            <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-3">
              <button
                type="button"
                disabled={phase === "confirming"}
                onClick={() => void handleConfirm(false)}
                className="flex min-h-[52px] items-center justify-center gap-2 rounded-2xl bg-[var(--success)] px-4 font-bold text-white shadow-md hover:opacity-95 disabled:opacity-60"
              >
                <CheckCircle2 className="h-5 w-5" />
                <span>{t.confirmAll}</span>
              </button>

              <button
                type="button"
                disabled={phase === "confirming"}
                onClick={() => void handleConfirm(true)}
                className="flex min-h-[52px] items-center justify-center gap-2 rounded-2xl bg-[var(--primary)] px-4 font-bold text-white hover:bg-[var(--primary-hover)] disabled:opacity-60"
              >
                <Check className="h-5 w-5" />
                <span>{t.confirmSelected}</span>
              </button>

              <button
                type="button"
                disabled={phase === "confirming"}
                onClick={() => void handleCancel()}
                className="flex min-h-[52px] items-center justify-center gap-2 rounded-2xl border border-[var(--border-soft)] bg-[var(--bg-card)] px-4 font-semibold text-[var(--text-ink)] hover:bg-[var(--bg-muted)]"
              >
                <X className="h-5 w-5" />
                <span>{t.cancel}</span>
              </button>
            </div>
          </section>
        )}

        {/* Recent Saved Transcripts */}
        {recentCommands.length > 0 && (
          <section className="card-surface rounded-3xl p-5 space-y-3">
            <h3 className="text-base font-bold">Saved Voice Commands</h3>
            <ul className="divide-y divide-[var(--border-soft)]">
              {recentCommands.slice(0, 6).map((cmd) => (
                <li key={cmd.id} className="py-2.5 first:pt-0 last:pb-0">
                  <div className="flex items-center justify-between gap-2">
                    <p className="text-sm font-medium text-[var(--text-ink)]">
                      &ldquo;{cmd.originalTranscript}&rdquo;
                    </p>
                    <span
                      className={`shrink-0 rounded-lg px-2 py-0.5 text-[11px] font-bold ${
                        cmd.status === "CONFIRMED"
                          ? "bg-[var(--success-soft)] text-[var(--success)]"
                          : cmd.status === "CANCELLED"
                            ? "bg-[var(--bg-muted)] text-[var(--text-muted)]"
                            : "bg-[var(--amber-soft)] text-[var(--amber-hover)]"
                      }`}
                    >
                      {cmd.status}
                    </span>
                  </div>
                  <p className="mt-0.5 text-[11px] text-[var(--text-muted)]">
                    {cmd.detectedLanguage} • {cmd.providerUsed} •{" "}
                    {new Date(cmd.createdAt).toLocaleString()}
                  </p>
                </li>
              ))}
            </ul>
          </section>
        )}
      </div>
    </AppShell>
  );
}
