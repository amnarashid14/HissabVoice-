export const API_BASE =
  process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://localhost:8000/api/v1";

export type User = { id: string; full_name: string; email: string | null; phone: string | null };
export type Business = {
  id: string;
  name: string;
  timezone: string | null;
  default_currency: string | null;
  report_week_start?: "monday" | "saturday";
};
export type Membership = { business: Business; role: "owner" | "manager" | "staff" };
export type Product = {
  id: string;
  name: string;
  name_ur: string;
  name_en: string;
  category: string | null;
  unit_code: string;
  current_stock: string;
  low_stock_threshold: string | null;
  selling_price: string | null;
  purchase_price: string | null;
  is_active: boolean;
  archived_at: string | null;
  lifecycle_state?: "active" | "archived" | "removed";
  recovery_deadline?: string | null;
  aliases?: Array<{ id: string; alias: string }>;
};
export type Role = Membership["role"];
export type InventorySummary = {
  total_products: number;
  active_products: number;
  inactive_products: number;
  low_stock_count: number;
  out_of_stock_count: number;
  totals_by_unit: Array<{ unit_code: string; product_count: number; total_stock: string }>;
};
export type RestockSuggestion = {
  suggestion_id: string;
  product_id: string;
  product_name_ur: string;
  product_name_en: string;
  unit_code: string;
  current_stock: string;
  low_stock_threshold: string | null;
  units_sold_last_28_days: string;
  average_daily_sales: string;
  target_stock: string;
  suggested_quantity: string;
  estimated_days_of_stock: string | null;
  confidence: "low" | "standard";
  basis: string[];
};
export type WeeklyReport = {
  id: string;
  period_start: string;
  period_end: string;
  week_start: string;
  timezone: string;
  prepared_at: string;
  report: Partial<Report>;
  restock: Record<string, unknown>;
  explanation_ur: string | null;
};
export type Sale = {
  id: string;
  product_id: string;
  product_name_ur: string;
  product_name_en: string;
  quantity: string;
  unit_code: string;
  unit_price: string;
  total_amount: string;
  currency: string;
  created_at: string;
};
export type Command = {
  id: string;
  status: string;
  intent: string | null;
  transcript: string | null;
  clarification_message: string | null;
  parsed_payload: Record<string, unknown> | null;
};
export type Page<T> = { items: T[]; total: number; page: number; page_size: number };
export type Report = {
  period_type: string;
  period_start: string;
  period_end: string;
  timezone: string;
  currency: string;
  units_sold_by_unit: Record<string, string>;
  total_revenue: string;
  daily_totals: Array<{ date: string; units_by_unit: Record<string, string>; revenue: string }>;
  products: Array<{
    product_id: string;
    name_ur: string;
    name_en: string;
    unit_code: string;
    units_sold: string;
    revenue: string;
    previous_units_sold: string;
    previous_revenue: string;
    current_stock: string;
    restock_count: number;
    stockout_count: number;
    sellable_availability_days: string | null;
    sales_per_sellable_day: string | null;
    performance_label: "fast" | "slow" | "insufficient_data";
    days_to_sell_current_stock: string | null;
    gross_profit: string | null;
    inventory_return: string | null;
    cost_data_complete: boolean;
  }>;
};

export class ApiError extends Error {
  status: number;
  code?: string;
  constructor(message: string, status: number, code?: string) {
    super(message);
    this.status = status;
    this.code = code;
  }
}

export async function api<T>(path: string, options: RequestInit = {}): Promise<T> {
  const token = typeof window !== "undefined" ? sessionStorage.getItem("hv_access") : null;
  const businessId = typeof window !== "undefined" ? sessionStorage.getItem("hv_business") : null;
  const headers = new Headers(options.headers);
  if (typeof window !== "undefined") {
    const selectedLanguage = localStorage.getItem("hv_lang");
    if (selectedLanguage === "ur" || selectedLanguage === "en" || selectedLanguage === "ro") {
      headers.set("X-Response-Language", selectedLanguage);
    }
  }
  if (!(options.body instanceof FormData) && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }
  if (token) headers.set("Authorization", `Bearer ${token}`);
  if (businessId) headers.set("X-Business-Id", businessId);
  let response: Response;
  try {
    response = await fetch(`${API_BASE}${path}`, { ...options, headers, cache: "no-store" });
  } catch {
    throw new ApiError("انٹرنیٹ کنکشن دستیاب نہیں۔ دوبارہ کوشش کریں۔", 0);
  }
  if (!response.ok) {
    const body = await response.json().catch(() => null);
    const detail = body?.error?.message ?? body?.detail;
    throw new ApiError(
      typeof detail === "string" ? detail : "درخواست مکمل نہیں ہو سکی۔ دوبارہ کوشش کریں۔",
      response.status,
      body?.error?.code,
    );
  }
  if (response.status === 204) return undefined as T;
  return (await response.json()) as T;
}

/** Authenticated binary download (PDF/CSV export, speech audio). */
export async function apiBlob(path: string, options: RequestInit = {}): Promise<Blob> {
  const token = typeof window !== "undefined" ? sessionStorage.getItem("hv_access") : null;
  const businessId = typeof window !== "undefined" ? sessionStorage.getItem("hv_business") : null;
  const headers = new Headers(options.headers);
  if (typeof window !== "undefined") {
    const selectedLanguage = localStorage.getItem("hv_lang");
    if (selectedLanguage === "ur" || selectedLanguage === "en" || selectedLanguage === "ro") {
      headers.set("X-Response-Language", selectedLanguage);
    }
  }
  if (options.body && !(options.body instanceof FormData) && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }
  if (token) headers.set("Authorization", `Bearer ${token}`);
  if (businessId) headers.set("X-Business-Id", businessId);
  let response: Response;
  try {
    response = await fetch(`${API_BASE}${path}`, { ...options, headers, cache: "no-store" });
  } catch {
    throw new ApiError("انٹرنیٹ کنکشن دستیاب نہیں۔ دوبارہ کوشش کریں۔", 0);
  }
  if (!response.ok) {
    const body = await response.json().catch(() => null);
    throw new ApiError(body?.error?.message ?? "فائل نہیں مل سکی۔", response.status, body?.error?.code);
  }
  return response.blob();
}

export function downloadBlob(blob: Blob, filename: string): void {
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = filename;
  document.body.appendChild(link);
  link.click();
  link.remove();
  window.setTimeout(() => URL.revokeObjectURL(url), 1000);
}

let currentAudio: HTMLAudioElement | null = null;

function speakInBrowser(text: string): Promise<void> {
  if (typeof window === "undefined" || !window.speechSynthesis) {
    return Promise.reject(new Error("اس براؤزر میں آواز چلانے کی سہولت دستیاب نہیں۔"));
  }
  window.speechSynthesis.cancel();
  const utterance = new SpeechSynthesisUtterance(text);
  utterance.lang = /[\u0600-\u06ff]/.test(text) ? "ur-PK" : "en-PK";
  const voices = window.speechSynthesis.getVoices();
  const preferred = voices.find((voice) => voice.lang.toLowerCase().startsWith("ur"));
  if (preferred) utterance.voice = preferred;
  return new Promise((resolve, reject) => {
    utterance.onend = () => resolve();
    utterance.onerror = () => reject(new Error("جواب کی آواز نہیں چل سکی۔"));
    window.speechSynthesis.speak(utterance);
  });
}

/** Play the Urdu reply of a command (or any text) through the backend TTS. */
export async function speak(
  source: { commandId: string; text?: string } | { text: string },
): Promise<void> {
  try {
    const blob =
      "commandId" in source
        ? await apiBlob(`/commands/${source.commandId}/speech`)
        : await apiBlob("/voice/speech", { method: "POST", body: JSON.stringify({ text: source.text }) });
    currentAudio?.pause();
    const url = URL.createObjectURL(blob);
    currentAudio = new Audio(url);
    currentAudio.onended = () => URL.revokeObjectURL(url);
    currentAudio.onerror = () => URL.revokeObjectURL(url);
    await currentAudio.play();
  } catch (cause) {
    const text = source.text ?? "";
    if (!text) throw cause;
    try {
      await speakInBrowser(text);
    } catch {
      throw cause;
    }
  }
}

export function idempotencyKey(): string {
  return crypto.randomUUID();
}

export function money(amount: string | number, currency = "PKR"): string {
  const formatted = new Intl.NumberFormat("en-PK", { maximumFractionDigits: 2 }).format(
    Number(amount),
  );
  return `${currency === "PKR" ? "Rs" : currency} ${formatted}`;
}

export function localDateTime(value: string, timezone = "Asia/Karachi"): string {
  return new Intl.DateTimeFormat("en-PK", {
    dateStyle: "medium",
    timeStyle: "short",
    timeZone: timezone,
  }).format(new Date(value));
}

export function commandReview(command: Command) {
  const payload = command.parsed_payload ?? {};
  const parsed = (payload.parsed ?? {}) as Record<string, unknown>;
  const review = (payload.review ?? {}) as Record<string, unknown>;
  return { payload, parsed, review };
}

export function agentInfo(command: Command) {
  const agent = ((command.parsed_payload ?? {}).agent ?? {}) as {
    route?: string;
    tool?: string;
    reply_ur?: string;
    explanation_ur?: string | null;
  };
  return agent;
}

export const UNIT_UR: Record<string, string> = {
  piece: "پیس",
  packet: "پیکٹ",
  box: "ڈبہ",
  kg: "کلو",
  gram: "گرام",
  litre: "لیٹر",
  ml: "ملی لیٹر",
  dozen: "درجن",
};
export const UNIT_CODES = Object.keys(UNIT_UR);

export function unitUrdu(unit: string | null | undefined): string {
  return unit ? UNIT_UR[unit] ?? unit : "";
}

export const REASON_UR: Record<string, string> = {
  entry_mistake: "غلط اندراج",
  household_use: "گھر کے استعمال کے لیے",
  spoiled: "خراب مال",
  expired: "میعاد ختم",
  count_correction: "گنتی کی درستگی",
  other: "دیگر",
  restock: "نیا مال آیا",
  sale: "فروخت",
  opening_balance: "ابتدائی اسٹاک",
};

export function reasonUrdu(reason: string | null | undefined): string {
  return reason ? REASON_UR[reason] ?? reason : "";
}

export function qty(value: string | number | null | undefined): string {
  if (value === null || value === undefined || value === "") return "—";
  const number = Number(value);
  if (Number.isNaN(number)) return String(value);
  return new Intl.NumberFormat("en-PK", { maximumFractionDigits: 3 }).format(number);
}

export function stockStatus(product: Product): { label: string; tone: "ok" | "low" | "out" | "archived" } {
  if (product.lifecycle_state === "removed") return { label: "فہرست سے ہٹا دیا گیا", tone: "archived" };
  if (!product.is_active) return { label: "آرکائیو", tone: "archived" };
  const stock = Number(product.current_stock);
  if (stock <= 0) return { label: "ختم", tone: "out" };
  if (product.low_stock_threshold !== null && stock <= Number(product.low_stock_threshold)) {
    return { label: "کم اسٹاک", tone: "low" };
  }
  return { label: "دستیاب", tone: "ok" };
}

export function errorText(cause: unknown, fallback: string): string {
  return cause instanceof Error && cause.message ? cause.message : fallback;
}
