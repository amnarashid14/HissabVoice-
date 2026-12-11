"use client";

import Link from "next/link";
import { FormEvent, useState } from "react";
import { Eye, EyeOff } from "lucide-react";
import { useRouter } from "next/navigation";
import { api } from "@/lib/api";
import { useLang } from "@/lib/lang-context";

type AuthResponse = { access_token: string; refresh_token: string; user: { full_name: string } };

export default function LoginPage() {
  const router = useRouter();
  const { t } = useLang();
  const [register, setRegister] = useState(false);
  const [name, setName] = useState("");
  const [identifier, setIdentifier] = useState("");
  const [password, setPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  async function submit(event: FormEvent) {
    event.preventDefault();
    setBusy(true);
    setError("");
    try {
      const endpoint = register ? "/auth/register" : "/auth/login";
      const body = register
        ? { full_name: name, ...(identifier.includes("@") ? { email: identifier.trim() } : { phone: identifier.trim() }), password }
        : { identifier: identifier.trim(), password };
      const result = await api<AuthResponse>(endpoint, { method: "POST", body: JSON.stringify(body) });
      sessionStorage.setItem("hv_access", result.access_token);
      sessionStorage.setItem("hv_refresh", result.refresh_token);
      router.replace("/");
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : t("accountFailed"));
    } finally {
      setBusy(false);
    }
  }

  return (
    <main className="auth-screen" >
      <section className="auth-card" aria-labelledby="auth-title">
        <Link href="/" className="brand"><LedgerLogo /><span>HissabVoice</span></Link>
        <h1 id="auth-title">{register ? t("registerTitle") : t("signInTitle")}</h1>
        <p className="auth-subtitle">{register ? t("registerSubtitle") : t("signInSubtitle")}</p>
        <div className="auth-toggle" role="group" aria-label={t("signIn")}>
          <button type="button" className={!register ? "active" : ""} onClick={() => { setRegister(false); setError(""); }}>{t("signIn")}</button>
          <button type="button" className={register ? "active" : ""} onClick={() => { setRegister(true); setError(""); }}>{t("register")}</button>
        </div>
        <form className="form-stack" onSubmit={submit}>
          {register && (
            <label>{t("yourName")}<input required autoComplete="name" value={name} onChange={(e) => setName(e.target.value)} /></label>
          )}
          <label>
            {t("emailOrPhone")}
            <input required autoComplete="username" inputMode="email" value={identifier} onChange={(e) => setIdentifier(e.target.value)} />
          </label>
          <label>
            {t("password")}
            <span className="password-field">
              <input required type={showPassword ? "text" : "password"} autoComplete={register ? "new-password" : "current-password"} value={password} onChange={(e) => setPassword(e.target.value)} minLength={register ? 8 : 1} />
              <button type="button" dir="rtl" aria-label={showPassword ? t("hidePassword") : t("showPassword")} onClick={() => setShowPassword((v) => !v)} >
                {showPassword ? <EyeOff size={20} /> : <Eye size={20} />}
              </button>
            </span>
          </label>
          {error && <p className="error-text" role="alert">{error}</p>}
          <button className="button primary" type="submit" disabled={busy}>
            {busy ? (register ? t("creatingAccount") : t("signingIn")) : (register ? t("register") : t("signIn"))}
          </button>
        </form>
      </section>
    </main>
  );
}

function LedgerLogo() {
  return <svg className="ledger-mark" viewBox="0 0 36 36" aria-hidden="true"><path d="M10 4.5h13l6 6V31H10a3 3 0 0 1-3-3V7.5a3 3 0 0 1 3-3Z" fill="none" stroke="currentColor" strokeWidth="2" strokeLinejoin="round"/><path d="M22 5v7h7M13 17h11M13 21h7M13 26v-2m3 4v-6m3 4v-3m3 4v-5" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round"/></svg>;
}
