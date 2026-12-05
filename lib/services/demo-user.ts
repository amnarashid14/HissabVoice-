import bcrypt from "bcryptjs";
import { prisma } from "@/lib/prisma";

const DEFAULT_DEMO_EMAIL = process.env.DEMO_USER_EMAIL || "demo@bolstock.local";

/**
 * Resolves the active vendor account for single-shop demo and API operations.
 * Creates a default vendor account only if no user exists yet.
 */
export async function getActiveVendorUser() {
  const existing = await prisma.user.findUnique({
    where: { email: DEFAULT_DEMO_EMAIL },
  });

  if (existing) {
    return existing;
  }

  const firstUser = await prisma.user.findFirst({
    orderBy: { createdAt: "asc" },
  });

  if (firstUser) {
    return firstUser;
  }

  const passwordHash = await bcrypt.hash("bolstock-demo-local", 10);

  return prisma.user.create({
    data: {
      name: "Bismillah Kiryana & General Store",
      email: DEFAULT_DEMO_EMAIL,
      passwordHash,
    },
  });
}
