import { containsUrduScript } from "@/lib/utils/format";
import { getUnitTokens, normalizeUnit } from "@/lib/utils/units";
import { ParsedVoiceAction, VoiceActionType, VoiceLanguageCode } from "@/types";

const URDU_DIGIT_MAP: Record<string, string> = {
  "۰": "0",
  "۱": "1",
  "۲": "2",
  "۳": "3",
  "۴": "4",
  "۵": "5",
  "۶": "6",
  "۷": "7",
  "۸": "8",
  "۹": "9",
};

const WORD_NUMBERS: Record<string, number> = {
  // English
  half: 0.5,
  one: 1,
  two: 2,
  three: 3,
  four: 4,
  five: 5,
  six: 6,
  seven: 7,
  eight: 8,
  nine: 9,
  ten: 10,
  eleven: 11,
  twelve: 12,
  fifteen: 15,
  twenty: 20,
  twentyfive: 25,
  thirty: 30,
  forty: 40,
  fifty: 50,
  sixty: 60,
  seventy: 70,
  eighty: 80,
  ninety: 90,
  hundred: 100,
  thousand: 1000,
  // Roman Urdu
  aadha: 0.5,
  adha: 0.5,
  dedh: 1.5,
  dhai: 2.5,
  ek: 1,
  aik: 1,
  do: 2,
  teen: 3,
  chaar: 4,
  char: 4,
  paanch: 5,
  panch: 5,
  chhe: 6,
  cheh: 6,
  saat: 7,
  sat: 7,
  aath: 8,
  ath: 8,
  nau: 9,
  no: 9,
  das: 10,
  gyarah: 11,
  barah: 12,
  pandrah: 15,
  bees: 20,
  pachees: 25,
  tees: 30,
  chalis: 40,
  pachaas: 50,
  pachas: 50,
  sau: 100,
  so: 100,
  hazaar: 1000,
  hazar: 1000,
  // Urdu script
  آدھا: 0.5,
  آدھی: 0.5,
  ڈیڑھ: 1.5,
  ڈھائی: 2.5,
  ایک: 1,
  دو: 2,
  تین: 3,
  چار: 4,
  پانچ: 5,
  چھ: 6,
  سات: 7,
  آٹھ: 8,
  نو: 9,
  دس: 10,
  گیارہ: 11,
  بارہ: 12,
  پندرہ: 15,
  بیس: 20,
  پچیس: 25,
  تیس: 30,
  چالیس: 40,
  پچاس: 50,
  سو: 100,
  ہزار: 1000,
};

const MULTIPLIER_TOKENS = new Set([
  "hundred",
  "thousand",
  "sau",
  "so",
  "hazaar",
  "hazar",
  "سو",
  "ہزار",
]);

const CURRENCY_TOKENS = new Set([
  "rs",
  "pkr",
  "rupee",
  "rupees",
  "rupay",
  "rupai",
  "rupiya",
  "rupiye",
  "روپے",
  "روپیہ",
]);

const ADD_KEYWORDS = [
  "خرید",
  "خریدا",
  "خریدی",
  "خریدے",
  "منگوایا",
  "منگوائے",
  "آیا",
  "آئے",
  "ڈال",
  "khareed",
  "khareeda",
  "khareedi",
  "kharida",
  "kharid",
  "mangwaya",
  "aaya",
  "aaye",
  "bought",
  "buy",
  "purchased",
  "purchase",
  "restock",
  "restocked",
  "added",
  "add",
  "received",
  "stock in",
];

const SALE_KEYWORDS = [
  "فروخت",
  "بیچ",
  "بیچا",
  "بیچی",
  "بیچے",
  "بک",
  "بکا",
  "بکی",
  "بکے",
  "bik",
  "bika",
  "biki",
  "bike",
  "bech",
  "becha",
  "bechi",
  "beche",
  "farokht",
  "sold",
  "sell",
  "sale",
];

const CHECK_KEYWORDS = [
  "کتنے",
  "کتنا",
  "کتنی",
  "باقی",
  "موجود",
  "بتاؤ",
  "چیک",
  "kitne",
  "kitna",
  "kitni",
  "baqi",
  "baki",
  "bacha",
  "bachi",
  "bache",
  "mojood",
  "available",
  "how much",
  "how many",
  "left",
  "remaining",
  "check",
  "balance",
];

const THRESHOLD_KEYWORDS = [
  "کم رہ",
  "کم ہو",
  "بتانا",
  "یاد دلانا",
  "الارم",
  "الرٹ",
  "حد",
  "kam reh",
  "kam ho",
  "toh batana",
  "to batana",
  "mujhe batana",
  "alert",
  "notify",
  "remind",
  "threshold",
  "low stock",
  "minimum",
];

const STOP_WORDS = new Set([
  // Time & filler English
  "aaj",
  "today",
  "kal",
  "yesterday",
  "abhi",
  "now",
  "i",
  "we",
  "my",
  "me",
  "the",
  "a",
  "an",
  "of",
  "for",
  "in",
  "on",
  "to",
  "from",
  "at",
  "is",
  "are",
  "was",
  "were",
  "there",
  "have",
  "has",
  "left",
  "remaining",
  "available",
  "how",
  "much",
  "many",
  "stock",
  "please",
  "alert",
  "notify",
  "remind",
  "threshold",
  "minimum",
  "low",
  "bought",
  "buy",
  "purchased",
  "purchase",
  "sold",
  "sell",
  "sale",
  "add",
  "added",
  "restock",
  "check",
  "when",
  "drops",
  "below",
  // Roman Urdu filler & verbs
  "mere",
  "mera",
  "meri",
  "paas",
  "pas",
  "mujhe",
  "mujhko",
  "hum",
  "ke",
  "ka",
  "ki",
  "ko",
  "se",
  "say",
  "mein",
  "main",
  "me",
  "par",
  "pe",
  "toh",
  "to",
  "hai",
  "hain",
  "tha",
  "the",
  "thi",
  "hua",
  "hue",
  "hui",
  "gaya",
  "gaye",
  "gayi",
  "liya",
  "liye",
  "dena",
  "de",
  "do",
  "kar",
  "karo",
  "karein",
  "kam",
  "reh",
  "raha",
  "rahi",
  "ho",
  "jaye",
  "batana",
  "batao",
  "kitna",
  "kitne",
  "kitni",
  "baqi",
  "baki",
  "khareeda",
  "khareedi",
  "kharida",
  "khareed",
  "bik",
  "bika",
  "bike",
  "becha",
  "bechi",
  "bech",
  "farokht",
  // Urdu script filler & verbs
  "آج",
  "کل",
  "ابھی",
  "میرے",
  "میرا",
  "میری",
  "پاس",
  "مجھے",
  "ہم",
  "کے",
  "کا",
  "کی",
  "کو",
  "سے",
  "میں",
  "پر",
  "تو",
  "ہے",
  "ہیں",
  "تھا",
  "تھے",
  "تھی",
  "ہوا",
  "ہوئے",
  "ہوئی",
  "گیا",
  "گئے",
  "گئی",
  "لیا",
  "لیے",
  "دینا",
  "کر",
  "کرو",
  "کم",
  "رہ",
  "رہا",
  "رہی",
  "ہو",
  "جائے",
  "بتانا",
  "بتاؤ",
  "کتنا",
  "کتنے",
  "کتنی",
  "باقی",
  "موجود",
  "خریدا",
  "خریدی",
  "خریدے",
  "خرید",
  "فروخت",
  "بیچا",
  "بیچی",
  "بیچے",
  "بک",
  "بکا",
  "بکے",
  "چیک",
  "الارم",
  "الرٹ",
  "حد",
]);

function replaceUrduDigits(text: string): string {
  return text.replace(/[۰-۹]/g, (ch) => URDU_DIGIT_MAP[ch] ?? ch);
}

/**
 * Converts number words (e.g. "دو ہزار" -> "2000", "ten" -> "10") into numeric tokens
 * while preserving the rest of the text cleanly.
 */
function normalizeNumbersInText(text: string): string {
  const withAsciiDigits = replaceUrduDigits(text).replace(/(\d),(\d{3})/g, "$1$2");

  // Tokenize keeping punctuation separated
  const rawTokens = withAsciiDigits
    .replace(/([،,؟?!.]+)/g, " $1 ")
    .trim()
    .split(/\s+/)
    .filter(Boolean);

  const output: string[] = [];
  let i = 0;

  while (i < rawTokens.length) {
    const token = rawTokens[i];
    const lower = token.toLowerCase();

    // Special case: Roman Urdu "no" / "do" can be filler unless followed by a unit/multiplier or currency
    const isAmbiguousWord =
      lower === "no" || lower === "do";
    const nextLower = rawTokens[i + 1]?.toLowerCase() ?? "";
    const unitSet = new Set(getUnitTokens());
    const nextIsUnitOrMultOrCurrency =
      MULTIPLIER_TOKENS.has(nextLower) ||
      unitSet.has(nextLower) ||
      CURRENCY_TOKENS.has(nextLower);

    if (
      lower in WORD_NUMBERS &&
      (!isAmbiguousWord || nextIsUnitOrMultOrCurrency)
    ) {
      let current = 0;
      let total = 0;
      let consumed = 0;

      while (i + consumed < rawTokens.length) {
        const w = rawTokens[i + consumed].toLowerCase();
        if (!(w in WORD_NUMBERS)) break;

        const val = WORD_NUMBERS[w];
        if (val === 100 || val === 1000) {
          current = (current === 0 ? 1 : current) * val;
          if (val === 1000) {
            total += current;
            current = 0;
          }
        } else {
          current += val;
        }
        consumed++;
      }

      output.push(String(total + current));
      i += consumed;
      continue;
    }

    // Also combine digit followed by multiplier word, e.g. "2 hazaar" or "2 thousand"
    if (/^\d+(\.\d+)?$/.test(token) && MULTIPLIER_TOKENS.has(nextLower)) {
      const base = parseFloat(token);
      const mult = WORD_NUMBERS[nextLower];
      output.push(String(base * mult));
      i += 2;
      continue;
    }

    output.push(token);
    i++;
  }

  return output.join(" ");
}

function detectLanguage(
  transcript: string,
  preferred: VoiceLanguageCode
): VoiceLanguageCode {
  if (containsUrduScript(transcript)) {
    return "URDU";
  }
  if (preferred !== "AUTO") {
    return preferred;
  }

  const lower = transcript.toLowerCase();
  const romanSignals = [
    "khareeda",
    "kharida",
    "bik",
    "becha",
    "rupay",
    "paas",
    "kitna",
    "kitne",
    "baqi",
    "baki",
    "aata",
    "cheeni",
    "chawal",
    "anday",
    "doodh",
    "kilo",
    "aaj",
    "mujhe",
    "batana",
  ];
  if (romanSignals.some((w) => new RegExp(`\\b${w}\\b`, "i").test(lower))) {
    return "ROMAN_URDU";
  }
  return "ENGLISH";
}

function detectAction(normalizedLower: string): {
  action: VoiceActionType;
  confidence: number;
} {
  const hasThreshold = THRESHOLD_KEYWORDS.some((kw) => normalizedLower.includes(kw));
  const hasCheck = CHECK_KEYWORDS.some((kw) => normalizedLower.includes(kw));
  const hasSale = SALE_KEYWORDS.some((kw) => normalizedLower.includes(kw));
  const hasAdd = ADD_KEYWORDS.some((kw) => normalizedLower.includes(kw));

  // Threshold / alert phrases take priority when explicit alert wording is present
  if (hasThreshold) {
    return { action: "SET_LOW_STOCK_THRESHOLD", confidence: 0.9 };
  }
  if (hasCheck && !hasAdd && !hasSale) {
    return { action: "CHECK_STOCK", confidence: 0.92 };
  }
  if (hasSale && !hasAdd) {
    return { action: "RECORD_SALE", confidence: 0.92 };
  }
  if (hasAdd && !hasSale) {
    return { action: "ADD_STOCK", confidence: 0.92 };
  }
  if (hasCheck) {
    return { action: "CHECK_STOCK", confidence: 0.75 };
  }

  return { action: "UNKNOWN_OR_AMBIGUOUS", confidence: 0.35 };
}

interface ExtractedNumbers {
  quantity: number | null;
  unit: string | null;
  moneyAmount: number | null;
  consumedNumberIndices: Set<number>;
  consumedUnitIndices: Set<number>;
  consumedCurrencyIndices: Set<number>;
}

function extractQuantityUnitAndMoney(tokens: string[]): ExtractedNumbers {
  const unitSet = new Set(getUnitTokens());
  let quantity: number | null = null;
  let unit: string | null = null;
  let moneyAmount: number | null = null;

  const consumedNumberIndices = new Set<number>();
  const consumedUnitIndices = new Set<number>();
  const consumedCurrencyIndices = new Set<number>();

  // Pass 1: Extract explicit currency expressions like "2000 rupay", "Rs 2500", "2500 rupees"
  for (let i = 0; i < tokens.length; i++) {
    const t = tokens[i].toLowerCase();
    if (/^\d+(\.\d+)?$/.test(t)) {
      const next = tokens[i + 1]?.toLowerCase();
      const prev = tokens[i - 1]?.toLowerCase();
      if (next && CURRENCY_TOKENS.has(next)) {
        moneyAmount = parseFloat(t);
        consumedNumberIndices.add(i);
        consumedCurrencyIndices.add(i + 1);
      } else if (prev && (prev === "rs" || prev === "rs." || prev === "pkr" || prev === "for")) {
        moneyAmount = parseFloat(t);
        consumedNumberIndices.add(i);
        if (prev === "rs" || prev === "rs." || prev === "pkr") {
          consumedCurrencyIndices.add(i - 1);
        }
      }
    }
  }

  // Pass 2: Extract `<number> <unit>`
  for (let i = 0; i < tokens.length; i++) {
    if (consumedNumberIndices.has(i)) continue;
    const t = tokens[i].toLowerCase();
    if (/^\d+(\.\d+)?$/.test(t)) {
      const next = tokens[i + 1]?.toLowerCase();
      if (next && unitSet.has(next)) {
        quantity = parseFloat(t);
        unit = normalizeUnit(next);
        consumedNumberIndices.add(i);
        consumedUnitIndices.add(i + 1);
        break;
      }
    }
  }

  // Pass 3: If no unit-bound quantity was found, take the first remaining bare number as quantity
  if (quantity === null) {
    for (let i = 0; i < tokens.length; i++) {
      if (consumedNumberIndices.has(i)) continue;
      if (/^\d+(\.\d+)?$/.test(tokens[i])) {
        quantity = parseFloat(tokens[i]);
        consumedNumberIndices.add(i);
        break;
      }
    }
  }

  // Pass 4: If unit appeared without a number (rare), capture it
  if (unit === null) {
    for (let i = 0; i < tokens.length; i++) {
      if (consumedUnitIndices.has(i)) continue;
      const lower = tokens[i].toLowerCase();
      if (unitSet.has(lower)) {
        unit = normalizeUnit(lower);
        consumedUnitIndices.add(i);
        break;
      }
    }
  }

  return {
    quantity,
    unit,
    moneyAmount,
    consumedNumberIndices,
    consumedUnitIndices,
    consumedCurrencyIndices,
  };
}

function extractProductName(
  tokens: string[],
  extracted: ExtractedNumbers
): string | null {
  const remaining: string[] = [];

  for (let i = 0; i < tokens.length; i++) {
    if (
      extracted.consumedNumberIndices.has(i) ||
      extracted.consumedUnitIndices.has(i) ||
      extracted.consumedCurrencyIndices.has(i)
    ) {
      continue;
    }

    const token = tokens[i];
    if (/^[،,؟?!.]+$/.test(token)) continue;

    const lower = token.toLowerCase();
    if (STOP_WORDS.has(lower) || CURRENCY_TOKENS.has(lower)) {
      continue;
    }

    remaining.push(token);
  }

  const joined = remaining.join(" ").trim();
  return joined.length > 0 ? joined : null;
}

export function parseVoiceTranscript(
  transcript: string,
  preferredLanguage: VoiceLanguageCode = "AUTO"
): ParsedVoiceAction {
  const cleanTranscript = transcript.trim();
  const detectedLanguage = detectLanguage(cleanTranscript, preferredLanguage);
  const normalizedText = normalizeNumbersInText(cleanTranscript);
  const normalizedLower = normalizedText.toLowerCase();

  const tokens = normalizedText
    .replace(/([،,؟?!.]+)/g, " $1 ")
    .trim()
    .split(/\s+/)
    .filter(Boolean);

  const { action, confidence } = detectAction(normalizedLower);
  const extracted = extractQuantityUnitAndMoney(tokens);
  const productName = extractProductName(tokens, extracted);

  const missingFields: string[] = [];
  let clarificationPrompt: string | null = null;

  if (action === "UNKNOWN_OR_AMBIGUOUS") {
    clarificationPrompt =
      "Could not determine whether you want to add stock, record a sale, check stock, or set an alert. Please choose an action or edit the transcript.";
  } else {
    if (!productName) {
      missingFields.push("productName");
    }
    if (action === "ADD_STOCK" || action === "RECORD_SALE") {
      if (extracted.quantity === null || extracted.quantity <= 0) {
        missingFields.push("quantity");
      }
    }
    if (action === "SET_LOW_STOCK_THRESHOLD") {
      if (extracted.quantity === null || extracted.quantity < 0) {
        missingFields.push("threshold");
      }
    }

    if (missingFields.length > 0) {
      if (missingFields.includes("productName") && missingFields.includes("quantity")) {
        clarificationPrompt = "Please specify the product name and quantity before saving.";
      } else if (missingFields.includes("productName")) {
        clarificationPrompt = "Which product is this command for? Please select or enter the item name.";
      } else if (missingFields.includes("threshold")) {
        clarificationPrompt = `At what minimum quantity should we alert you for "${productName}"?`;
      } else if (missingFields.includes("quantity")) {
        clarificationPrompt = `How many ${extracted.unit || "units"} of "${productName}"? Please enter the quantity.`;
      }
    }
  }

  return {
    action,
    productName,
    quantity: action === "SET_LOW_STOCK_THRESHOLD" ? null : extracted.quantity,
    unit: extracted.unit,
    totalCost: action === "ADD_STOCK" ? extracted.moneyAmount : null,
    totalSellingPrice: action === "RECORD_SALE" ? extracted.moneyAmount : null,
    threshold: action === "SET_LOW_STOCK_THRESHOLD" ? extracted.quantity : null,
    transcript: cleanTranscript,
    detectedLanguage,
    confidence: missingFields.length > 0 ? Math.min(confidence, 0.65) : confidence,
    missingFields,
    clarificationPrompt,
  };
}
