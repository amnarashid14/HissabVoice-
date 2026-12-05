import { BadRequestError } from "./errors";

export const CANONICAL_UNITS = [
  "kg",
  "g",
  "litre",
  "ml",
  "dozen",
  "packet",
  "bottle",
  "piece",
] as const;

export type CanonicalUnit = (typeof CANONICAL_UNITS)[number];

const UNIT_ALIASES: Record<string, CanonicalUnit> = {
  kg: "kg",
  kgs: "kg",
  kilo: "kg",
  kilos: "kg",
  kilogram: "kg",
  kilograms: "kg",
  "کلو": "kg",
  "کلوگرام": "kg",

  g: "g",
  gm: "g",
  gms: "g",
  gram: "g",
  grams: "g",
  "گرام": "g",

  l: "litre",
  ltr: "litre",
  ltrs: "litre",
  liter: "litre",
  liters: "litre",
  litre: "litre",
  litres: "litre",
  "لیٹر": "litre",
  "لٹر": "litre",

  ml: "ml",
  milliliter: "ml",
  milliliters: "ml",
  millilitre: "ml",
  millilitres: "ml",
  "ملی لیٹر": "ml",

  dozen: "dozen",
  dozens: "dozen",
  doz: "dozen",
  darjan: "dozen",
  darzan: "dozen",
  darjen: "dozen",
  "درجن": "dozen",

  packet: "packet",
  packets: "packet",
  pkt: "packet",
  pkts: "packet",
  pack: "packet",
  packs: "packet",
  pckt: "packet",
  "پیکٹ": "packet",

  bottle: "bottle",
  bottles: "bottle",
  botal: "bottle",
  botals: "bottle",
  botle: "bottle",
  "بوتل": "bottle",
  "بوتلیں": "bottle",

  piece: "piece",
  pieces: "piece",
  pc: "piece",
  pcs: "piece",
  dana: "piece",
  danay: "piece",
  daana: "piece",
  daanay: "piece",
  adad: "piece",
  "عدد": "piece",
  "دانہ": "piece",
  "دانے": "piece",
  "پیس": "piece",
};

export function normalizeUnit(raw: string | null | undefined): CanonicalUnit | null {
  if (!raw) return null;
  const cleaned = raw.trim().toLowerCase().replace(/[.,!?]/g, "");
  if (!cleaned) return null;
  return UNIT_ALIASES[cleaned] ?? null;
}

export function isCanonicalUnit(value: string): value is CanonicalUnit {
  return (CANONICAL_UNITS as readonly string[]).includes(value);
}

interface ConversionRule {
  to: CanonicalUnit;
  factor: number;
}

const CONVERSION_MAP: Record<CanonicalUnit, ConversionRule[]> = {
  kg: [{ to: "g", factor: 1000 }],
  g: [{ to: "kg", factor: 0.001 }],
  litre: [{ to: "ml", factor: 1000 }],
  ml: [{ to: "litre", factor: 0.001 }],
  dozen: [{ to: "piece", factor: 12 }],
  piece: [{ to: "dozen", factor: 1 / 12 }],
  packet: [],
  bottle: [],
};

export function areUnitsCompatible(fromRaw: string, toRaw: string): boolean {
  const from = normalizeUnit(fromRaw);
  const to = normalizeUnit(toRaw);
  if (!from || !to) return false;
  if (from === to) return true;
  return CONVERSION_MAP[from].some((rule) => rule.to === to);
}

export function convertQuantity(
  quantity: number,
  fromRaw: string,
  toRaw: string
): number {
  if (!Number.isFinite(quantity)) {
    throw new BadRequestError("Quantity must be a valid finite number");
  }
  const from = normalizeUnit(fromRaw);
  const to = normalizeUnit(toRaw);
  if (!from || !to) {
    throw new BadRequestError(
      `Unsupported unit conversion from "${fromRaw}" to "${toRaw}"`
    );
  }
  if (from === to) {
    return roundQuantity(quantity);
  }
  const rule = CONVERSION_MAP[from].find((item) => item.to === to);
  if (!rule) {
    throw new BadRequestError(
      `Incompatible units: cannot convert "${from}" to "${to}"`
    );
  }
  return roundQuantity(quantity * rule.factor);
}

export function roundQuantity(value: number): number {
  return Math.round((value + Number.EPSILON) * 1000) / 1000;
}

export function roundCurrency(value: number): number {
  return Math.round((value + Number.EPSILON) * 100) / 100;
}

export function formatUnitLabel(unit: string, lang: "en" | "ur" = "en"): string {
  const canonical = normalizeUnit(unit) ?? unit;
  if (lang === "ur") {
    const urLabels: Record<string, string> = {
      kg: "کلو",
      g: "گرام",
      litre: "لیٹر",
      ml: "ملی لیٹر",
      dozen: "درجن",
      packet: "پیکٹ",
      bottle: "بوتل",
      piece: "عدد",
    };
    return urLabels[canonical] ?? canonical;
  }
  return canonical;
}
