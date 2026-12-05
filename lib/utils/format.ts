import { BRAND_CONFIG } from "@/config/brand";

export function formatCurrency(amount: number | null | undefined): string {
  if (amount === null || amount === undefined || Number.isNaN(amount)) {
    return `${BRAND_CONFIG.currencySymbol} 0`;
  }
  return `${BRAND_CONFIG.currencySymbol} ${Math.round(amount).toLocaleString("en-PK")}`;
}

export function formatQuantity(quantity: number, unit: string): string {
  const formatted = Number.isInteger(quantity)
    ? quantity.toString()
    : Number(quantity.toFixed(2)).toString();
  return `${formatted} ${unit}`;
}

export function formatRelativeTime(dateInput: string | Date): string {
  const date = typeof dateInput === "string" ? new Date(dateInput) : dateInput;
  const diffMs = Date.now() - date.getTime();
  const diffMin = Math.floor(diffMs / 60000);

  if (diffMin < 1) return "Just now";
  if (diffMin < 60) return `${diffMin}m ago`;

  const diffHours = Math.floor(diffMin / 60);
  if (diffHours < 24) return `${diffHours}h ago`;

  const diffDays = Math.floor(diffHours / 24);
  if (diffDays < 7) return `${diffDays}d ago`;

  return date.toLocaleDateString("en-PK", {
    day: "numeric",
    month: "short",
  });
}

export function containsUrduScript(text: string): boolean {
  return /[\u0600-\u06FF]/.test(text);
}
