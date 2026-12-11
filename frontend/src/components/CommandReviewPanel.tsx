"use client";

import { FormEvent, ReactNode, useEffect, useRef, useMemo, useState } from "react";
import { Check, Mic2, RefreshCw, Save, Send, Square, Volume2, X } from "lucide-react";
import {
  agentInfo,
  api,
  Command,
  commandReview,
  errorText,
  idempotencyKey,
  localDateTime,
  money,
  qty,
  reasonUrdu,
  speak,
  unitUrdu,
} from "@/lib/api";
import { useLang } from "@/lib/lang-context";

type Candidate = { id: string; name: string; unit_code?: string };
type SaleCandidate = { id: string; quantity: string; unit_code: string; total_amount: string; created_at: string };

const READ_TOOLS = new Set([
  "check_product_stock",
  "list_low_stock_products",
  "list_products",
  "get_inventory_summary",
  "get_sales_report",
  "get_restock_suggestions",
]);

export function CommandReviewPanel({
  initialCommand,
  onClose,
  onSaved,
}: {
  initialCommand: Command;
  onClose: () => void;
  onSaved?: (command: Command) => void;
}) {
  const { lang } = useLang();
  const [command, setCommand] = useState(initialCommand);
  const [transcript, setTranscript] = useState(initialCommand.transcript ?? "");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const { parsed, review, payload } = useMemo(() => commandReview(command), [command]);
  const agent = agentInfo(command);
  const pending = (payload.pending_confirmation ?? {}) as Record<string, unknown>;
  const sale = (review.sale ?? {}) as Record<string, unknown>;
  const productCandidates = (payload.candidates ?? []) as Candidate[];
  const saleCandidates = (payload.sale_candidates ?? []) as SaleCandidate[];
  const isDirty = transcript !== (command.transcript ?? "");
  // Manual forms (sale, stock, product, correction, restock) have no spoken text to edit.
  const isSpoken = !String(payload.source ?? "").match(/^(manual_|restock_)/);
  const isAnswer = command.status === "executed" && READ_TOOLS.has(agent.tool ?? "");
  const isSaved = command.status === "executed" && !isAnswer;

  async function run(action: () => Promise<Command>, fallback: string) {
    setBusy(true);
    setError("");
    try {
      const updated = await action();
      setCommand(updated);
      setTranscript(updated.transcript ?? "");
      return updated;
    } catch (cause) {
      setError(errorText(cause, fallback));
      return null;
    } finally {
      setBusy(false);
    }
  }

  const confirmCreate = (confirmed: boolean) =>
    run(
      () => api<Command>(`/commands/${command.id}/confirm`, { method: "POST", body: JSON.stringify({ confirmed }) }),
      "اندراج کی تصدیق نہیں ہو سکی۔",
    ).then((updated) => {
      if (updated && !confirmed) onClose();
    });

  const refreshPreview = (event: FormEvent) => {
    event.preventDefault();
    void run(
      () => api<Command>(`/commands/${command.id}/review`, { method: "PUT", body: JSON.stringify({ transcript }) }),
      "جائزہ تازہ نہیں ہو سکا۔",
    );
  };

  const clarify = (text: string) =>
    run(
      () => api<Command>(`/commands/${command.id}/clarify`, { method: "POST", body: JSON.stringify({ answer: text }) }),
      "جواب نہیں بھیجا جا سکا۔",
    );

  const select = (candidateId: string) =>
    run(
      () => api<Command>(`/commands/${command.id}/select`, { method: "POST", body: JSON.stringify({ candidate_id: candidateId }) }),
      "انتخاب محفوظ نہیں ہو سکا۔",
    );

  async function save() {
    const key = sessionStorage.getItem(`hv_save_${command.id}`) ?? idempotencyKey();
    sessionStorage.setItem(`hv_save_${command.id}`, key);
    const updated = await run(
      () => api<Command>(`/commands/${command.id}/save`, { method: "POST", headers: { "Idempotency-Key": key } }),
      "اندراج محفوظ نہیں ہو سکا۔",
    );
    if (updated) {
      sessionStorage.removeItem(`hv_save_${command.id}`);
      onSaved?.(updated);
    }
  }

  async function cancel() {
    if (["awaiting_review", "awaiting_confirmation", "needs_clarification"].includes(command.status)) {
      await api(`/commands/${command.id}/cancel`, { method: "POST" }).catch(() => undefined);
    }
    onClose();
  }

  async function listen() {
    try {
      await speak({
        commandId: command.id,
        text: agent.reply_ur ?? command.clarification_message ?? "",
      });
    } catch (cause) {
      setError(errorText(cause, "آواز نہیں چل سکی۔"));
    }
  }

  const reply = agent.reply_ur;
  const heading = isSaved
    ? "اندراج محفوظ ہو گیا"
    : isAnswer
      ? "آپ کا جواب"
      : command.status === "awaiting_confirmation"
        ? "نیا پروڈکٹ بنائیں؟"
        : command.status === "needs_clarification"
          ? "تھوڑی وضاحت درکار ہے"
          : command.status === "failed"
            ? "کام مکمل نہیں ہو سکا"
            : "محفوظ کرنے سے پہلے جائزہ";

  return (
    <div className="review-overlay" role="dialog" aria-modal="true" aria-labelledby="review-title">
      <section className="review-sheet card">
        <div className="sheet-heading">
          <div>
            <h2 id="review-title">{heading}</h2>
            {!isSaved && !isAnswer && <span className="subtle">{actionUrdu(command.intent)}</span>}
          </div>
          <button className="icon-button" onClick={isSaved || isAnswer ? onClose : cancel} aria-label="بند کریں">
            <X />
          </button>
        </div>

        {reply && command.status !== "needs_clarification" && (
          <div className="agent-reply">
            <p>{reply}</p>
            <button className="quiet-button" onClick={listen} aria-label="جواب سنیں">
              <Volume2 size={18} /> سنیں
            </button>
          </div>
        )}
        {agent.explanation_ur && agent.explanation_ur !== reply && <p className="explanation">{agent.explanation_ur}</p>}

        {isSaved && (
          <>
            <p className="success-text">آپ کا ریکارڈ محفوظ ہے۔</p>
            <button className="button primary" onClick={onClose}><Check size={19} /> ٹھیک ہے</button>
          </>
        )}

        {isAnswer && <AnswerDetails command={command} onClose={onClose} />}

        {command.status === "awaiting_confirmation" && (
          <>
            <p>یہ نام موجودہ فہرست میں نہیں ملا۔ نیا پروڈکٹ بنانے سے پہلے تفصیل دیکھیں:</p>
            <div className="review-grid">
              <ReviewLine label="اردو نام" value={String(pending.name_ur ?? pending.product_name ?? "—")} />
              <ReviewLine label="English name" value={String(pending.name_en ?? pending.product_name ?? "—")} />
              <ReviewLine label="ابتدائی اسٹاک" value={`${qty(String(pending.initial_stock ?? 0))} ${unitUrdu(String(pending.unit_code ?? ""))}`} />
              <ReviewLine label="فروخت کی قیمت" value={money(String(pending.selling_price ?? 0))} />
            </div>
            <div className="review-actions">
              <button className="button secondary" onClick={() => confirmCreate(false)} disabled={busy}>منسوخ</button>
              <button className="button primary" onClick={() => confirmCreate(true)} disabled={busy}>{busy ? "انتظار کریں…" : "تفصیل درست ہے"}</button>
            </div>
          </>
        )}

        {command.status === "needs_clarification" && (
          <>
            {command.clarification_message && (
              <div className="attention-box clarification">
                <p>{saleCandidates.length || productCandidates.length ? command.clarification_message.split("\n")[0].split(/\s(?=Which|1\))/)[0] : command.clarification_message}</p>
                <button className="quiet-button" onClick={listen} aria-label="سوال سنیں"><Volume2 size={18} /> سنیں</button>
              </div>
            )}
            {saleCandidates.length > 0 && (
              <div className="choice-list" role="group" aria-label="فروخت منتخب کریں">
                {saleCandidates.map((item, index) => (
                  <button key={item.id} className="choice-button" onClick={() => select(item.id)} disabled={busy}>
                    <strong>{index + 1}</strong>
                    <span>{qty(item.quantity)} {unitUrdu(item.unit_code)} · {money(item.total_amount)}</span>
                    <small dir="ltr">{localDateTime(item.created_at)}</small>
                  </button>
                ))}
              </div>
            )}
            {productCandidates.length > 0 && (
              <div className="choice-list" role="group" aria-label="پروڈکٹ منتخب کریں">
                {productCandidates.map((item) => (
                  <button key={item.id} className="choice-button" onClick={() => select(item.id)} disabled={busy}>
                    <strong>{item.name}</strong>
                    {item.unit_code && <span>{unitUrdu(item.unit_code)}</span>}
                  </button>
                ))}
              </div>
            )}
            {payload.awaiting === "other_classification" ? (
              <div className="review-actions">
                <button className="button secondary" onClick={() => clarify("non-sale")} disabled={busy}>فروخت نہیں</button>
                <button className="button primary" onClick={() => clarify("sale")} disabled={busy}>گاہک کو فروخت ہوا</button>
              </div>
            ) : (
              <VoiceClarification
                lang={lang === "en" ? "en-PK" : "ur-PK"}
                busy={busy}
                onSubmit={(text) => clarify(text)}
              />
            )}
          </>
        )}

        {command.status === "awaiting_review" && (
          <>
            {isSpoken && <form onSubmit={refreshPreview} className="form-stack">
              <label>آپ کی بات<textarea value={transcript} onChange={(event) => setTranscript(event.target.value)} rows={2} /></label>
              {isDirty && <button type="submit" className="button secondary" disabled={busy}><RefreshCw size={17} /> تبدیلی سے جائزہ تازہ کریں</button>}
            </form>}
            {review.action === "sale_correction" ? (
              <div className="review-grid">
                <ReviewLine label="پروڈکٹ" value={<BilingualName ur={review.product_name_ur} en={review.product_name_en} />} />
                <ReviewLine label="فروخت کا وقت" value={<span dir="ltr">{localDateTime(String(review.sale_created_at))}</span>} />
                <ReviewLine label="درج مقدار" value={`${qty(String(review.previous_quantity))} ${unitUrdu(String(review.unit_code))}`} />
                <ReviewLine label="درست مقدار" value={Number(review.corrected_quantity) === 0 ? "فروخت منسوخ" : `${qty(String(review.corrected_quantity))} ${unitUrdu(String(review.unit_code))}`} />
                <ReviewLine label="رقم" value={<span dir="ltr">{money(String(review.previous_total))} → {money(String(review.corrected_total))}</span>} />
                <ReviewLine label="اسٹاک" value={<span dir="ltr">{qty(String(review.stock_before))} → {qty(String(review.stock_after))}</span>} />
              </div>
            ) : (
              <div className="review-grid">
                <ReviewLine label="پروڈکٹ" value={<BilingualName ur={review.product_name_ur ?? parsed.name_ur ?? parsed.product_name} en={review.product_name_en ?? parsed.name_en} />} />
                {parsed.quantity !== undefined && parsed.quantity !== null && <ReviewLine label="مقدار" value={`${qty(String(parsed.quantity))} ${unitUrdu(String(parsed.unit ?? review.unit_code ?? ""))}`} />}
                {parsed.unit_cost !== undefined && parsed.unit_cost !== null && (
                  review.unit_cost_changed ? (
                    <>
                      <ReviewLine
                        label="پرانا فی اکائی خرچ"
                        value={review.unit_cost_before ? money(String(review.unit_cost_before)) : "پہلے محفوظ نہیں تھا"}
                      />
                      <ReviewLine label="نیا فی اکائی خرچ" value={money(String(review.unit_cost_after ?? parsed.unit_cost))} />
                    </>
                  ) : (
                    <ReviewLine label="فی اکائی لاگت" value={money(String(parsed.unit_cost))} />
                  )
                )}
                {parsed.selling_price !== undefined && parsed.selling_price !== null && <ReviewLine label="فروخت کی قیمت" value={money(String(parsed.selling_price))} />}
                {Boolean(parsed.reason_code) && <ReviewLine label="وجہ" value={reasonUrdu(String(parsed.reason_code))} />}
                {Boolean(parsed.reason_note) && <ReviewLine label="نوٹ" value={String(parsed.reason_note)} />}
                {review.stock_before !== undefined && <ReviewLine label="موجودہ اسٹاک" value={`${qty(String(review.stock_before))} ${unitUrdu(String(review.unit_code ?? ""))}`} />}
                {review.stock_after !== undefined && <ReviewLine label="محفوظ ہونے کے بعد" value={`${qty(String(review.stock_after))} ${unitUrdu(String(review.unit_code ?? ""))}`} />}
                {sale.total_amount !== undefined && <ReviewLine label="فروخت کی رقم" value={money(String(sale.total_amount), String(sale.currency ?? "PKR"))} />}
                {Array.isArray(review.affected_sales) && review.affected_sales.length > 0 && <ReviewLine label="متاثرہ فروخت" value={`${review.affected_sales.length} اندراج`} />}
                {Boolean(review.before) && <ReviewLine label="تبدیلی" value="پروڈکٹ کی تفصیل اپ ڈیٹ ہوگی" />}
              </div>
            )}
            <div className="review-actions sticky-actions">
              <button className="button secondary" onClick={cancel} disabled={busy}>منسوخ</button>
              <button className="button primary" onClick={save} disabled={busy || isDirty}><Save size={18} />{busy ? "محفوظ ہو رہا ہے…" : "محفوظ کریں"}</button>
            </div>
          </>
        )}

        {(command.status === "failed" || command.status === "cancelled") && (
          <p className="attention-box">{command.clarification_message ?? "کوئی تبدیلی محفوظ نہیں ہوئی۔"}</p>
        )}

        {error && <p className="error-text" role="alert">{error}</p>}
      </section>
    </div>
  );
}

function AnswerDetails({ command, onClose }: { command: Command; onClose: () => void }) {
  const result = ((command.parsed_payload ?? {}).execution_result ?? {}) as Record<string, unknown>;
  const items = (result.items ?? result.products ?? result.suggestions) as Array<Record<string, unknown>> | undefined;
  return (
    <>
      {Array.isArray(items) && items.length > 0 && (
        <ul className="answer-list">
          {items.slice(0, 8).map((item, index) => (
            <li key={String(item.product_id ?? item.id ?? index)}>
              <span>{String(item.name_ur ?? item.product_name_ur ?? item.name ?? "")}</span>
              <strong dir="ltr">
                {qty(String(item.current_stock ?? item.suggested_quantity ?? item.units_sold ?? ""))} {unitUrdu(String(item.unit_code ?? ""))}
              </strong>
            </li>
          ))}
        </ul>
      )}
      <button className="button primary" onClick={onClose}><Check size={19} /> ٹھیک ہے</button>
    </>
  );
}

function BilingualName({ ur, en }: { ur: unknown; en: unknown }) {
  return (
    <>
      <span>{String(ur ?? "—")}</span>
      {Boolean(en) && <small dir="ltr">{String(en)}</small>}
    </>
  );
}

function ReviewLine({ label, value }: { label: string; value: ReactNode }) {
  return <div className="review-row"><span>{label}</span><strong>{value}</strong></div>;
}

function actionUrdu(intent: string | null) {
  const actions: Record<string, string> = {
    add_product: "پروڈکٹ درج ہوگا",
    add_stock: "اسٹاک میں اضافہ",
    remove_stock: "اسٹاک میں کمی",
    set_stock: "اسٹاک کی درستگی",
    record_sale: "فروخت درج ہوگی",
    correct_sale: "فروخت کی درستگی",
    update_product: "پروڈکٹ کی تفصیل بدلے گی",
  };
  return intent ? actions[intent] ?? "اندراج" : "اندراج";
}

// ---------------------------------------------------------------------------
// Voice-driven clarification — speaks the question aloud, listens for the
// spoken answer, shows it in a textarea, submits on button press.
// ---------------------------------------------------------------------------

type SpeechResult = { isFinal: boolean; 0: { transcript: string } };
type SpeechEvent = { resultIndex: number; results: ArrayLike<SpeechResult> };
type SpeechInstance = {
  continuous: boolean; interimResults: boolean; lang: string;
  onresult: ((e: SpeechEvent) => void) | null;
  onerror: ((e: { error: string }) => void) | null;
  onend: (() => void) | null;
  start: () => void; stop: () => void;
};
type SpeechCtor = new () => SpeechInstance;
declare global { interface Window { SpeechRecognition?: SpeechCtor; webkitSpeechRecognition?: SpeechCtor } }

function VoiceClarification({
  lang,
  busy,
  onSubmit,
}: {
  lang: string;
  busy: boolean;
  onSubmit: (text: string) => void;
}) {
  const [listening, setListening] = useState(false);
  const [answer, setAnswer] = useState("");
  const [speechError, setSpeechError] = useState("");
  const [transcribing, setTranscribing] = useState(false);
  const confirmedRef = useRef("");
  const recognitionRef = useRef<SpeechInstance | null>(null);
  const recorderRef = useRef<MediaRecorder | null>(null);
  const streamRef = useRef<MediaStream | null>(null);

  // Clean up on unmount
  useEffect(() => () => {
    recognitionRef.current?.stop();
    recorderRef.current?.stop();
    streamRef.current?.getTracks().forEach((track) => track.stop());
  }, []);

  async function startRecorderFallback() {
    if (!navigator.mediaDevices?.getUserMedia || !window.MediaRecorder) {
      setSpeechError("اس براؤزر میں مائیکروفون ریکارڈنگ دستیاب نہیں۔ جواب لکھ دیں۔");
      setListening(false);
      return;
    }
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      streamRef.current = stream;
      const recorder = new MediaRecorder(stream);
      const chunks: Blob[] = [];
      recorder.ondataavailable = (event) => { if (event.data.size) chunks.push(event.data); };
      recorder.onstop = () => {
        stream.getTracks().forEach((track) => track.stop());
        streamRef.current = null;
        recorderRef.current = null;
        const blob = new Blob(chunks, { type: recorder.mimeType || "audio/webm" });
        if (!blob.size) {
          setSpeechError("آواز ریکارڈ نہیں ہوئی۔ دوبارہ کوشش کریں یا جواب لکھ دیں۔");
          return;
        }
        const form = new FormData();
        form.set("audio", new File([blob], "answer.webm", { type: blob.type || "audio/webm" }));
        form.set("language_hint", lang === "en" ? "en" : "ur");
        setTranscribing(true);
        void api<{ transcript: string }>("/voice/transcribe", { method: "POST", body: form })
          .then((result) => {
            if (!result.transcript.trim()) throw new Error("آواز سمجھ نہیں آئی۔ دوبارہ بولیں۔");
            setAnswer(result.transcript);
            setSpeechError("");
          })
          .catch((cause) => setSpeechError(errorText(cause, "آواز کا متن نہیں بن سکا۔")))
          .finally(() => setTranscribing(false));
      };
      recorderRef.current = recorder;
      recorder.start();
      setSpeechError("اس براؤزر میں براہِ راست متن دستیاب نہیں؛ ریکارڈنگ روکنے پر جواب لکھا جائے گا۔");
      setListening(true);
    } catch {
      setSpeechError("مائیک کی اجازت نہیں ملی۔ براؤزر کی اجازت چیک کریں یا جواب لکھ دیں۔");
      setListening(false);
    }
  }

  function startListening() {
    const Recognition = window.SpeechRecognition ?? window.webkitSpeechRecognition;
    if (!Recognition) { void startRecorderFallback(); return; }
    confirmedRef.current = "";
    setAnswer("");
    setSpeechError("");
    const instance = new Recognition();
    instance.continuous = true;
    instance.interimResults = true;
    instance.lang = lang;
    instance.onresult = (event) => {
      let interim = "";
      for (let i = event.resultIndex; i < event.results.length; i++) {
        const r = event.results[i];
        if (r.isFinal) {
          confirmedRef.current = `${confirmedRef.current} ${r[0].transcript}`.trim();
        } else {
          interim += r[0].transcript;
        }
      }
      const next = interim ? `${confirmedRef.current} ${interim}`.trim() : confirmedRef.current;
      setAnswer(next);
    };
    instance.onerror = (event) => {
      const messages: Record<string, string> = {
        "not-allowed": "مائیک کی اجازت نہیں ملی۔ براؤزر کی اجازت چیک کریں۔",
        "service-not-allowed": "اس براؤزر میں آواز کی شناخت کی سروس دستیاب نہیں۔",
        "audio-capture": "مائیکروفون دستیاب نہیں یا کسی اور ایپ میں استعمال ہو رہا ہے۔",
        network: "آواز کی شناخت کے لیے انٹرنیٹ کنکشن درکار ہے۔",
        "language-not-supported": "اس براؤزر میں اردو آواز کی شناخت دستیاب نہیں۔",
        "no-speech": "آواز موصول نہیں ہوئی۔ دوبارہ بول کر کوشش کریں۔",
      };
      setSpeechError(messages[event.error] ?? `آواز کی شناخت میں مسئلہ آیا (${event.error})۔`);
      setListening(false);
      recognitionRef.current = null;
      void startRecorderFallback();
    };
    instance.onend = () => { setListening(false); };
    recognitionRef.current = instance;
    try { instance.start(); setListening(true); } catch { void startRecorderFallback(); }
  }

  function stopListening() {
    recognitionRef.current?.stop();
    recognitionRef.current = null;
    if (recorderRef.current?.state === "recording") recorderRef.current.stop();
    setListening(false);
  }

  function handleSubmit(event: FormEvent) {
    event.preventDefault();
    const text = answer.trim();
    if (!text) return;
    if (listening) stopListening();
    onSubmit(text);
  }

  const hasMic = typeof window !== "undefined"
    && !!navigator.mediaDevices?.getUserMedia
    && !!window.MediaRecorder;

  return (
    <form className="form-stack" onSubmit={handleSubmit}>
      <label>
        آپ کا جواب
        <textarea
          value={answer}
          onChange={(e) => setAnswer(e.target.value)}
          placeholder={hasMic ? "مائیک دبائیں اور بولیں، یا یہاں لکھیں" : "یہاں اپنا جواب لکھیں"}
          rows={3}
        />
      </label>
      {speechError && <p className="error-text" role="alert">{speechError}</p>}
      <div className="review-actions">
        {hasMic && (
          <button
            type="button"
            className={`button secondary mic-clarify ${listening ? "recording" : ""}`}
            onClick={listening ? stopListening : startListening}
            disabled={busy || transcribing}
            aria-label={listening ? "سننا بند کریں" : "بول کر جواب دیں"}
          >
            {listening ? <><Square size={16} fill="currentColor" /> سننا بند کریں</> : <><Mic2 size={16} /> بول کر جواب دیں</>}
          </button>
        )}
        <button
          className="button primary"
          type="submit"
          disabled={busy || transcribing || !answer.trim()}
        >
          {transcribing ? "آواز لکھی جا رہی ہے…" : <><Send size={17} /> {busy ? "بھیجا جا رہا ہے…" : "جواب بھیجیں"}</>}
        </button>
      </div>
      {listening && (
        <p className="capture-status" role="status" style={{ marginTop: "0.25rem" }}>
          <span className="recording-dot" style={{ display: "inline-block", marginLeft: "0.4rem" }} />
          سن رہا ہے…
        </p>
      )}
    </form>
  );
}
