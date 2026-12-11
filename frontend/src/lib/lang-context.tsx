"use client";

import { createContext, ReactNode, useCallback, useContext, useEffect, useState } from "react";
import { Lang, T, ti } from "./i18n";

type LangContextValue = {
  lang: Lang;
  setLang: (l: Lang) => void;
  t: (key: string) => string;
  ti: (key: string, vars: Record<string, string | number>) => string;
};

const LangContext = createContext<LangContextValue | null>(null);

const LS_KEY = "hv_lang";

export function LangProvider({ children }: { children: ReactNode }) {
  const [lang, setLangState] = useState<Lang>("ur");

  /* Read persisted preference once on mount */
  useEffect(() => {
    const stored = typeof window !== "undefined" ? localStorage.getItem(LS_KEY) : null;
    if (stored === "ur" || stored === "en" || stored === "ro") setLangState(stored);
  }, []);

  const setLang = useCallback((l: Lang) => {
    setLangState(l);
    if (typeof window !== "undefined") localStorage.setItem(LS_KEY, l);
  }, []);

  const t = useCallback(
    (key: string): string => T[key]?.[lang] ?? T[key]?.["en"] ?? key,
    [lang],
  );

  const tWithVars = useCallback(
    (key: string, vars: Record<string, string | number>): string => ti(t(key), vars),
    [t],
  );

  return (
    <LangContext.Provider value={{ lang, setLang, t, ti: tWithVars }}>
      {children}
    </LangContext.Provider>
  );
}

export function useLang(): LangContextValue {
  const ctx = useContext(LangContext);
  if (!ctx) throw new Error("useLang must be used inside LangProvider");
  return ctx;
}
