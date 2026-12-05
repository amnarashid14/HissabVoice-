import { TransactionType } from "@prisma/client";
import { prisma } from "../prisma";
import { roundCurrency } from "../units";
import {
  serializeTransaction,
  type SerializedTransaction,
} from "./inventory-service";
import { serializeProduct, type SerializedProduct } from "./product-service";

export interface DashboardSummary {
  totalProducts: number;
  lowStockCount: number;
  lowStockProducts: SerializedProduct[];
  inventoryCostValue: number;
  inventoryRetailValue: number;
  todaySalesTotal: number;
  todaySalesCount: number;
  todayPurchasesTotal: number;
  todayPurchasesCount: number;
  todayEstimatedProfit: number;
  recentTransactions: SerializedTransaction[];
}

export async function getDashboardSummary(
  userId: string
): Promise<DashboardSummary> {
  const startOfToday = new Date();
  startOfToday.setHours(0, 0, 0, 0);

  const [products, todayTxs, recentTxs] = await Promise.all([
    prisma.product.findMany({
      where: { userId },
      orderBy: { name: "asc" },
    }),
    prisma.inventoryTransaction.findMany({
      where: {
        userId,
        createdAt: { gte: startOfToday },
      },
      include: {
        product: {
          select: { purchasePrice: true, sellingPrice: true },
        },
      },
    }),
    prisma.inventoryTransaction.findMany({
      where: { userId },
      include: {
        product: {
          select: { name: true, unit: true },
        },
      },
      orderBy: { createdAt: "desc" },
      take: 8,
    }),
  ]);

  const serializedProducts = products.map(serializeProduct);
  const lowStockProducts = serializedProducts.filter((p) => p.isLowStock);

  let inventoryCostValue = 0;
  let inventoryRetailValue = 0;
  for (const p of serializedProducts) {
    inventoryCostValue += p.quantity * p.purchasePrice;
    inventoryRetailValue += p.quantity * p.sellingPrice;
  }

  let todaySalesTotal = 0;
  let todaySalesCount = 0;
  let todayPurchasesTotal = 0;
  let todayPurchasesCount = 0;
  let todayCostOfGoodsSold = 0;

  for (const tx of todayTxs) {
    const qty = Number(tx.quantity);
    if (tx.type === TransactionType.SALE) {
      todaySalesCount++;
      const rev =
        tx.totalRevenue !== null
          ? Number(tx.totalRevenue)
          : qty * Number(tx.product.sellingPrice);
      todaySalesTotal += rev;
      todayCostOfGoodsSold += qty * Number(tx.product.purchasePrice);
    } else if (tx.type === TransactionType.PURCHASE) {
      todayPurchasesCount++;
      const cost =
        tx.totalCost !== null
          ? Number(tx.totalCost)
          : qty * Number(tx.product.purchasePrice);
      todayPurchasesTotal += cost;
    }
  }

  const todayEstimatedProfit = roundCurrency(
    todaySalesTotal - todayCostOfGoodsSold
  );

  return {
    totalProducts: serializedProducts.length,
    lowStockCount: lowStockProducts.length,
    lowStockProducts,
    inventoryCostValue: roundCurrency(inventoryCostValue),
    inventoryRetailValue: roundCurrency(inventoryRetailValue),
    todaySalesTotal: roundCurrency(todaySalesTotal),
    todaySalesCount,
    todayPurchasesTotal: roundCurrency(todayPurchasesTotal),
    todayPurchasesCount,
    todayEstimatedProfit,
    recentTransactions: recentTxs.map(serializeTransaction),
  };
}
