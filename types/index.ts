export type VoiceLanguageCode = "URDU" | "ROMAN_URDU" | "ENGLISH" | "AUTO";

export type VoiceActionType =
  | "ADD_STOCK"
  | "RECORD_SALE"
  | "CHECK_STOCK"
  | "SET_LOW_STOCK_THRESHOLD"
  | "UNKNOWN_OR_AMBIGUOUS";

export interface ParsedVoiceAction {
  action: VoiceActionType;
  productName: string | null;
  quantity: number | null;
  unit: string | null;
  totalCost?: number | null;
  totalSellingPrice?: number | null;
  threshold?: number | null;
  transcript: string;
  detectedLanguage: VoiceLanguageCode;
  confidence: number;
  missingFields: string[];
  clarificationPrompt: string | null;
}

export interface ProductCandidateMatch {
  id: string;
  name: string;
  category: string;
  quantity: number;
  unit: string;
  purchaseCost: number;
  sellingPrice: number;
  lowStockThreshold: number;
  matchScore: number;
}

export type ProductResolutionStatus =
  | "EXACT_MATCH"
  | "MULTIPLE_MATCHES"
  | "NOT_FOUND"
  | "NO_PRODUCT_NAME";

export interface VoiceParseResult {
  voiceCommandId: string;
  transcript: string;
  language: VoiceLanguageCode;
  isMock: boolean;
  asrProvider: string;
  parsed: ParsedVoiceAction;
  resolutionStatus: ProductResolutionStatus;
  matchedProduct: ProductCandidateMatch | null;
  candidateProducts: ProductCandidateMatch[];
  requiresConfirmation: boolean;
  canExecuteImmediately: boolean;
  clarificationMessage: string | null;
}

export interface ProductDTO {
  id: string;
  name: string;
  aliases: string[];
  category: string;
  quantity: number;
  unit: string;
  purchaseCost: number;
  sellingPrice: number;
  lowStockThreshold: number;
  isLowStock: boolean;
  isOutOfStock: boolean;
  createdAt: string;
  updatedAt: string;
}

export interface InventoryTransactionDTO {
  id: string;
  productId: string;
  productName: string;
  type: "STOCK_ADDITION" | "SALE";
  quantity: number;
  unit: string;
  totalCost: number | null;
  totalSellingPrice: number | null;
  source: "MANUAL" | "VOICE";
  voiceCommandId: string | null;
  transcript?: string | null;
  createdAt: string;
}

export interface InventorySummaryDTO {
  totalProducts: number;
  totalStockUnits: number;
  lowStockCount: number;
  outOfStockCount: number;
  totalInventoryValue: number;
  recentTransactionsCount: number;
  lowStockProducts: ProductDTO[];
  recentTransactions: InventoryTransactionDTO[];
}

export interface SampleVoiceCommand {
  id: string;
  language: Exclude<VoiceLanguageCode, "AUTO">;
  languageLabel: string;
  transcript: string;
  hint: string;
  actionPreview: string;
}
