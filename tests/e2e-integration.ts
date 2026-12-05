import assert from "node:assert/strict";
import { ConflictError, UnprocessableError } from "../src/lib/errors";
import { prisma } from "../src/lib/prisma";
import { getDashboardSummary } from "../src/lib/services/dashboard-service";
import {
  cancelVoiceCommand,
  confirmVoiceCommand,
  parseAndCreateVoiceCommand,
} from "../src/lib/services/voice-service";

async function runServiceE2E() {
  const user = await prisma.user.findUnique({
    where: { email: "vendor@hisaab.pk" },
  });
  assert.ok(user, "Seeded demo user vendor@hisaab.pk must exist");

  // 1. Verify seeded low-stock alert
  const initialSummary = await getDashboardSummary(user.id);
  assert.ok(
    initialSummary.lowStockCount >= 1,
    "Seeded inventory must include at least one low-stock alert"
  );

  // 2. Demo flow step 1: "Aaj 10 kilo aata khareeda, 2000 rupay ka"
  const aataBefore = await prisma.product.findFirstOrThrow({
    where: { userId: user.id, name: "Aata (Wheat Flour)" },
  });
  const parse1 = await parseAndCreateVoiceCommand(
    user.id,
    "Aaj 10 kilo aata khareeda, 2000 rupay ka"
  );
  assert.equal(parse1.actions.length, 1);
  assert.equal(parse1.actions[0]?.type, "ADD_STOCK");
  assert.equal(parse1.actions[0]?.matchedProduct?.id, aataBefore.id);

  const confirm1 = await confirmVoiceCommand(user.id, {
    voiceCommandId: parse1.voiceCommandId,
    actions: [
      {
        actionId: parse1.actions[0]!.actionId,
        type: "ADD_STOCK",
        productId: aataBefore.id,
        quantity: 10,
        unit: "kg",
        totalCost: 2000,
      },
    ],
  });
  assert.equal(confirm1.status, "CONFIRMED");
  assert.equal(confirm1.createdTransactions.length, 1);
  assert.equal(confirm1.createdTransactions[0]?.source, "VOICE");
  assert.equal(
    confirm1.createdTransactions[0]?.voiceCommandId,
    parse1.voiceCommandId
  );

  const aataAfter1 = await prisma.product.findUniqueOrThrow({
    where: { id: aataBefore.id },
  });
  assert.equal(Number(aataAfter1.quantity), Number(aataBefore.quantity) + 10);

  // 3. Idempotency check: confirming the same voiceCommandId twice must fail with ConflictError
  await assert.rejects(
    () =>
      confirmVoiceCommand(user.id, {
        voiceCommandId: parse1.voiceCommandId,
        actions: [
          {
            actionId: parse1.actions[0]!.actionId,
            type: "ADD_STOCK",
            productId: aataBefore.id,
            quantity: 10,
            unit: "kg",
            totalCost: 2000,
          },
        ],
      }),
    ConflictError
  );

  // 4. Demo flow step 2: "Mere paas kitna aata baqi hai?"
  const checkRes = await parseAndCreateVoiceCommand(
    user.id,
    "Mere paas kitna aata baqi hai?"
  );
  assert.equal(checkRes.requiresConfirmation, false);
  assert.equal(checkRes.stockChecks.length, 1);
  assert.equal(checkRes.stockChecks[0]?.quantity, Number(aataAfter1.quantity));
  assert.ok(checkRes.stockChecks[0]?.spokenTextEn.includes("Aata"));

  // 5. Demo flow step 3: Multi-item dictation in one go
  const multi = await parseAndCreateVoiceCommand(
    user.id,
    "10 kilo aata khareeda 2000 ka, 5 cheeni bik gayi, doodh 3 litre bechay"
  );
  assert.equal(multi.actions.length, 3);
  assert.ok(multi.actions.every((a) => a.matchedProduct !== null));

  const cheeniBefore = await prisma.product.findUniqueOrThrow({
    where: { id: multi.actions[1]!.matchedProduct!.id },
  });
  const doodhBefore = await prisma.product.findUniqueOrThrow({
    where: { id: multi.actions[2]!.matchedProduct!.id },
  });

  const confirmMulti = await confirmVoiceCommand(user.id, {
    voiceCommandId: multi.voiceCommandId,
    actions: multi.actions.map((a) => ({
      actionId: a.actionId,
      type: a.type === "ADD_STOCK" ? "ADD_STOCK" : "RECORD_SALE",
      productId: a.matchedProduct!.id,
      quantity: a.quantity!,
      unit: a.unit!,
      totalCost: a.totalCost ?? null,
      totalRevenue: a.totalRevenue ?? null,
    })),
  });
  assert.equal(confirmMulti.createdTransactions.length, 3);

  const cheeniAfter = await prisma.product.findUniqueOrThrow({
    where: { id: cheeniBefore.id },
  });
  const doodhAfter = await prisma.product.findUniqueOrThrow({
    where: { id: doodhBefore.id },
  });
  assert.equal(Number(cheeniAfter.quantity), Number(cheeniBefore.quantity) - 5);
  assert.equal(Number(doodhAfter.quantity), Number(doodhBefore.quantity) - 3);

  // 6. Negative-stock rollback test inside $transaction
  const badCmd = await parseAndCreateVoiceCommand(
    user.id,
    "1 kilo aata khareeda 200 ka, 9999 kilo cheeni bik gayi"
  );
  const aataPreRollback = await prisma.product.findUniqueOrThrow({
    where: { id: aataBefore.id },
  });
  await assert.rejects(
    () =>
      confirmVoiceCommand(user.id, {
        voiceCommandId: badCmd.voiceCommandId,
        actions: badCmd.actions.map((a) => ({
          actionId: a.actionId,
          type: a.type === "ADD_STOCK" ? "ADD_STOCK" : "RECORD_SALE",
          productId: a.matchedProduct!.id,
          quantity: a.quantity!,
          unit: a.unit!,
        })),
      }),
    UnprocessableError
  );
  const aataPostRollback = await prisma.product.findUniqueOrThrow({
    where: { id: aataBefore.id },
  });
  assert.equal(
    Number(aataPostRollback.quantity),
    Number(aataPreRollback.quantity),
    "Transaction rollback must leave first item unchanged"
  );

  // Cancel the rejected pending command
  const cancelled = await cancelVoiceCommand(user.id, badCmd.voiceCommandId);
  assert.equal(cancelled.status, "CANCELLED");

  console.log("ALL E2E SERVICE + PRISMA TRANSACTION TESTS PASSED!");
}

runServiceE2E()
  .catch((err) => {
    console.error("E2E test failed:", err);
    process.exit(1);
  })
  .finally(async () => {
    await prisma.$disconnect();
  });
