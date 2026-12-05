import bcrypt from "bcryptjs";
import { PrismaClient } from "@prisma/client";

const prisma = new PrismaClient();

async function main() {
  const email = process.env.DEMO_USER_EMAIL || "demo@bolstock.local";
  const passwordHash = await bcrypt.hash("bolstock-demo-local", 10);

  const user = await prisma.user.upsert({
    where: { email },
    update: {
      name: "Bismillah Kiryana & General Store",
    },
    create: {
      name: "Bismillah Kiryana & General Store",
      email,
      passwordHash,
    },
  });

  const existingProductsCount = await prisma.product.count({
    where: { userId: user.id },
  });

  if (existingProductsCount > 0) {
    console.log(
      `Seed skipped: ${existingProductsCount} products already exist for ${user.email}.`
    );
    return;
  }

  const sampleProducts = [
    {
      name: "Aata (Chakki Flour)",
      aliases: ["aata", "atta", "flour", "آٹا", "chakki aata"],
      category: "Grains & Flour",
      quantity: 25,
      unit: "kg",
      purchaseCost: 180,
      sellingPrice: 205,
      lowStockThreshold: 10,
    },
    {
      name: "Cheeni (Sugar)",
      aliases: ["cheeni", "chini", "sugar", "چینی"],
      category: "Staples",
      quantity: 18,
      unit: "packet",
      purchaseCost: 155,
      sellingPrice: 175,
      lowStockThreshold: 8,
    },
    {
      name: "Cooking Oil (1L)",
      aliases: ["oil", "cooking oil", "tel", "تیل", "کوکنگ آئل"],
      category: "Oils & Ghee",
      quantity: 4,
      unit: "bottle",
      purchaseCost: 245,
      sellingPrice: 280,
      lowStockThreshold: 6,
    },
    {
      name: "Basmati Chawal (Rice)",
      aliases: ["chawal", "rice", "basmati", "چاول"],
      category: "Grains & Flour",
      quantity: 32,
      unit: "kg",
      purchaseCost: 290,
      sellingPrice: 340,
      lowStockThreshold: 10,
    },
    {
      name: "Anday (Farm Eggs)",
      aliases: ["anday", "anda", "eggs", "egg", "انڈے", "انڈا"],
      category: "Dairy & Eggs",
      quantity: 3,
      unit: "dozen",
      purchaseCost: 310,
      sellingPrice: 350,
      lowStockThreshold: 5,
    },
    {
      name: "Tapal Chai (Tea Pack)",
      aliases: ["chai", "tea", "tapal", "چائے"],
      category: "Beverages",
      quantity: 12,
      unit: "packet",
      purchaseCost: 420,
      sellingPrice: 465,
      lowStockThreshold: 5,
    },
    {
      name: "Daal Masoor",
      aliases: ["daal", "masoor", "dal", "lentils", "دال", "مسور"],
      category: "Pulses",
      quantity: 15,
      unit: "kg",
      purchaseCost: 320,
      sellingPrice: 360,
      lowStockThreshold: 6,
    },
    {
      name: "Fresh Milk (Doodh)",
      aliases: ["doodh", "milk", "دودھ"],
      category: "Dairy & Eggs",
      quantity: 2,
      unit: "liter",
      purchaseCost: 200,
      sellingPrice: 230,
      lowStockThreshold: 6,
    },
    {
      name: "Sabzi Masala Pack",
      aliases: ["masala", "spices", "مصالحہ"],
      category: "Spices",
      quantity: 20,
      unit: "packet",
      purchaseCost: 85,
      sellingPrice: 110,
      lowStockThreshold: 8,
    },
  ];

  const createdProducts = [];
  for (const item of sampleProducts) {
    const product = await prisma.product.create({
      data: {
        ...item,
        userId: user.id,
      },
    });
    createdProducts.push(product);
  }

  const aata = createdProducts.find((p) => p.name.startsWith("Aata"));
  const cheeni = createdProducts.find((p) => p.name.startsWith("Cheeni"));
  const oil = createdProducts.find((p) => p.name.startsWith("Cooking Oil"));
  const anday = createdProducts.find((p) => p.name.startsWith("Anday"));

  const now = Date.now();
  const sampleVoiceCmd = await prisma.voiceCommand.create({
    data: {
      originalTranscript: "Cheeni ke 4 packet bik gaye",
      language: "ROMAN_URDU",
      parsedAction: {
        action: "RECORD_SALE",
        productName: "Cheeni",
        quantity: 4,
        unit: "packet",
      },
      status: "CONFIRMED",
      asrProvider: "mock-demo",
      isMock: true,
      userId: user.id,
      createdAt: new Date(now - 3 * 60 * 60 * 1000),
    },
  });

  if (aata) {
    await prisma.inventoryTransaction.create({
      data: {
        productId: aata.id,
        type: "STOCK_ADDITION",
        quantity: 25,
        unit: "kg",
        totalCost: 4500,
        source: "MANUAL",
        createdAt: new Date(now - 24 * 60 * 60 * 1000),
      },
    });
  }

  if (cheeni) {
    await prisma.inventoryTransaction.create({
      data: {
        productId: cheeni.id,
        type: "SALE",
        quantity: 4,
        unit: "packet",
        totalSellingPrice: 700,
        source: "VOICE",
        voiceCommandId: sampleVoiceCmd.id,
        createdAt: new Date(now - 3 * 60 * 60 * 1000),
      },
    });
  }

  if (oil) {
    await prisma.inventoryTransaction.create({
      data: {
        productId: oil.id,
        type: "SALE",
        quantity: 3,
        unit: "bottle",
        totalSellingPrice: 840,
        source: "MANUAL",
        createdAt: new Date(now - 5 * 60 * 60 * 1000),
      },
    });
  }

  if (anday) {
    await prisma.inventoryTransaction.create({
      data: {
        productId: anday.id,
        type: "SALE",
        quantity: 2,
        unit: "dozen",
        totalSellingPrice: 700,
        source: "MANUAL",
        createdAt: new Date(now - 8 * 60 * 60 * 1000),
      },
    });
  }

  console.log(
    `Seeded ${createdProducts.length} products and initial transactions for ${user.email}.`
  );
}

main()
  .catch((err) => {
    console.error("Seed failed:", err);
    process.exit(1);
  })
  .finally(async () => {
    await prisma.$disconnect();
  });
