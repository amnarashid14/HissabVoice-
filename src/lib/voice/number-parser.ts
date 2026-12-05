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
  "٠": "0",
  "١": "1",
  "٢": "2",
  "٣": "3",
  "٤": "4",
  "٥": "5",
  "٦": "6",
  "٧": "7",
  "٨": "8",
  "٩": "9",
};

export function normalizeDigits(input: string): string {
  return input.replace(/[۰-۹٠-٩]/g, (char) => URDU_DIGIT_MAP[char] ?? char);
}

const BASE_NUMBER_WORDS: Record<string, number> = {
  // English
  zero: 0,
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
  thirteen: 13,
  fourteen: 14,
  fifteen: 15,
  sixteen: 16,
  seventeen: 17,
  eighteen: 18,
  nineteen: 19,
  twenty: 20,
  thirty: 30,
  forty: 40,
  fifty: 50,
  sixty: 60,
  seventy: 70,
  eighty: 80,
  ninety: 90,
  half: 0.5,
  quarter: 0.25,
  hundred: 100,
  thousand: 1000,

  // Roman Urdu
  aik: 1,
  ek: 1,
  ik: 1,
  do: 2,
  teen: 3,
  tin: 3,
  char: 4,
  chaar: 4,
  panch: 5,
  paanch: 5,
  chay: 6,
  che: 6,
  chhe: 6,
  sat: 7,
  saat: 7,
  aath: 8,
  ath: 8,
  nau: 9,
  no: 9,
  das: 10,
  dus: 10,
  gyarah: 11,
  giyarah: 11,
  barah: 12,
  baara: 12,
  terah: 13,
  chaudah: 14,
  pandrah: 15,
  solah: 16,
  satrah: 17,
  atharah: 18,
  unnees: 19,
  bees: 20,
  bis: 20,
  pachees: 25,
  pachis: 25,
  tees: 30,
  chalis: 40,
  chaalis: 40,
  pachas: 50,
  pachaas: 50,
  saath: 60,
  sattar: 70,
  assi: 80,
  nabbe: 90,
  sau: 100,
  so: 100,
  hazar: 1000,
  hazaar: 1000,

  // Roman Urdu fractions
  aadha: 0.5,
  adha: 0.5,
  aadhi: 0.5,
  adhi: 0.5,
  paao: 0.25,
  pao: 0.25,
  dedh: 1.5,
  derh: 1.5,
  dhedh: 1.5,
  dhai: 2.5,
  dhaai: 2.5,
  sawa: 1.25,

  // Urdu script numbers & fractions
  "ایک": 1,
  "دو": 2,
  "تین": 3,
  "چار": 4,
  "پانچ": 5,
  "چھ": 6,
  "سات": 7,
  "آٹھ": 8,
  "نو": 9,
  "دس": 10,
  "گیارہ": 11,
  "بارہ": 12,
  "پندرہ": 15,
  "بیس": 20,
  "پچیس": 25,
  "تیس": 30,
  "چالیس": 40,
  "پچاس": 50,
  "سو": 100,
  "ہزار": 1000,
  "آدھا": 0.5,
  "آدھی": 0.5,
  "پاؤ": 0.25,
  "ڈیڑھ": 1.5,
  "ڈھائی": 2.5,
  "سوا": 1.25,
};

const SAADHE_WORDS = new Set(["saadhe", "sadhe", "saarhe", "sarhe", "ساڑھے"]);
const SAWA_WORDS = new Set(["sawa", "سوا"]);
const PAUNE_WORDS = new Set(["paune", "pone", "پونے"]);

export function parseUrduNumberToken(raw: string): number | null {
  const normalized = normalizeDigits(raw.trim().toLowerCase()).replace(/,/g, "");
  if (!normalized) return null;

  if (/^\d+(\.\d+)?$/.test(normalized)) {
    const val = Number(normalized);
    return Number.isFinite(val) ? val : null;
  }

  const parts = normalized.split(/\s+/).filter(Boolean);
  if (parts.length === 0) return null;

  // Handle "sawa do" = 2.25, "sawa kilo" (single token sawa -> 1.25)
  const first = parts[0]!;
  if (SAWA_WORDS.has(first)) {
    if (parts.length === 1) return 1.25;
    const rest = parseUrduNumberToken(parts.slice(1).join(" "));
    return rest !== null ? rest + 0.25 : 1.25;
  }

  // Handle "saadhe teen" = 3.5
  if (SAADHE_WORDS.has(first) && parts.length >= 2) {
    const rest = parseUrduNumberToken(parts.slice(1).join(" "));
    return rest !== null ? rest + 0.5 : null;
  }

  // Handle "paune do" = 1.75
  if (PAUNE_WORDS.has(first) && parts.length >= 2) {
    const rest = parseUrduNumberToken(parts.slice(1).join(" "));
    return rest !== null && rest >= 1 ? rest - 0.25 : null;
  }

  // Handle compound multiplier: "do hazaar" = 2000, "paanch sau" = 500, "2 hazaar" = 2000
  let total = 0;
  let current = 0;
  let matchedAny = false;

  for (const part of parts) {
    if (/^\d+(\.\d+)?$/.test(part)) {
      current += Number(part);
      matchedAny = true;
      continue;
    }

    const mapped = BASE_NUMBER_WORDS[part];
    if (mapped === undefined) {
      return null;
    }

    matchedAny = true;
    if (mapped === 100) {
      current = (current === 0 ? 1 : current) * 100;
    } else if (mapped === 1000) {
      total += (current === 0 ? 1 : current) * 1000;
      current = 0;
    } else {
      current += mapped;
    }
  }

  if (!matchedAny) return null;
  return total + current;
}

/**
 * Extracts all numeric or Urdu-word numbers along with their character positions.
 */
export interface ExtractedNumberMatch {
  value: number;
  raw: string;
  index: number;
  endIndex: number;
}

export function extractNumbersFromText(text: string): ExtractedNumberMatch[] {
  const normalized = normalizeDigits(text);
  const tokens = normalized.matchAll(/([0-9]+(?:,[0-9]{3})*(?:\.[0-9]+)?)|([a-zA-Z]+|[\u0600-\u06FF]+)/g);
  const rawTokens: Array<{ text: string; index: number; endIndex: number; isNum: boolean }> = [];

  for (const match of tokens) {
    const val = match[0];
    const index = match.index ?? 0;
    const endIndex = index + val.length;
    const lower = val.toLowerCase();
    const isDigit = /^[0-9]/.test(val);
    const isWordNum =
      BASE_NUMBER_WORDS[lower] !== undefined ||
      SAADHE_WORDS.has(lower) ||
      SAWA_WORDS.has(lower) ||
      PAUNE_WORDS.has(lower);

    if (isDigit || isWordNum) {
      rawTokens.push({ text: val, index, endIndex, isNum: true });
    }
  }

  // Merge adjacent tokens that form a single compound number (e.g., "saadhe teen", "do hazaar", "sawa do")
  const results: ExtractedNumberMatch[] = [];
  let i = 0;
  while (i < rawTokens.length) {
    const current = rawTokens[i]!;
    let combinedText = current.text;
    let combinedEnd = current.endIndex;
    let j = i + 1;

    while (j < rawTokens.length) {
      const next = rawTokens[j]!;
      const gap = normalized.slice(combinedEnd, next.index);
      if (/^\s+$/.test(gap)) {
        const candidate = `${combinedText} ${next.text}`;
        const parsedCandidate = parseUrduNumberToken(candidate);
        if (parsedCandidate !== null) {
          combinedText = candidate;
          combinedEnd = next.endIndex;
          j++;
          continue;
        }
      }
      break;
    }

    const parsed = parseUrduNumberToken(combinedText);
    if (parsed !== null) {
      results.push({
        value: parsed,
        raw: combinedText,
        index: current.index,
        endIndex: combinedEnd,
      });
    }
    i = j;
  }

  return results;
}
