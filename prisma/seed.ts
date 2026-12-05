import { PrismaClient, TransactionSource, TransactionType } from "@prisma/client";
import bcrypt from "bcrypt";

const prisma = new PrismaClient();

async function main() {
  const demoEmail = "vendor@hisaab.pk";
  const passwordHash = await bcrypt.hash("hisaab123", 10);

  const user = await prisma.user.upsert({
    where: { email: demoEmail },
    update: {},
    create: {
      name: "Tariq Mehmood",
      shopName: "Tariq Kiryana & General Store",
      email: demoEmail,
      passwordHash,
      preferredLang: "en",
    },
  });

  const sampleProducts = [
    {
      name: "Aata (Wheat Flour)",
      aliases: ["aata", "atta", "flour", "wheat flour", "آٹا"],
      category: "Staples",
      quantity: 25,
      unit: "kg",
      purchasePrice: 185,
      sellingPrice: 210,
      lowStockThreshold: 10,
    },
    {
      name: "Cheeni (Sugar)",
      aliases: ["cheeni", "chini", "sugar", "چینی"],
      category: "Staples",
      quantity: 18,
      unit: "kg",
      purchasePrice: 145,
      sellingPrice: 165,
      lowStockThreshold: 8,
    },
    {
      name: "Taza Doodh (Milk)",
      aliases: ["doodh", "dudh", "milk", "دودھ"],
      category: "Dairy",
      quantity: 14,
      unit: "litre",
      purchasePrice: 190,
      sellingPrice: 220,
      lowStockThreshold: 6,
    },
    {
      name: "Anday (Eggs)",
      aliases: ["anday", "anda", "egg", "eggs", "انڈے"],
      category: "Dairy",
      quantity: 3, // Intentionally low stock! (threshold 5 dozen)
      unit: "dozen",
      purchasePrice: 290,
      sellingPrice: 330,
      lowStockThreshold: 5,
    },
    {
      name: "Basmati Chawal (Rice)",
      aliases: ["chawal", "rice", "basmati", "چاول"],
      category: "Staples",
      quantity: 30,
      unit: "kg",
      purchasePrice: 280,
      sellingPrice: 320,
      lowStockThreshold: 10,
    },
    {
      name: "Cooking Oil",
      aliases: ["tel", "oil", "cooking oil", "تیل"],
      category: "Oils & Ghee",
      quantity: 4, // Intentionally low stock! (threshold 6 bottle)
      unit: "bottle",
      purchasePrice: 510,
      sellingPrice: 560,
      lowStockThreshold: 6,
    },
    {
      name: "Daal Masoor",
      aliases: ["daal masoor", "masoor", "daal", "دال مسور"],
      category: "Pulses",
      quantity: 12,
      unit: "kg",
      purchasePrice: 260,
      sellingPrice: 300,
      lowStockThreshold: 5,
    },
    {
      name: "Daal Chana",
      aliases: ["daal chana", "chana", "دال چنا"],
      category: "Pulses",
      quantity: 15,
      unit: "kg",
      purchasePrice: 240,
      sellingPrice: 280,
      lowStockThreshold: 5,
    },
    {
      name: "Chai Patti (Tea)",
      aliases: ["chai", "patti", "tea", "چائے", "پتی"],
      category: "Beverages",
      quantity: 20,
      unit: "packet",
      purchasePrice: 390,
      sellingPrice: 440,
      lowStockThreshold: 6,
    },
    {
      name: "Tamatar (Tomatoes)",
      aliases: ["tamatar", "tomato", "tomatoes", "ٹماٹر"],
      category: "Vegetables",
      quantity: 2.5, // Intentionally low stock! (threshold 5 kg)
      unit: "kg",
      purchasePrice: 120,
      sellingPrice: 160,
      lowStockThreshold: 5,
    },
    {
      name: "Namak (Salt)",
      aliases: ["namak", "salt", "نمک"],
      category: "Spices",
      quantity: 24,
      unit: "packet",
      purchasePrice: 45,
      sellingPrice: 60,
      lowStockThreshold: 8,
    },
  ];

  const productMap = new Map<string, string>();
  for (const item of sampleProducts) {
    const product = await prisma.product.upsert({
      where: {
        userId_name: {
          userId: user.id,
          name: item.name,
        },
      },
      update: {},
      create: {
        userId: user.id,
        ...item,
      },
    });
    productMap.set(item.name, product.id);
  }

  // Only seed sample transactions if none exist yet for the demo user
  const existingTxCount = await prisma.inventoryTransaction.count({
    where: { userId: user.id },
  });

  if (existingTxCount === 0) {
    const aataId = productMap.get("Aata (Wheat Flour)");
    const cheeniId = productMap.get("Cheeni (Sugar)");
    const doodhId = productMap.get("Taza Doodh (Milk)");
    const andayId = productMap.get("Anday (Eggs)");

    if (aataId && cheeniId && doodhId && andayId) {
      await prisma.inventoryTransaction.createMany({
        data: [
          {
            userId: user.id,
            productId: aataId,
            type: TransactionType.PURCHASE,
            quantity: 20,
            unit: "kg",
            totalCost: 3700,
            source: TransactionSource.MANUAL,
            note: "Morning wholesale stock",
          },
          {
            userId: user.id,
            productId: cheeniId,
            type: TransactionType.SALE,
            quantity: 4,
            unit: "kg",
            totalRevenue: 660,
            source: TransactionSource.MANUAL,
            note: "Walk-in customer",
          },
          {
            userId: user.id,
            productId: doodhId,
            type: TransactionType.SALE,
            quantity: 5,
            unit: "litre",
            totalRevenue: 1100,
            source: TransactionSource.MANUAL,
            note: "Morning dairy sales",
          },
          {
            userId: user.id,
            productId: andayId,
            type: TransactionType.SALE,
            quantity: 2,
            unit: "dozen",
            totalRevenue: 660,
            source: TransactionSource.MANUAL,
            note: "Breakfast rush",
          },
        ],
      });
    }
  }

  console.log("Seeded Hisaab Voice demo account:", demoEmail);
}

main()
  .catch((err) => {
    console.error("Seed failed:", err);
    process.exit(1);
  })
  .finally(async () => {
    await prisma.$disconnect();
  });
