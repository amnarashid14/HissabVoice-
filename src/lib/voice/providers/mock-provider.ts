import { normalizeUnit, type CanonicalUnit } from "../../units";
import {
  extractNumbersFromText,
  normalizeDigits,
  type ExtractedNumberMatch,
} from "../number-parser";
import type {
  AudioCommandOutput,
  ExtractedVoiceAction,
  ParsedTranscriptOutput,
  ProductHint,
  VoiceActionType,
} from "../types";
import type { VoiceProvider } from "./types";

const ADD_KEYWORDS = [
  "khareeda",
  "kharida",
  "khareede",
  "kharide",
  "khareedi",
  "kharidi",
  "liya",
  "liye",
  "li",
  "aya",
  "aaya",
  "aayi",
  "aaye",
  "stock add",
  "add stock",
  "added",
  "bought",
  "buy",
  "purchase",
  "purchased",
  "restock",
  "stock",
  "خریدا",
  "خریدے",
  "خریدی",
  "لیا",
  "آیا",
  "آئے",
  "اسٹاک شامل",
];

const SALE_KEYWORDS = [
  "becha",
  "bechay",
  "beche",
  "bechi",
  "bik gaya",
  "bik gayi",
  "bik gaye",
  "bika",
  "biki",
  "bike",
  "farokht",
  "sale",
  "sold",
  "sell",
  "بیچا",
  "بیچے",
  "بیچی",
  "بک گیا",
  "بک گئی",
  "بک گئے",
  "فروخت",
];

const CHECK_KEYWORDS = [
  "kitna",
  "kitni",
  "kitne",
  "baqi",
  "baki",
  "bacha",
  "bache",
  "bachi",
  "check",
  "how much",
  "how many",
  "stock hai",
  "available",
  "کتنا",
  "کتنی",
  "کتنے",
  "باقی",
  "بچا",
  "چیک",
];

const THRESHOLD_KEYWORDS = [
  "threshold",
  "low stock",
  "alert",
  "minimum",
  "min stock",
  "limit",
  "kam alert",
  "warning",
  "کم الرٹ",
  "حد",
];

const PRICE_MARKER_AFTER = [
  "rupay",
  "rupee",
  "rupees",
  "rs",
  "pkr",
  "ka",
  "ke",
  "ki",
  "mein",
  "me",
  "total",
  "روپے",
  "کا",
  "کے",
  "کی",
  "میں",
];

const PRICE_MARKER_BEFORE = ["rs", "pkr", "rupay", "rupees", "@", "for", "at", "فی", "روپے"];

const STOP_WORDS = new Set([
  "aaj",
  "aj",
  "kal",
  "abhi",
  "mere",
  "mera",
  "meri",
  "paas",
  "pas",
  "hai",
  "hain",
  "tha",
  "the",
  "ho",
  "gaya",
  "gayi",
  "gaye",
  "karo",
  "kardo",
  "kar",
  "do",
  "set",
  "check",
  "please",
  "the",
  "of",
  "for",
  "to",
  "ka",
  "ke",
  "ki",
  "ko",
  "se",
  "mein",
  "me",
  "pe",
  "par",
  "rupay",
  "rupee",
  "rupees",
  "rs",
  "pkr",
  "total",
  "stock",
  "alert",
  "low",
  "threshold",
  "limit",
  "minimum",
  "min",
  "today",
  "sold",
  "sell",
  "sale",
  "bought",
  "buy",
  "purchase",
  "purchased",
  "added",
  "add",
  "khareeda",
  "kharida",
  "khareede",
  "khareedi",
  "becha",
  "bechay",
  "beche",
  "bechi",
  "bik",
  "bika",
  "biki",
  "kitna",
  "kitni",
  "kitne",
  "baqi",
  "baki",
  "bacha",
  "bache",
  "bachi",
  "i",
  "we",
  "have",
  "left",
  "remaining",
  "آج",
  "میرے",
  "پاس",
  "ہے",
  "ہیں",
  "باقی",
  "کتنا",
  "کتنی",
  "کتنے",
  "خریدا",
  "خریدے",
  "خریدی",
  "بیچا",
  "بیچے",
  "بیچی",
  "بک",
  "گیا",
  "گئی",
  "گئے",
  "روپے",
  "کا",
  "کے",
  "کی",
  "کو",
  "سے",
  "میں",
  "سیٹ",
  "کریں",
  "کرو",
  "الرٹ",
  "کم",
  "اسٹاک",
]);

const UNIT_WORDS = [
  "kilograms",
  "kilogram",
  "kilos",
  "kilo",
  "kgs",
  "kg",
  "grams",
  "gram",
  "gms",
  "gm",
  "g",
  "litres",
  "litre",
  "liters",
  "liter",
  "ltrs",
  "ltr",
  "l",
  "millilitres",
  "millilitre",
  "milliliters",
  "milliliter",
  "ml",
  "dozens",
  "dozen",
  "doz",
  "darjan",
  "darzan",
  "darjen",
  "packets",
  "packet",
  "pkts",
  "pkt",
  "packs",
  "pack",
  "pckt",
  "bottles",
  "bottle",
  "botals",
  "botal",
  "botle",
  "pieces",
  "piece",
  "pcs",
  "pc",
  "danay",
  "dana",
  "daanay",
  "daana",
  "adad",
  "کلوگرام",
  "کلو",
  "گرام",
  "لیٹر",
  "لٹر",
  "ملی لیٹر",
  "درجن",
  "پیکٹ",
  "بوتلیں",
  "بوتل",
  "عدد",
  "دانے",
  "دانہ",
  "پیس",
];

function detectLanguage(text: string): "ur" | "roman-ur" | "en" | "mixed" {
  const hasUrduScript = /[\u0600-\u06FF]/.test(text);
  const hasLatin = /[a-zA-Z]/.test(text);
  if (hasUrduScript && hasLatin) return "mixed";
  if (hasUrduScript) return "ur";
  const lower = text.toLowerCase();
  const romanUrduSignals = [
    "aaj",
    "kilo",
    "khareed",
    "bech",
    "bik",
    "rupay",
    "kitna",
    "baqi",
    "paas",
    "karo",
    "darjan",
    "aata",
    "cheeni",
    "doodh",
    "anday",
  ];
  const hasRoman = romanUrduSignals.some((w) => lower.includes(w));
  if (hasRoman) {
    const englishSignals = ["bought", "sold", "check", "threshold", "low stock", "set"];
    const hasEn = englishSignals.some((w) => lower.includes(w));
    return hasEn ? "mixed" : "roman-ur";
  }
  return "en";
}

function isPriceOnlyClause(clause: string): boolean {
  const lower = clause.trim().toLowerCase();
  const hasActionVerb =
    containsKeyword(lower, ADD_KEYWORDS) ||
    containsKeyword(lower, SALE_KEYWORDS) ||
    containsKeyword(lower, CHECK_KEYWORDS) ||
    containsKeyword(lower, THRESHOLD_KEYWORDS);
  if (hasActionVerb) return false;

  const hasCurrencyMarker =
    PRICE_MARKER_AFTER.some((m) => lower.includes(m)) ||
    PRICE_MARKER_BEFORE.some((m) => lower.includes(m));
  if (!hasCurrencyMarker) return false;

  // Check if there's any unit word — if there's a unit like "kilo", it's an item clause
  const hasUnit = UNIT_WORDS.some((u) => {
    if (/[\u0600-\u06FF]/.test(u)) return lower.includes(u);
    const escaped = u.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
    return new RegExp(`(?:^|\\s)${escaped}(?:$|\\s|[.,!?])`, "i").test(lower);
  });
  return !hasUnit;
}

function splitClauses(transcript: string): string[] {
  const normalized = normalizeDigits(transcript.trim());
  if (!normalized) return [];
  const rawParts = normalized
    .split(/(?:\s*(?:(?<!\d),(?!\d)|[،;|\n]+)\s*|\s+(?:aur|phir|and|then|اور|پھر)\s+)/i)
    .map((part) => part.trim())
    .filter((part) => part.length > 0);

  const merged: string[] = [];
  for (const part of rawParts) {
    if (merged.length > 0 && isPriceOnlyClause(part)) {
      merged[merged.length - 1] = `${merged[merged.length - 1]} ${part}`;
    } else {
      merged.push(part);
    }
  }
  return merged;
}

function containsKeyword(clauseLower: string, keywords: string[]): boolean {
  return keywords.some((kw) => {
    if (/[\u0600-\u06FF]/.test(kw)) {
      return clauseLower.includes(kw);
    }
    const escaped = kw.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
    const regex = new RegExp(`(?:^|\\s|[.,!?])${escaped}(?:$|\\s|[.,!?])`, "i");
    return regex.test(clauseLower);
  });
}

function inferActionType(
  clauseLower: string,
  inheritedType: VoiceActionType | null
): VoiceActionType {
  if (containsKeyword(clauseLower, THRESHOLD_KEYWORDS)) {
    return "SET_LOW_STOCK_THRESHOLD";
  }
  if (containsKeyword(clauseLower, CHECK_KEYWORDS)) {
    return "CHECK_STOCK";
  }
  if (containsKeyword(clauseLower, ADD_KEYWORDS)) {
    return "ADD_STOCK";
  }
  if (containsKeyword(clauseLower, SALE_KEYWORDS)) {
    return "RECORD_SALE";
  }
  // Inherit action verb from previous clause in multi-item list if there's a quantity
  if (inheritedType === "ADD_STOCK" || inheritedType === "RECORD_SALE") {
    return inheritedType;
  }
  return "UNKNOWN_OR_AMBIGUOUS";
}

function findUnitNear(
  text: string,
  startAfterIndex: number
): { unit: CanonicalUnit; raw: string; index: number; endIndex: number } | null {
  const slice = text.slice(startAfterIndex, startAfterIndex + 25).toLowerCase();
  const sortedUnits = [...UNIT_WORDS].sort((a, b) => b.length - a.length);
  for (const word of sortedUnits) {
    const escaped = word.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
    const regex = /[\u0600-\u06FF]/.test(word)
      ? new RegExp(`^\\s*(${escaped})(?=\\s|$|[.,!?،])`)
      : new RegExp(`^\\s*(${escaped})(?=\\s|$|[.,!?])`, "i");
    const match = slice.match(regex);
    if (match && match[1]) {
      const normalized = normalizeUnit(match[1]);
      if (normalized) {
        const offset = match[0].indexOf(match[1]);
        const absStart = startAfterIndex + offset;
        return {
          unit: normalized,
          raw: match[1],
          index: absStart,
          endIndex: absStart + match[1].length,
        };
      }
    }
  }
  return null;
}

function isPriceNumber(
  clause: string,
  numMatch: ExtractedNumberMatch,
  hasUnitAfter: boolean
): boolean {
  if (hasUnitAfter) return false;
  const before = clause.slice(Math.max(0, numMatch.index - 16), numMatch.index).toLowerCase();
  const after = clause.slice(numMatch.endIndex, numMatch.endIndex + 22).toLowerCase();

  if (PRICE_MARKER_BEFORE.some((m) => before.trimEnd().endsWith(m))) {
    return true;
  }
  if (
    PRICE_MARKER_AFTER.some((m) => {
      const trimmed = after.trimStart();
      return (
        trimmed === m ||
        trimmed.startsWith(`${m} `) ||
        trimmed.startsWith(`${m},`) ||
        trimmed.startsWith(`${m}.`)
      );
    })
  ) {
    return true;
  }
  return false;
}

function extractProductPhrase(
  clause: string,
  consumedRanges: Array<[number, number]>,
  catalogHints: ProductHint[]
): string | null {
  // First check if any catalog product name or alias appears directly in the clause
  const clauseLower = clause.toLowerCase();
  let bestHintMatch: { name: string; len: number } | null = null;
  for (const hint of catalogHints) {
    const candidates = [hint.name, ...hint.aliases];
    for (const c of candidates) {
      const cLower = c.toLowerCase();
      if (cLower.length >= 2 && clauseLower.includes(cLower)) {
        if (!bestHintMatch || cLower.length > bestHintMatch.len) {
          bestHintMatch = { name: c, len: cLower.length };
        }
      }
    }
  }
  if (bestHintMatch) {
    return bestHintMatch.name;
  }

  // Otherwise strip consumed number/unit ranges and stop words
  let remaining = "";
  let cursor = 0;
  const sorted = [...consumedRanges].sort((a, b) => a[0] - b[0]);
  for (const [start, end] of sorted) {
    if (start > cursor) {
      remaining += " " + clause.slice(cursor, start);
    }
    cursor = Math.max(cursor, end);
  }
  if (cursor < clause.length) {
    remaining += " " + clause.slice(cursor);
  }

  const tokens = remaining
    .replace(/[.,!?؟،"'():]/g, " ")
    .split(/\s+/)
    .map((t) => t.trim())
    .filter(Boolean)
    .filter((t) => !STOP_WORDS.has(t.toLowerCase()))
    .filter((t) => !normalizeUnit(t));

  if (tokens.length === 0) return null;
  return tokens.join(" ");
}

function parseSingleClause(
  clause: string,
  inheritedType: VoiceActionType | null,
  catalogHints: ProductHint[]
): ExtractedVoiceAction {
  const normalizedClause = normalizeDigits(clause.trim());
  const lower = normalizedClause.toLowerCase();
  const type = inferActionType(lower, inheritedType);
  const numbers = extractNumbersFromText(normalizedClause);

  let quantity: number | null = null;
  let unit: CanonicalUnit | null = null;
  let moneyAmount: number | null = null;
  let isPerUnitPrice = false;
  const consumedRanges: Array<[number, number]> = [];

  for (const num of numbers) {
    const unitMatch = findUnitNear(normalizedClause, num.endIndex);
    const priceFlag = isPriceNumber(normalizedClause, num, unitMatch !== null);

    if (priceFlag) {
      moneyAmount = num.value;
      const afterSlice = normalizedClause.slice(num.endIndex, num.endIndex + 25).toLowerCase();
      if (
        afterSlice.includes("per ") ||
        afterSlice.includes("fi ") ||
        afterSlice.includes("فی ") ||
        normalizedClause.slice(Math.max(0, num.index - 8), num.index).includes("@")
      ) {
        isPerUnitPrice = true;
      }
      consumedRanges.push([num.index, num.endIndex]);
      continue;
    }

    if (unitMatch && quantity === null) {
      quantity = num.value;
      unit = unitMatch.unit;
      consumedRanges.push([num.index, unitMatch.endIndex]);
      continue;
    }

    if (quantity === null) {
      quantity = num.value;
      consumedRanges.push([num.index, num.endIndex]);
    } else if (moneyAmount === null && num.value >= 10) {
      moneyAmount = num.value;
      consumedRanges.push([num.index, num.endIndex]);
    }
  }

  const productName = extractProductPhrase(
    normalizedClause,
    consumedRanges,
    catalogHints
  );

  // Determine totalCost / totalRevenue / unitPrice
  let totalCost: number | null = null;
  let totalRevenue: number | null = null;
  let unitPrice: number | null = null;

  if (moneyAmount !== null) {
    if (isPerUnitPrice) {
      unitPrice = moneyAmount;
      if (quantity !== null && quantity > 0) {
        if (type === "ADD_STOCK") totalCost = Math.round(moneyAmount * quantity * 100) / 100;
        if (type === "RECORD_SALE") totalRevenue = Math.round(moneyAmount * quantity * 100) / 100;
      }
    } else if (type === "ADD_STOCK") {
      totalCost = moneyAmount;
      if (quantity !== null && quantity > 0) {
        unitPrice = Math.round((moneyAmount / quantity) * 100) / 100;
      }
    } else if (type === "RECORD_SALE") {
      totalRevenue = moneyAmount;
      if (quantity !== null && quantity > 0) {
        unitPrice = Math.round((moneyAmount / quantity) * 100) / 100;
      }
    }
  }

  // Validate completeness; if missing essential info, mark ambiguous
  let finalType: VoiceActionType = type;
  let clarificationReason: string | null = null;
  let confidence = 0.88;

  if (type === "UNKNOWN_OR_AMBIGUOUS") {
    clarificationReason =
      "Could not tell if this is a purchase, sale, or stock check.";
    confidence = 0.3;
  } else if (!productName) {
    finalType = "UNKNOWN_OR_AMBIGUOUS";
    clarificationReason = "Could not identify the product name.";
    confidence = 0.35;
  } else if (type !== "CHECK_STOCK" && (quantity === null || quantity <= 0)) {
    finalType = "UNKNOWN_OR_AMBIGUOUS";
    clarificationReason = `Quantity is missing for "${productName}".`;
    confidence = 0.45;
  }

  return {
    type: finalType,
    productName,
    quantity,
    unit,
    totalCost,
    unitPrice,
    totalRevenue,
    confidence,
    rawClause: normalizedClause,
    clarificationReason,
  };
}

export class MockProvider implements VoiceProvider {
  public readonly name = "mock" as const;
  public readonly demoMode = true;

  async processAudioCommand(
    audioBuffer: Buffer,
    _mimeType: string,
    productCatalogHints: ProductHint[],
    languageHint?: string
  ): Promise<{
    output: AudioCommandOutput;
    providerUsed: "mock";
    demoMode: boolean;
  }> {
    if (audioBuffer.byteLength === 0) {
      throw new Error("Audio buffer is empty");
    }

    const demoTranscript =
      languageHint === "ur"
        ? "آج 10 کلو آٹا خریدا 2000 روپے کا، 5 کلو چینی بک گئی"
        : "Aaj 10 kilo aata khareeda, 2000 rupay ka";

    const parsed = await this.parseTranscript(demoTranscript, productCatalogHints);

    return {
      output: {
        transcript: demoTranscript,
        detectedLanguage: parsed.parsed.detectedLanguage,
        actions: parsed.parsed.actions,
      },
      providerUsed: "mock",
      demoMode: true,
    };
  }

  async parseTranscript(
    transcript: string,
    productCatalogHints: ProductHint[]
  ): Promise<{
    parsed: ParsedTranscriptOutput;
    providerUsed: "mock";
    demoMode: boolean;
  }> {
    const clauses = splitClauses(transcript);
    const actions: ExtractedVoiceAction[] = [];

    let inheritedType: VoiceActionType | null = null;

    if (clauses.length === 0) {
      actions.push({
        type: "UNKNOWN_OR_AMBIGUOUS",
        productName: null,
        quantity: null,
        unit: null,
        totalCost: null,
        unitPrice: null,
        totalRevenue: null,
        confidence: 0,
        rawClause: transcript,
        clarificationReason: "Empty command.",
      });
    } else {
      for (const clause of clauses) {
        const parsedAction = parseSingleClause(
          clause,
          inheritedType,
          productCatalogHints
        );
        if (
          parsedAction.type === "ADD_STOCK" ||
          parsedAction.type === "RECORD_SALE"
        ) {
          inheritedType = parsedAction.type;
        }
        actions.push(parsedAction);
      }
    }

    const parsed: ParsedTranscriptOutput = {
      detectedLanguage: detectLanguage(transcript),
      actions,
    };

    return {
      parsed,
      providerUsed: "mock",
      demoMode: true,
    };
  }
}
