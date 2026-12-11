import type { Metadata, Viewport } from "next";
import { AppShell } from "@/components/AppShell";
import { LangProvider } from "@/lib/lang-context";
import "./globals.css";

export const metadata: Metadata = {
  title: "HissabVoice — دکان کا آسان حساب",
  description: "بول کر انوینٹری، فروخت اور روزانہ حساب سنبھالیں۔",
  manifest: "/manifest.json",
  applicationName: "HissabVoice",
  appleWebApp: { capable: true, title: "HissabVoice", statusBarStyle: "default" },
  icons: { icon: [{ url: "/icon-192.png", sizes: "192x192", type: "image/png" }], apple: "/icon-192.png" },
};

export const viewport: Viewport = {
  width: "device-width",
  initialScale: 1,
  themeColor: "#126B61",
};

export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return (
    <html lang="ur" dir="rtl" data-scroll-behavior="smooth">
      {/* suppressHydrationWarning silences Grammarly/LastPass browser-extension attribute injection */}
      <body suppressHydrationWarning>
        <LangProvider>
          <AppShell>{children}</AppShell>
        </LangProvider>
      </body>
    </html>
  );
}
