import assert from "node:assert/strict";
import test from "node:test";
import { getEnv, resetEnvCacheForTests } from "../src/lib/env";
import { BadRequestError, UnprocessableError } from "../src/lib/errors";
import { computeStockMutation } from "../src/lib/services/inventory-service";
import {
  areUnitsCompatible,
  convertQuantity,
  normalizeUnit,
} from "../src/lib/units";
import { parseUrduNumberToken } from "../src/lib/voice/number-parser";
import { matchProduct, type MatchableProduct } from "../src/lib/voice/product-matcher";
import {
  parseWithFallback,
  processAudioWithFallback,
} from "../src/lib/voice/providers";
import { GeminiProvider } from "../src/lib/voice/providers/gemini-provider";
import { MockProvider } from "../src/lib/voice/providers/mock-provider";
import type { ProductHint } from "../src/lib/voice/types";

const SAMPLE_HINTS: ProductHint[] = [
  {
    id: "p1",
    name: "Aata (Wheat Flour)",
    aliases: ["aata", "atta", "flour", "آٹا"],
    unit: "kg",
    category: "Staples",
  },
  {
    id: "p2",
    name: "Cheeni (Sugar)",
    aliases: ["cheeni", "chini", "sugar", "چینی"],
    unit: "kg",
    category: "Staples",
  },
  {
    id: "p3",
    name: "Taza Doodh (Milk)",
    aliases: ["doodh", "milk", "دودھ"],
    unit: "litre",
    category: "Dairy",
  },
  {
    id: "p4",
    name: "Anday (Eggs)",
    aliases: ["anday", "anda", "eggs", "انڈے"],
    unit: "dozen",
    category: "Dairy",
  },
];

test("Urdu & Roman Urdu number parser handles words, fractions, and Urdu digits", () => {
  assert.equal(parseUrduNumberToken("das"), 10);
  assert.equal(parseUrduNumberToken("paanch"), 5);
  assert.equal(parseUrduNumberToken("aadha"), 0.5);
  assert.equal(parseUrduNumberToken("dedh"), 1.5);
  assert.equal(parseUrduNumberToken("dhai"), 2.5);
  assert.equal(parseUrduNumberToken("sawa"), 1.25);
  assert.equal(parseUrduNumberToken("saadhe teen"), 3.5);
  assert.equal(parseUrduNumberToken("do hazaar"), 2000);
  assert.equal(parseUrduNumberToken("۱۰"), 10);
  assert.equal(parseUrduNumberToken("۲,۰۰۰"), 2000);
});

test("Unit normalization and conversion works accurately", () => {
  assert.equal(normalizeUnit("kilo"), "kg");
  assert.equal(normalizeUnit("کلو"), "kg");
  assert.equal(normalizeUnit("darjan"), "dozen");
  assert.equal(normalizeUnit("لیٹر"), "litre");

  assert.equal(areUnitsCompatible("g", "kg"), true);
  assert.equal(areUnitsCompatible("kg", "litre"), false);

  assert.equal(convertQuantity(500, "g", "kg"), 0.5);
  assert.equal(convertQuantity(2.5, "kg", "g"), 2500);
  assert.equal(convertQuantity(250, "ml", "litre"), 0.25);
  assert.equal(convertQuantity(2, "dozen", "piece"), 24);

  assert.throws(() => convertQuantity(1, "kg", "litre"), BadRequestError);
});

test("MockProvider parses Roman Urdu purchase with price", async () => {
  const provider = new MockProvider();
  const res = await provider.parseTranscript(
    "Aaj 10 kilo aata khareeda, 2000 rupay ka",
    SAMPLE_HINTS
  );

  assert.equal(res.parsed.actions.length, 1);
  const action = res.parsed.actions[0]!;
  assert.equal(action.type, "ADD_STOCK");
  assert.equal(action.quantity, 10);
  assert.equal(action.unit, "kg");
  assert.equal(action.totalCost, 2000);
  assert.equal(action.unitPrice, 200);
});

test("MockProvider parses multi-item daily sales & purchases in one dictation", async () => {
  const provider = new MockProvider();
  const res = await provider.parseTranscript(
    "10 kilo aata khareeda 2000 ka, 5 cheeni bik gayi, doodh 3 litre bechay",
    SAMPLE_HINTS
  );

  assert.equal(res.parsed.actions.length, 3);
  const [a1, a2, a3] = res.parsed.actions;
  assert.equal(a1?.type, "ADD_STOCK");
  assert.equal(a1?.quantity, 10);
  assert.equal(a1?.unit, "kg");
  assert.equal(a1?.totalCost, 2000);

  assert.equal(a2?.type, "RECORD_SALE");
  assert.equal(a2?.quantity, 5);

  assert.equal(a3?.type, "RECORD_SALE");
  assert.equal(a3?.quantity, 3);
  assert.equal(a3?.unit, "litre");
});

test("MockProvider parses Urdu script with Urdu digits and stock check", async () => {
  const provider = new MockProvider();
  const urduRes = await provider.parseTranscript(
    "آج ۱۰ کلو آٹا خریدا ۲۰۰۰ روپے کا",
    SAMPLE_HINTS
  );
  assert.equal(urduRes.parsed.detectedLanguage, "ur");
  assert.equal(urduRes.parsed.actions[0]?.type, "ADD_STOCK");
  assert.equal(urduRes.parsed.actions[0]?.quantity, 10);
  assert.equal(urduRes.parsed.actions[0]?.unit, "kg");
  assert.equal(urduRes.parsed.actions[0]?.totalCost, 2000);

  const checkRes = await provider.parseTranscript(
    "Mere paas kitna aata baqi hai?",
    SAMPLE_HINTS
  );
  assert.equal(checkRes.parsed.actions[0]?.type, "CHECK_STOCK");
  assert.ok(checkRes.parsed.actions[0]?.productName?.toLowerCase().includes("aata"));
});

test("Product matcher detects exact, ambiguous, and unmatched products", () => {
  const catalog: MatchableProduct[] = [
    {
      id: "1",
      name: "Daal Masoor",
      aliases: ["masoor", "daal masoor"],
      unit: "kg",
      quantity: 10,
      purchasePrice: 250,
      sellingPrice: 290,
      lowStockThreshold: 5,
      category: "Pulses",
    },
    {
      id: "2",
      name: "Daal Chana",
      aliases: ["chana", "daal chana"],
      unit: "kg",
      quantity: 12,
      purchasePrice: 240,
      sellingPrice: 280,
      lowStockThreshold: 5,
      category: "Pulses",
    },
    {
      id: "3",
      name: "Aata (Wheat Flour)",
      aliases: ["aata", "atta", "آٹا"],
      unit: "kg",
      quantity: 20,
      purchasePrice: 185,
      sellingPrice: 210,
      lowStockThreshold: 10,
      category: "Staples",
    },
  ];

  const exact = matchProduct("آٹا", catalog);
  assert.equal(exact.status, "MATCHED");
  assert.equal(exact.matchedProduct?.id, "3");

  const ambiguous = matchProduct("daal", catalog);
  assert.equal(ambiguous.status, "AMBIGUOUS");
  assert.equal(ambiguous.candidates.length, 2);

  const unmatched = matchProduct("saffron", catalog);
  assert.equal(unmatched.status, "UNMATCHED");
});

test("Stock mutation converts units and rejects negative stock", () => {
  const purchase = computeStockMutation({
    currentQuantity: 10,
    productUnit: "kg",
    productPurchasePrice: 180,
    productSellingPrice: 210,
    mutationType: "PURCHASE",
    inputQuantity: 500,
    inputUnit: "g",
    totalCost: 100,
  });
  assert.equal(purchase.convertedQty, 0.5);
  assert.equal(purchase.nextQuantity, 10.5);
  assert.equal(purchase.nextPurchasePrice, 200);

  const validSale = computeStockMutation({
    currentQuantity: 10,
    productUnit: "kg",
    productPurchasePrice: 180,
    productSellingPrice: 210,
    mutationType: "SALE",
    inputQuantity: 2.5,
    inputUnit: "kg",
  });
  assert.equal(validSale.nextQuantity, 7.5);
  assert.equal(validSale.resolvedTotalRevenue, 525);

  assert.throws(
    () =>
      computeStockMutation({
        currentQuantity: 2,
        productUnit: "kg",
        productPurchasePrice: 180,
        productSellingPrice: 210,
        mutationType: "SALE",
        inputQuantity: 3,
        inputUnit: "kg",
      }),
    UnprocessableError
  );
});

test("GEMINI_MODEL defaults to gemini-3.1-flash-lite and GeminiProvider uses one audio call", async () => {
  const prevDb = process.env.DATABASE_URL;
  const prevSecret = process.env.SESSION_SECRET;
  const prevModel = process.env.GEMINI_MODEL;
  process.env.DATABASE_URL = "postgresql://localhost:5432/test";
  process.env.SESSION_SECRET = "test-session-secret-minimum-32-chars";
  delete process.env.GEMINI_MODEL;
  resetEnvCacheForTests();

  const env = getEnv();
  assert.equal(env.GEMINI_MODEL, "gemini-3.1-flash-lite");

  const originalFetch = globalThis.fetch;
  let fetchCalls = 0;
  let requestedUrl = "";
  globalThis.fetch = (async (input: RequestInfo | URL) => {
    fetchCalls++;
    requestedUrl = String(input);
    return new Response(
      JSON.stringify({
        candidates: [
          {
            content: {
              parts: [
                {
                  text: JSON.stringify({
                    transcript: "Aaj 10 kilo aata khareeda, 2000 rupay ka",
                    detectedLanguage: "roman-ur",
                    actions: [
                      {
                        type: "ADD_STOCK",
                        productName: "Aata (Wheat Flour)",
                        quantity: 10,
                        unit: "kg",
                        totalCost: 2000,
                        unitPrice: 200,
                        totalRevenue: null,
                        confidence: 0.96,
                        rawClause: "Aaj 10 kilo aata khareeda, 2000 rupay ka",
                        clarificationReason: null,
                      },
                    ],
                  }),
                },
              ],
            },
          },
        ],
      }),
      { status: 200, headers: { "Content-Type": "application/json" } }
    );
  }) as typeof fetch;

  try {
    const provider = new GeminiProvider("test-key", env.GEMINI_MODEL);
    const result = await provider.processAudioCommand(
      Buffer.from("audio"),
      "audio/webm",
      SAMPLE_HINTS
    );
    assert.equal(fetchCalls, 1);
    assert.ok(requestedUrl.includes("gemini-3.1-flash-lite"));
    assert.equal(result.output.transcript, "Aaj 10 kilo aata khareeda, 2000 rupay ka");
    assert.equal(result.output.actions.length, 1);
    assert.equal(result.output.actions[0]?.type, "ADD_STOCK");
  } finally {
    globalThis.fetch = originalFetch;
    process.env.DATABASE_URL = prevDb;
    if (prevSecret !== undefined) process.env.SESSION_SECRET = prevSecret;
    else delete process.env.SESSION_SECRET;
    if (prevModel !== undefined) process.env.GEMINI_MODEL = prevModel;
    resetEnvCacheForTests();
  }
});

test("429 rate-limit errors fall through cleanly to Web Speech / MockProvider with notice", async () => {
  const prevDb = process.env.DATABASE_URL;
  const prevSecret = process.env.SESSION_SECRET;
  const prevProvider = process.env.VOICE_PROVIDER;
  const prevKey = process.env.GEMINI_API_KEY;
  process.env.DATABASE_URL = "postgresql://localhost:5432/test";
  process.env.SESSION_SECRET = "test-session-secret-minimum-32-chars";
  process.env.VOICE_PROVIDER = "gemini";
  process.env.GEMINI_API_KEY = "test-key";
  resetEnvCacheForTests();

  const originalFetch = globalThis.fetch;
  globalThis.fetch = (async () => {
    return new Response(
      JSON.stringify({
        error: { code: 429, status: "RESOURCE_EXHAUSTED", message: "Quota exceeded" },
      }),
      { status: 429, headers: { "Content-Type": "application/json" } }
    );
  }) as typeof fetch;

  try {
    const audioRes = await processAudioWithFallback(
      Buffer.from("audio"),
      "audio/webm",
      SAMPLE_HINTS
    );
    assert.equal(audioRes.rateLimited, true);
    assert.equal(audioRes.recommendWebSpeech, true);
    assert.equal(audioRes.fallbackUsed, true);
    assert.equal(audioRes.demoMode, true);
    assert.ok(audioRes.fallbackReason?.includes("429"));

    const textRes = await parseWithFallback(
      "10 kilo aata khareeda 2000 ka",
      SAMPLE_HINTS,
      "web-speech"
    );
    assert.equal(textRes.rateLimited, true);
    assert.equal(textRes.fallbackUsed, true);
    assert.equal(textRes.providerUsed, "mock");
    assert.equal(textRes.demoMode, true);
    assert.equal(textRes.parsed.actions[0]?.type, "ADD_STOCK");
  } finally {
    globalThis.fetch = originalFetch;
    process.env.DATABASE_URL = prevDb;
    if (prevSecret !== undefined) process.env.SESSION_SECRET = prevSecret;
    else delete process.env.SESSION_SECRET;
    if (prevProvider !== undefined) process.env.VOICE_PROVIDER = prevProvider;
    else delete process.env.VOICE_PROVIDER;
    if (prevKey !== undefined) process.env.GEMINI_API_KEY = prevKey;
    else delete process.env.GEMINI_API_KEY;
    resetEnvCacheForTests();
  }
});
