"use client";

import Link from "next/link";
import { useEffect, useRef, useState } from "react";
import { ArrowRight, Mic2, Square, Type } from "lucide-react";
import { ApiError, api, Command } from "@/lib/api";
import { CommandReviewPanel } from "@/components/CommandReviewPanel";
import { useLang } from "@/lib/lang-context";

type SpeechResult = { isFinal: boolean; 0: { transcript: string } };
type SpeechEvent = { resultIndex: number; results: ArrayLike<SpeechResult> };
type SpeechInstance = {
  continuous: boolean; interimResults: boolean; lang: string;
  onresult: ((event: SpeechEvent) => void) | null;
  onerror: ((event: { error: string }) => void) | null;
  onend: (() => void) | null;
  start: () => void; stop: () => void;
};
type SpeechConstructor = new () => SpeechInstance;
declare global { interface Window { SpeechRecognition?: SpeechConstructor; webkitSpeechRecognition?: SpeechConstructor } }

export default function VoicePage() {
  const { t } = useLang();
  const [recording, setRecording] = useState(false);
  const [transcript, setTranscript] = useState("");
  const [elapsed, setElapsed] = useState(0);
  const [language, setLanguage] = useState("ur-PK");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [command, setCommand] = useState<Command | null>(null);
  const [manual, setManual] = useState(false);
  const recognition = useRef<SpeechInstance | null>(null);
  const recorder = useRef<MediaRecorder | null>(null);
  const mediaStream = useRef<MediaStream | null>(null);
  const audioParts = useRef<Blob[]>([]);
  const startedAt = useRef<number>(0);
  const liveText = useRef("");
  const confirmedText = useRef("");

  useEffect(() => {
    if (!recording) return;
    const timer = window.setInterval(() => setElapsed(Math.floor((Date.now() - startedAt.current) / 1000)), 300);
    return () => window.clearInterval(timer);
  }, [recording]);

  useEffect(() => () => {
    recognition.current?.stop();
    recorder.current?.stop();
    mediaStream.current?.getTracks().forEach((track) => track.stop());
  }, []);

  async function submitText(value: string) {
    const clean = value.trim();
    if (!clean) { setError(t("emptyText")); return; }
    setBusy(true);
    setError("");
    try {
      setCommand(await api<Command>("/commands/text", { method: "POST", body: JSON.stringify({ text: clean, language_hint: language }) }));
    } catch (cause) {
      setError(cause instanceof ApiError ? cause.message : t("textFailed"));
    } finally {
      setBusy(false);
    }
  }

  function startLivePreview(): boolean {
    const Recognition = window.SpeechRecognition ?? window.webkitSpeechRecognition;
    if (!Recognition) return false;
    const instance = new Recognition();
    instance.continuous = true;
    instance.interimResults = true;
    instance.lang = language;
    instance.onresult = (event) => {
      let interim = "";
      for (let i = event.resultIndex; i < event.results.length; i++) {
        const r = event.results[i];
        if (r.isFinal) confirmedText.current = `${confirmedText.current} ${r[0].transcript}`.trim();
        else interim += r[0].transcript;
      }
      const next = interim ? `${confirmedText.current} ${interim}`.trim() : confirmedText.current;
      liveText.current = next;
      setTranscript(next);
    };
    instance.onerror = (event) => {
      const messages: Record<string, string> = {
        "not-allowed": "مائیک کی اجازت نہیں ملی۔ براؤزر کی اجازت چیک کریں۔",
        "service-not-allowed": "اس براؤزر میں آواز کی شناخت کی سروس دستیاب نہیں۔",
        "audio-capture": "مائیکروفون دستیاب نہیں یا کسی اور ایپ میں استعمال ہو رہا ہے۔",
        network: "آواز کی شناخت کے لیے انٹرنیٹ کنکشن درکار ہے۔",
        "language-not-supported": "اس براؤزر میں منتخب زبان کی شناخت دستیاب نہیں۔",
        "no-speech": "آواز موصول نہیں ہوئی۔ مائیک کے قریب بول کر دوبارہ کوشش کریں۔",
      };
      setError(messages[event.error] ?? `آواز کی شناخت میں مسئلہ آیا (${event.error})۔`);
    };
    instance.onend = () => undefined;
    recognition.current = instance;
    try { instance.start(); return true; } catch { recognition.current = null; return false; }
  }

  async function sendAudio(blob: Blob, fallbackText: string) {
    const form = new FormData();
    form.set("audio", new File([blob], "voice.webm", { type: blob.type || "audio/webm" }));
    form.set("language_hint", language.slice(0, 2));
    setBusy(true);
    try {
      const result = await api<Command>("/voice/commands", { method: "POST", body: form });
      setTranscript(result.transcript ?? fallbackText);
      setCommand(result);
    } catch (cause) {
      if (fallbackText.trim()) { await submitText(fallbackText); }
      else {
        setManual(true);
        setError(cause instanceof ApiError ? cause.message : t("sttFailed"));
      }
    } finally { setBusy(false); }
  }

  async function startCapture() {
    setError(""); setTranscript(""); setElapsed(0); setManual(false); setCommand(null);
    liveText.current = ""; confirmedText.current = ""; startedAt.current = Date.now();
    if (!navigator.mediaDevices?.getUserMedia || !window.MediaRecorder) {
      if (startLivePreview()) { setRecording(true); return; }
      setManual(true); setError(t("noMic")); return;
    }
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      mediaStream.current = stream;
      const mediaRecorder = new MediaRecorder(stream);
      audioParts.current = [];
      mediaRecorder.ondataavailable = (e) => { if (e.data.size) audioParts.current.push(e.data); };
      mediaRecorder.onstop = () => {
        stream.getTracks().forEach((t) => t.stop());
        mediaStream.current = null;
        const blob = new Blob(audioParts.current, { type: mediaRecorder.mimeType || "audio/webm" });
        void sendAudio(blob, liveText.current);
      };
      recorder.current = mediaRecorder;
      mediaRecorder.start();
      startLivePreview();
      setRecording(true);
    } catch { setManual(true); setError(t("micDenied")); }
  }

  function stopCapture() {
    setRecording(false);
    recognition.current?.stop();
    if (recorder.current?.state === "recording") {
      recorder.current.stop(); recorder.current = null; recognition.current = null; return;
    }
    if (recognition.current && transcript.trim()) void submitText(transcript);
    recognition.current = null;
  }

  const timeLabel = `${String(Math.floor(elapsed / 60)).padStart(2, "0")}:${String(elapsed % 60).padStart(2, "0")}`;

  return (
    <section className="voice-page">
      <Link href="/" className="back-link"><ArrowRight size={19} /> {t("goBack")}</Link>

      <div className="voice-intro">
        <h2>{t("voiceTitle")}</h2>
        <p>{t("voiceDesc")}</p>
      </div>

      <section className="card capture-card" aria-label={t("startRecording")}>
        <label className="language-label">
          {t("voiceLang")}
          <select value={language} onChange={(e) => setLanguage(e.target.value)} disabled={recording}>
            <option value="ur-PK">{t("nav_voice") === "Voice" ? "Urdu" : "اردو"}</option>
            <option value="en-PK">English</option>
          </select>
        </label>

        <button
          className={`mic-button ${recording ? "recording" : ""}`}
          onClick={recording ? stopCapture : startCapture}
          aria-label={recording ? t("stopRecording") : t("startRecording")}
          disabled={busy}
        >
          {recording ? <Square size={26} fill="currentColor" /> : <Mic2 size={32} />}
        </button>

        <p className="capture-status" role="status">
          {recording ? `${t("listening")} ${timeLabel}` : busy ? t("processing") : t("micPrompt")}
        </p>

        {recording && (
          <div className="recording-banner">
            <span className="recording-dot" /> {t("recordingLabel")} <span dir="ltr">{timeLabel}</span>
          </div>
        )}

        {(recording || transcript || manual) && (
          <label className="transcript-label">
            {t("yourWords")} {recording && <span>{t("liveText")}</span>}
            <textarea
              value={transcript}
              onChange={(e) => setTranscript(e.target.value)}
              placeholder={t("wordsPlaceholder")}
              rows={5}
            />
          </label>
        )}

        {error && <p className="error-text" role="alert">{error}</p>}

        {!recording && (manual || transcript) && !command && (
          <div className="capture-actions">
            <button className="button secondary" onClick={() => setManual(true)}>
              <Type size={18} /> {t("typeText")}
            </button>
            <button
              className="button primary"
              onClick={() => void submitText(transcript)}
              disabled={busy || !transcript.trim()}
            >
              {busy ? t("submitting") : t("submitReview")}
            </button>
          </div>
        )}
      </section>

      <p className="capture-note">{t("voiceNote")}</p>

      {command && (
        <CommandReviewPanel
          initialCommand={command}
          onClose={() => { setCommand(null); setTranscript(""); }}
        />
      )}
    </section>
  );
}
