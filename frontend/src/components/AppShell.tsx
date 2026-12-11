"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { BarChart3, Boxes, Globe, Home, LogOut, ReceiptText, UserRound } from "lucide-react";
import { FormEvent, ReactNode, createContext, useContext, useEffect, useMemo, useState } from "react";
import { api, Business, Membership, User } from "@/lib/api";
import { useLang } from "@/lib/lang-context";
import { LANG_LABELS, Lang } from "@/lib/i18n";

type SessionContextValue = {
  user: User | null;
  memberships: Membership[];
  business: Business | null;
  role: Membership["role"] | null;
  refreshBusiness: () => Promise<void>;
};

const SessionContext = createContext<SessionContextValue | null>(null);
export function useSession() {
  const value = useContext(SessionContext);
  if (!value) throw new Error("useSession must be used inside AppShell");
  return value;
}

const NAV_HREFS = ["/", "/inventory", "/sales", "/reports"] as const;

const PAGE_KEYS: Record<string, string> = {
  "/":          "page_home",
  "/inventory": "page_inventory",
  "/sales":     "page_sales",
  "/reports":   "page_reports",
  "/profile":   "page_profile",
  "/voice":     "page_voice",
};

const NAV_KEYS: Record<string, string> = {
  "/":          "nav_home",
  "/inventory": "nav_inventory",
  "/sales":     "nav_sales",
  "/reports":   "nav_reports",
};

/** Map language → html attributes */
const LANG_DIR: Record<Lang, "rtl" | "ltr"> = { ur: "rtl", en: "ltr", ro: "ltr" };
const LANG_CODE: Record<Lang, string>        = { ur: "ur",  en: "en",  ro: "ur"  };

export function AppShell({ children }: { children: ReactNode }) {
  const pathname = usePathname();
  const router = useRouter();
  const { lang, setLang, t } = useLang();

  const [user, setUser] = useState<User | null>(null);
  const [memberships, setMemberships] = useState<Membership[]>([]);
  const [business, setBusiness] = useState<Business | null>(null);
  const [online, setOnline] = useState(true);
  const [loading, setLoading] = useState(true);
  const [businessChoice, setBusinessChoice] = useState("");

  /* Apply dir + lang to <html> whenever language changes */
  useEffect(() => {
    const html = document.documentElement;
    html.setAttribute("dir",  LANG_DIR[lang]);
    html.setAttribute("lang", LANG_CODE[lang]);
    /* swap body font: Nastaliq for Urdu script, Inter for LTR */
    document.body.style.fontFamily =
      lang === "ur"
        ? '"Noto Nastaliq Urdu", "Inter", system-ui, sans-serif'
        : '"Inter", system-ui, sans-serif';
  }, [lang]);

  const refreshBusiness = async () => {
    const choices = await api<Membership[]>("/businesses");
    setMemberships(choices);
    if (!choices.length) { setBusiness(null); return; }
    const remembered = sessionStorage.getItem("hv_business");
    const selected = choices.find((c) => c.business.id === remembered) ?? choices[0];
    sessionStorage.setItem("hv_business", selected.business.id);
    setBusiness(selected.business);
    setBusinessChoice(selected.business.id);
  };

  useEffect(() => {
    const connectivity = () => setOnline(navigator.onLine);
    connectivity();
    window.addEventListener("online", connectivity);
    window.addEventListener("offline", connectivity);
    if ("serviceWorker" in navigator) navigator.serviceWorker.register("/sw.js").catch(() => undefined);
    return () => {
      window.removeEventListener("online", connectivity);
      window.removeEventListener("offline", connectivity);
    };
  }, []);

  useEffect(() => {
    if (pathname === "/login") { setLoading(false); return; }
    if (!sessionStorage.getItem("hv_access")) { router.replace("/login"); setLoading(false); return; }
    let active = true;
    Promise.all([api<User>("/auth/me"), api<Membership[]>("/businesses")])
      .then(([currentUser, choices]) => {
        if (!active) return;
        setUser(currentUser);
        setMemberships(choices);
        const remembered = sessionStorage.getItem("hv_business");
        const selected = choices.find((item) => item.business.id === remembered) ?? choices[0];
        if (selected) {
          sessionStorage.setItem("hv_business", selected.business.id);
          setBusiness(selected.business);
          setBusinessChoice(selected.business.id);
        }
      })
      .catch(() => { sessionStorage.clear(); router.replace("/login"); })
      .finally(() => active && setLoading(false));
    return () => { active = false; };
  }, [pathname, router]);

  const selectedRole = memberships.find((item) => item.business.id === business?.id)?.role ?? null;
  const context = useMemo(
    () => ({ user, memberships, business, role: selectedRole, refreshBusiness }),
    [user, memberships, business, selectedRole],
  );

  if (pathname === "/login") return <SessionContext.Provider value={context}>{children}</SessionContext.Provider>;
  if (loading || !user) return <div className="boot-screen" role="status">{t("loading")}</div>;

  const selectBusiness = (event: FormEvent<HTMLSelectElement>) => {
    const id = event.currentTarget.value;
    sessionStorage.setItem("hv_business", id);
    setBusinessChoice(id);
    setBusiness(memberships.find((item) => item.business.id === id)?.business ?? null);
    router.refresh();
  };

  const signOut = () => { sessionStorage.clear(); router.replace("/login"); };

  const dir = LANG_DIR[lang];

  return (
    <SessionContext.Provider value={context}>
      <div className="app-frame" dir={dir}>
        {!online && (
          <div className="offline-banner" role="status">{t("offline")}</div>
        )}

        {/* ── Desktop sidebar ── */}
        <aside className="desktop-sidebar" aria-label={t("nav_home")}>
          <Link className="brand" href="/" aria-label="HissabVoice">
            <LedgerMark /> <span>HissabVoice</span>
          </Link>
          <nav className="side-nav">
            {NAV_HREFS.map((href) => (
              <Link key={href} href={href} className={`nav-link ${pathname === href ? "active" : ""}`}>
                <NavIcon href={href} /><span>{t(NAV_KEYS[href])}</span>
              </Link>
            ))}
          </nav>
          <Link href="/profile" className={`nav-link sidebar-profile ${pathname === "/profile" ? "active" : ""}`}>
            <UserRound size={21} aria-hidden="true" /><span>{t("nav_profile")}</span>
          </Link>
          {/* Language switcher — sidebar */}
          <LangSwitcher lang={lang} setLang={setLang} />
          <button className="quiet-button signout" onClick={signOut}><LogOut size={18} /> {t("signOut")}</button>
        </aside>

        <div className="app-main">
          <header className="topbar">
            <Link className="brand mobile-brand" href="/" aria-label="HissabVoice">
              <LedgerMark /><span>HissabVoice</span>
            </Link>
            <div className="business-picker">
              <label className="visually-hidden" htmlFor="business-select">{t("selectBusiness")}</label>
              <select id="business-select" value={businessChoice} onChange={selectBusiness} aria-label={t("selectBusiness")}>
                {memberships.map((item) => (
                  <option key={item.business.id} value={item.business.id}>{item.business.name}</option>
                ))}
              </select>
            </div>
            {/* Language switcher — topbar (mobile) */}
            <LangSwitcherCompact lang={lang} setLang={setLang} />
            <Link href="/profile" className="profile-chip" aria-label={t("openProfile")}>
              <span className="avatar">{user.full_name.slice(0, 1)}</span>
              <span className="profile-name">{user.full_name}</span>
            </Link>
          </header>

          {!business && <BusinessSetup onCreated={refreshBusiness} />}
          {business && (
            <main id="main-content" className="page-content">
              <div className="page-heading">
                <h1>{t(PAGE_KEYS[pathname] ?? "nav_home")}</h1>
                <time>
                  {new Intl.DateTimeFormat(
                    lang === "en" ? "en-PK" : "ur-PK",
                    { dateStyle: "full", timeZone: business.timezone ?? "Asia/Karachi" },
                  ).format(new Date())}
                </time>
              </div>
              {children}
            </main>
          )}

          <nav className="bottom-nav" aria-label={t("nav_home")}>
            {NAV_HREFS.map((href) => (
              <Link
                key={href} href={href}
                className={`bottom-link ${pathname === href ? "active" : ""}`}
                aria-current={pathname === href ? "page" : undefined}
              >
                <NavIcon href={href} /><span>{t(NAV_KEYS[href])}</span>
              </Link>
            ))}
          </nav>
        </div>
      </div>
    </SessionContext.Provider>
  );
}

/* ── Helpers ─────────────────────────────────────────────────────────────── */

function NavIcon({ href }: { href: string }) {
  const icons: Record<string, React.ReactNode> = {
    "/":          <Home size={21} aria-hidden="true" />,
    "/inventory": <Boxes size={21} aria-hidden="true" />,
    "/sales":     <ReceiptText size={21} aria-hidden="true" />,
    "/reports":   <BarChart3 size={21} aria-hidden="true" />,
  };
  return <>{icons[href] ?? null}</>;
}

/** Full 3-button switcher for the sidebar */
function LangSwitcher({ lang, setLang }: { lang: Lang; setLang: (l: Lang) => void }) {
  return (
    <div className="lang-switcher" role="group" aria-label="Language / زبان">
      {(Object.entries(LANG_LABELS) as [Lang, string][]).map(([code, label]) => (
        <button
          key={code}
          className={`lang-btn${lang === code ? " active" : ""}`}
          onClick={() => setLang(code)}
          aria-pressed={lang === code}
        >
          {label}
        </button>
      ))}
    </div>
  );
}

/** Compact globe icon + select for the topbar (mobile) */
function LangSwitcherCompact({ lang, setLang }: { lang: Lang; setLang: (l: Lang) => void }) {
  return (
    <div className="lang-compact" title="Language / زبان">
      <Globe size={18} aria-hidden="true" />
      <select
        value={lang}
        onChange={(e) => setLang(e.target.value as Lang)}
        aria-label="Language / زبان"
      >
        {(Object.entries(LANG_LABELS) as [Lang, string][]).map(([code, label]) => (
          <option key={code} value={code}>{label}</option>
        ))}
      </select>
    </div>
  );
}

function LedgerMark() {
  return (
    <svg className="ledger-mark" viewBox="0 0 36 36" role="img" aria-label="HissabVoice">
      <path d="M10 4.5h13l6 6V31H10a3 3 0 0 1-3-3V7.5a3 3 0 0 1 3-3Z" fill="none" stroke="currentColor" strokeWidth="2" strokeLinejoin="round" />
      <path d="M22 5v7h7M13 17h11M13 21h7" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" />
      <path d="M13 26v-2m3 4v-6m3 4v-3m3 4v-5" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" />
    </svg>
  );
}

function BusinessSetup({ onCreated }: { onCreated: () => Promise<void> }) {
  const { t } = useLang();
  const [name, setName] = useState("");
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");

  async function create(event: FormEvent) {
    event.preventDefault();
    setSaving(true);
    setError("");
    try {
      const created = await api<{ business: Business; role: string }>("/businesses", {
        method: "POST",
        body: JSON.stringify({ name, country_code: "PK", default_currency: "PKR", timezone: "Asia/Karachi" }),
      });
      sessionStorage.setItem("hv_business", created.business.id);
      await onCreated();
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : t("bizFailed"));
    } finally {
      setSaving(false);
    }
  }

  return (
    <main className="setup-card">
      <h1>{t("setupTitle")}</h1>
      <p>{t("setupDesc")}</p>
      <form onSubmit={create} className="form-stack">
        <label>
          {t("bizName")}
          <input required value={name} onChange={(e) => setName(e.target.value)} />
        </label>
        {error && <p className="error-text" role="alert">{error}</p>}
        <button className="button primary" disabled={saving}>
          {saving ? t("bizCreating") : t("bizCreate")}
        </button>
      </form>
    </main>
  );
}
