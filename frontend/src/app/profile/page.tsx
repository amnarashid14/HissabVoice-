"use client";

import { FormEvent, useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { LogOut, UserPlus } from "lucide-react";
import { useSession } from "@/components/AppShell";
import { api, Business, errorText } from "@/lib/api";
import { useLang } from "@/lib/lang-context";

type Member = { id: string; user_id: string; full_name: string; email: string | null; phone: string | null; role: string; is_active: boolean };
const ROLE_KEYS: Record<string, string> = { owner: "owner", manager: "manager", staff: "staff" };
const TIMEZONES = ["Asia/Karachi", "Asia/Dubai", "Asia/Riyadh", "Europe/London", "UTC"];

export default function ProfilePage() {
  const { user, business, role, memberships, refreshBusiness } = useSession();
  const { t, ti } = useLang();
  const router = useRouter();
  const canManage = role === "owner" || role === "manager";
  const [form, setForm] = useState({ name: "", timezone: "Asia/Karachi", report_week_start: "monday" });
  const [members, setMembers] = useState<Member[]>([]);
  const [newMember, setNewMember] = useState({ contact: "", role: "staff" });
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");

  useEffect(() => {
    if (!business) return;
    setForm({
      name: business.name,
      timezone: business.timezone ?? "Asia/Karachi",
      report_week_start: business.report_week_start ?? "monday",
    });
    api<Member[]>("/businesses/current/members").then(setMembers).catch(() => setMembers([]));
  }, [business]);

  async function saveBusiness(event: FormEvent) {
    event.preventDefault();
    setBusy(true);
    setError("");
    setMessage("");
    try {
      await api<Business>("/businesses/current", { method: "PATCH", body: JSON.stringify(form) });
      await refreshBusiness();
      setMessage(t("businessSaved"));
    } catch (cause) {
      setError(errorText(cause, t("businessSaveFailed")));
    } finally {
      setBusy(false);
    }
  }

  async function addMember(event: FormEvent) {
    event.preventDefault();
    setBusy(true);
    setError("");
    setMessage("");
    const contact = newMember.contact.trim();
    try {
      await api("/businesses/current/members", {
        method: "POST",
        body: JSON.stringify({ ...(contact.includes("@") ? { email: contact } : { phone: contact }), role: newMember.role }),
      });
      setNewMember({ contact: "", role: "staff" });
      setMembers(await api<Member[]>("/businesses/current/members"));
      setMessage(t("memberAdded"));
    } catch (cause) {
      setError(errorText(cause, t("memberAddFailed")));
    } finally {
      setBusy(false);
    }
  }

  function signOut() {
    sessionStorage.clear();
    router.replace("/login");
  }

  if (!user || !business) return null;

  return (
    <div className="page-stack">
      <section className="card profile-card">
        <div className="profile-identity">
          <span className="avatar">{user.full_name.slice(0, 1)}</span>
          <div><strong>{user.full_name}</strong><span dir="ltr">{user.email ?? user.phone}</span></div>
        </div>
        <p className="subtle">{t("yourRole")}: {role ? t(ROLE_KEYS[role] ?? role) : "—"} · {ti(t("businessCount"), { count: memberships.length })}</p>
      </section>

      <section className="card profile-card" aria-labelledby="business-title">
        <h2 id="business-title" className="section-title">{t("businessTitle")}</h2>
        <form className="form-stack" onSubmit={saveBusiness}>
          <label>{t("businessName")}<input required disabled={!canManage} value={form.name} onChange={(event) => setForm({ ...form, name: event.target.value })} /></label>
          <div className="field-grid">
            <label>{t("timezone")}
              <select disabled={!canManage} value={form.timezone} onChange={(event) => setForm({ ...form, timezone: event.target.value })}>
                {Array.from(new Set([form.timezone, ...TIMEZONES])).map((zone) => <option key={zone} value={zone}>{zone}</option>)}
              </select>
            </label>
            <label>{t("weeklyReport")}
              <select disabled={!canManage} value={form.report_week_start} onChange={(event) => setForm({ ...form, report_week_start: event.target.value })}>
                <option value="monday">{t("mondaySunday")}</option>
                <option value="saturday">{t("saturdayFriday")}</option>
              </select>
            </label>
          </div>
          {canManage && <button className="button primary" disabled={busy}>{busy ? t("savingChanges") : t("saveChanges")}</button>}
        </form>
      </section>

      <section className="card profile-card" aria-labelledby="members-title">
        <h2 id="members-title" className="section-title">{t("team")}</h2>
        <ul className="member-list">
          {members.map((member) => (
            <li key={member.id} className="setting-row">
              <span>{member.full_name}<small className="subtle" dir="ltr"> {member.email ?? member.phone}</small></span>
              <strong>{t(ROLE_KEYS[member.role] ?? member.role)}</strong>
            </li>
          ))}
        </ul>
        {canManage && (
          <form className="form-stack" onSubmit={addMember}>
            <div className="field-grid">
              <label>{t("emailOrPhone")}<input required dir="ltr" value={newMember.contact} onChange={(event) => setNewMember({ ...newMember, contact: event.target.value })} /></label>
              <label>{t("memberRole")}
                <select value={newMember.role} onChange={(event) => setNewMember({ ...newMember, role: event.target.value })}>
                  <option value="staff">{t("staff")}</option>
                  <option value="manager">{t("manager")}</option>
                  {role === "owner" && <option value="owner">{t("owner")}</option>}
                </select>
              </label>
            </div>
            <button className="button secondary" disabled={busy}><UserPlus size={18} /> {t("addMember")}</button>
          </form>
        )}
      </section>

      {message && <p className="success-text" role="status">{message}</p>}
      {error && <p className="error-text" role="alert">{error}</p>}
      <button className="button secondary" onClick={signOut}><LogOut size={18} /> {t("signOut")}</button>
    </div>
  );
}
