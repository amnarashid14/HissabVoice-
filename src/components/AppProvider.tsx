"use client";

import React, {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useState,
} from "react";
import type { UiLang } from "@/lib/i18n";

export interface AuthUser {
  id: string;
  name: string;
  shopName: string;
  email: string;
  preferredLang: string;
}

export interface VoiceStatus {
  provider: "gemini" | "web-speech" | "mock";
  configuredProvider?: "gemini" | "web-speech" | "mock";
  geminiModel?: string;
  demoMode: boolean;
  fallbackReason: string | null;
}

export interface ToastItem {
  id: string;
  type: "success" | "error" | "info";
  message: string;
}

interface AppContextValue {
  user: AuthUser | null;
  loadingUser: boolean;
  voiceStatus: VoiceStatus;
  lang: UiLang;
  setLang: (lang: UiLang) => Promise<void>;
  darkMode: boolean;
  toggleDarkMode: () => void;
  refreshUser: () => Promise<void>;
  setUser: React.Dispatch<React.SetStateAction<AuthUser | null>>;
  pushToast: (type: ToastItem["type"], message: string) => void;
  setVoiceFallbackNotice: (
    reason: string | null,
    demoMode: boolean,
    provider?: "gemini" | "web-speech" | "mock"
  ) => void;
}

const AppContext = createContext<AppContextValue | null>(null);

export function AppProvider({ children }: { children: React.ReactNode }) {
  const [user, setUser] = useState<AuthUser | null>(null);
  const [loadingUser, setLoadingUser] = useState(true);
  const [voiceStatus, setVoiceStatus] = useState<VoiceStatus>({
    provider: "mock",
    demoMode: true,
    fallbackReason: null,
  });
  const [lang, setLangState] = useState<UiLang>("en");
  const [darkMode, setDarkMode] = useState(false);
  const [toasts, setToasts] = useState<ToastItem[]>([]);

  const pushToast = useCallback(
    (type: ToastItem["type"], message: string) => {
      const id = `${Date.now()}-${Math.random().toString(36).slice(2, 7)}`;
      setToasts((prev) => [...prev, { id, type, message }]);
      setTimeout(() => {
        setToasts((prev) => prev.filter((t) => t.id !== id));
      }, 4200);
    },
    []
  );

  const setVoiceFallbackNotice = useCallback(
    (
      reason: string | null,
      demoMode: boolean,
      provider?: "gemini" | "web-speech" | "mock"
    ) => {
      setVoiceStatus((prev) => ({
        ...prev,
        provider: provider ?? prev.provider,
        demoMode,
        fallbackReason: reason,
      }));
    },
    []
  );

  const refreshUser = useCallback(async () => {
    try {
      setLoadingUser(true);
      const res = await fetch("/api/auth/me", { cache: "no-store" });
      if (!res.ok) {
        setUser(null);
        return;
      }
      const data = (await res.json()) as {
        user: AuthUser | null;
        voiceStatus?: VoiceStatus;
      };
      setUser(data.user);
      if (data.user?.preferredLang === "ur") {
        setLangState("ur");
      }
      if (data.voiceStatus) {
        setVoiceStatus(data.voiceStatus);
      }
    } catch {
      setUser(null);
    } finally {
      setLoadingUser(false);
    }
  }, []);

  useEffect(() => {
    void refreshUser();
    const savedDark = window.localStorage.getItem("hisaab_dark") === "true";
    setDarkMode(savedDark);
    document.documentElement.classList.toggle("dark", savedDark);
  }, [refreshUser]);

  const toggleDarkMode = useCallback(() => {
    setDarkMode((prev) => {
      const next = !prev;
      window.localStorage.setItem("hisaab_dark", String(next));
      document.documentElement.classList.toggle("dark", next);
      return next;
    });
  }, []);

  const setLang = useCallback(
    async (nextLang: UiLang) => {
      setLangState(nextLang);
      if (user) {
        try {
          await fetch("/api/auth/me", {
            method: "PATCH",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ preferredLang: nextLang }),
          });
        } catch {
          // Local state already updated
        }
      }
    },
    [user]
  );

  return (
    <AppContext.Provider
      value={{
        user,
        loadingUser,
        voiceStatus,
        lang,
        setLang,
        darkMode,
        toggleDarkMode,
        refreshUser,
        setUser,
        pushToast,
        setVoiceFallbackNotice,
      }}
    >
      <div dir={lang === "ur" ? "rtl" : "ltr"} className="min-h-screen">
        {children}
      </div>

      {/* Accessible toast container */}
      <div
        aria-live="polite"
        className="fixed top-4 right-4 left-4 z-50 mx-auto flex max-w-md flex-col gap-2 pointer-events-none"
      >
        {toasts.map((toast) => {
          const styleMap = {
            success:
              "bg-[var(--success)] text-white border-transparent",
            error:
              "bg-[var(--coral)] text-white border-transparent",
            info:
              "bg-[var(--primary)] text-white border-transparent",
          };
          return (
            <div
              key={toast.id}
              role="status"
              className={`pointer-events-auto rounded-2xl px-4 py-3 text-sm font-medium shadow-lg transition-all ${styleMap[toast.type]}`}
            >
              {toast.message}
            </div>
          );
        })}
      </div>
    </AppContext.Provider>
  );
}

export function useApp(): AppContextValue {
  const ctx = useContext(AppContext);
  if (!ctx) {
    throw new Error("useApp must be used inside AppProvider");
  }
  return ctx;
}
