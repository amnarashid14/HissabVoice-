import { Product } from "@prisma/client";
import { ProductCandidateMatch, ProductResolutionStatus } from "@/types";

function normalizeTerm(text: string): string {
  return text
    .toLowerCase()
    .replace(/[^\p{L}\p{N}\s]/gu, " ")
    .replace(/\s+/g, " ")
    .trim();
}

function toCandidate(product: Product, matchScore: number): ProductCandidateMatch {
  return {
    id: product.id,
    name: product.name,
    category: product.category,
    quantity: product.quantity,
    unit: product.unit,
    purchaseCost: product.purchaseCost,
    sellingPrice: product.sellingPrice,
    lowStockThreshold: product.lowStockThreshold,
    matchScore,
  };
}

/**
 * Matches a spoken/parsed product phrase against the vendor's catalog (name + multilingual aliases).
 * Never auto-selects when multiple products match with similar confidence.
 */
export function resolveProductCandidates(
  spokenName: string | null,
  products: Product[]
): {
  status: ProductResolutionStatus;
  matchedProduct: ProductCandidateMatch | null;
  candidateProducts: ProductCandidateMatch[];
} {
  if (!spokenName || !spokenName.trim()) {
    return {
      status: "NO_PRODUCT_NAME",
      matchedProduct: null,
      candidateProducts: [],
    };
  }

  const query = normalizeTerm(spokenName);
  const queryWords = query.split(" ").filter(Boolean);

  const scored: ProductCandidateMatch[] = [];

  for (const product of products) {
    const searchableTerms = [product.name, ...product.aliases].map(normalizeTerm);
    let bestScore = 0;

    for (const term of searchableTerms) {
      if (!term) continue;

      if (term === query) {
        bestScore = Math.max(bestScore, 1.0);
        continue;
      }

      // Exact match against any individual word in the product name/alias (e.g. "oil" -> "Cooking Oil")
      const termWords = term.split(" ").filter(Boolean);
      if (queryWords.length === 1 && termWords.includes(queryWords[0])) {
        bestScore = Math.max(bestScore, 0.92);
        continue;
      }

      if (term.includes(query) || query.includes(term)) {
        bestScore = Math.max(bestScore, 0.85);
        continue;
      }

      // Word overlap score
      const overlap = queryWords.filter((w) =>
        termWords.some((tw) => tw.includes(w) || w.includes(tw))
      ).length;
      if (overlap > 0) {
        const ratio = overlap / Math.max(queryWords.length, termWords.length);
        bestScore = Math.max(bestScore, 0.55 + ratio * 0.25);
      }
    }

    if (bestScore >= 0.55) {
      scored.push(toCandidate(product, Number(bestScore.toFixed(2))));
    }
  }

  scored.sort((a, b) => b.matchScore - a.matchScore);

  if (scored.length === 0) {
    return {
      status: "NOT_FOUND",
      matchedProduct: null,
      candidateProducts: [],
    };
  }

  if (scored.length === 1) {
    return {
      status: "EXACT_MATCH",
      matchedProduct: scored[0],
      candidateProducts: scored,
    };
  }

  // If top score is clearly exact (1.0) and second is noticeably lower, treat as exact match.
  if (scored[0].matchScore >= 0.92 && scored[0].matchScore - scored[1].matchScore >= 0.15) {
    return {
      status: "EXACT_MATCH",
      matchedProduct: scored[0],
      candidateProducts: scored.slice(0, 5),
    };
  }

  // Multiple ambiguous candidates: do not silently pick one!
  return {
    status: "MULTIPLE_MATCHES",
    matchedProduct: null,
    candidateProducts: scored.slice(0, 5),
  };
}
