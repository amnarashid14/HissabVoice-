import type { MatchStatus, ProductCandidate } from "./types";

export interface MatchableProduct {
  id: string;
  name: string;
  aliases: string[];
  unit: string;
  quantity: number;
  purchasePrice: number;
  sellingPrice: number;
  lowStockThreshold: number;
  category: string;
}

const SYNONYM_GROUPS: string[][] = [
  ["aata", "atta", "ata", "flour", "wheat flour", "آٹا", "گندم کا آٹا"],
  ["cheeni", "chini", "sugar", "shakkar", "چینی"],
  ["doodh", "dudh", "milk", "دودھ"],
  ["anday", "anda", "egg", "eggs", "انڈے", "انڈا"],
  ["chawal", "rice", "basmati", "چاول"],
  ["daal", "dal", "lentils", "masoor", "moong", "chana", "دال"],
  ["tel", "oil", "cooking oil", "تیل", "کھانے کا تیل"],
  ["ghee", "banaspati", "گھی"],
  ["namak", "salt", "نمک"],
  ["chai", "patti", "tea", "چائے", "پتی"],
  ["pyaaz", "pyaz", "onion", "onions", "پیاز"],
  ["aaloo", "aloo", "alu", "potato", "potatoes", "آلو"],
  ["tamatar", "tomato", "tomatoes", "ٹماٹر"],
  ["sabun", "soap", "صابن"],
  ["mirch", "lal mirch", "chili", "chilli", "مرچ", "لال مرچ"],
  ["bread", "double roti", "roti", "ڈبل روٹی"],
  ["paani", "pani", "water", "mineral water", "پانی"],
  ["biscuit", "biscuits", "بسکٹ"],
  ["dahi", "yogurt", "curd", "دہی"],
  ["maida", "fine flour", "میدہ"],
  ["besan", "gram flour", "بیسن"],
  ["seb", "apple", "apples", "سیب"],
  ["kela", "kelay", "banana", "bananas", "کیلا", "کیلے"],
  ["aam", "mango", "mangoes", "آم"],
];

const SYNONYM_LOOKUP = new Map<string, string[]>();
for (const group of SYNONYM_GROUPS) {
  const normalizedGroup = group.map(normalizeTerm);
  for (const term of normalizedGroup) {
    SYNONYM_LOOKUP.set(term, normalizedGroup);
  }
}

export function normalizeTerm(input: string): string {
  const trimmed = input.trim().toLowerCase();
  // Preserve Urdu characters while normalizing Roman Urdu / English phonetics
  if (/[\u0600-\u06FF]/.test(trimmed)) {
    return trimmed
      .replace(/[\u064B-\u065F\u0670]/g, "")
      .replace(/[أإآ]/g, "ا")
      .replace(/ى/g, "ی")
      .replace(/ھ/g, "ہ")
      .replace(/\s+/g, " ");
  }

  return trimmed
    .replace(/[^a-z0-9\s]/g, " ")
    .replace(/aa+/g, "a")
    .replace(/ee+/g, "i")
    .replace(/oo+/g, "u")
    .replace(/([a-z])\1+/g, "$1")
    .replace(/\s+/g, " ")
    .trim();
}

function levenshtein(a: string, b: string): number {
  if (a === b) return 0;
  if (a.length === 0) return b.length;
  if (b.length === 0) return a.length;

  const prev = Array.from({ length: b.length + 1 }, (_, i) => i);
  const curr = new Array<number>(b.length + 1).fill(0);

  for (let i = 1; i <= a.length; i++) {
    curr[0] = i;
    for (let j = 1; j <= b.length; j++) {
      const cost = a[i - 1] === b[j - 1] ? 0 : 1;
      curr[j] = Math.min(
        (prev[j] ?? 0) + 1,
        (curr[j - 1] ?? 0) + 1,
        (prev[j - 1] ?? 0) + cost
      );
    }
    for (let j = 0; j <= b.length; j++) {
      prev[j] = curr[j] ?? 0;
    }
  }
  return prev[b.length] ?? 0;
}

function scoreTermPair(queryNorm: string, targetNorm: string): number {
  if (!queryNorm || !targetNorm) return 0;
  if (queryNorm === targetNorm) return 1.0;

  // Check synonym group membership
  const qSyns = SYNONYM_LOOKUP.get(queryNorm);
  if (qSyns && qSyns.includes(targetNorm)) {
    return 0.96;
  }

  // Token overlap + substring
  const qTokens = queryNorm.split(" ").filter(Boolean);
  const tTokens = targetNorm.split(" ").filter(Boolean);

  // Check if any token in query shares a synonym with any token in target
  let synonymHits = 0;
  for (const qt of qTokens) {
    const qtSyns = SYNONYM_LOOKUP.get(qt) ?? [qt];
    if (tTokens.some((tt) => qtSyns.includes(tt))) {
      synonymHits++;
    }
  }
  if (synonymHits > 0) {
    const ratio = synonymHits / Math.max(qTokens.length, tTokens.length);
    return 0.72 + ratio * 0.22;
  }

  if (targetNorm.includes(queryNorm) || queryNorm.includes(targetNorm)) {
    const minLen = Math.min(queryNorm.length, targetNorm.length);
    const maxLen = Math.max(queryNorm.length, targetNorm.length);
    return 0.68 + (minLen / maxLen) * 0.24;
  }

  const dist = levenshtein(queryNorm, targetNorm);
  const maxLen = Math.max(queryNorm.length, targetNorm.length);
  const sim = 1 - dist / maxLen;
  return sim >= 0.6 ? sim * 0.85 : 0;
}

export interface ProductMatchResult {
  status: MatchStatus;
  matchedProduct: ProductCandidate | null;
  candidates: ProductCandidate[];
}

export function matchProduct(
  queryName: string | null | undefined,
  products: MatchableProduct[]
): ProductMatchResult {
  if (!queryName || !queryName.trim() || products.length === 0) {
    return { status: "UNMATCHED", matchedProduct: null, candidates: [] };
  }

  const qNorm = normalizeTerm(queryName);
  const scored: ProductCandidate[] = [];

  for (const product of products) {
    const terms = [product.name, ...product.aliases];
    let bestScore = 0;

    for (const term of terms) {
      const tNorm = normalizeTerm(term);
      const s = scoreTermPair(qNorm, tNorm);
      if (s > bestScore) {
        bestScore = s;
      }
    }

    if (bestScore >= 0.55) {
      scored.push({
        id: product.id,
        name: product.name,
        unit: product.unit,
        quantity: product.quantity,
        purchasePrice: product.purchasePrice,
        sellingPrice: product.sellingPrice,
        lowStockThreshold: product.lowStockThreshold,
        category: product.category,
        score: Math.round(bestScore * 1000) / 1000,
      });
    }
  }

  scored.sort((a, b) => b.score - a.score);

  if (scored.length === 0) {
    return { status: "UNMATCHED", matchedProduct: null, candidates: [] };
  }

  const top = scored[0]!;
  const second = scored[1];

  // If multiple close matches within 0.08 of the top score (and top is not an exact match on one only)
  const closeCompetitors = scored.filter((c) => top.score - c.score <= 0.08);
  if (second && closeCompetitors.length > 1 && top.score < 0.99) {
    return {
      status: "AMBIGUOUS",
      matchedProduct: null,
      candidates: closeCompetitors.slice(0, 5),
    };
  }

  // If top score is clearly strong (>= 0.72), return MATCHED
  if (top.score >= 0.72) {
    return {
      status: "MATCHED",
      matchedProduct: top,
      candidates: scored.slice(0, 5),
    };
  }

  // Borderline matches (0.55 - 0.71) -> ask user to choose
  return {
    status: "AMBIGUOUS",
    matchedProduct: null,
    candidates: scored.slice(0, 5),
  };
}
