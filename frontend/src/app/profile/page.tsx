"use client";

import { FormEvent, useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { LogOut, UserPlus } from "lucide-react";
import { useSession } from "@/components/AppShell";
import { api, Business, errorText } from "@/lib/api";

type Member = { id: string; user_id: string; full_name: string; email: string | null; phone: string | null; role: string; is_active: boolean };
const ROLE_UR: Record<string, string> = { owner: "مالک", manager: "منیجر", staff: "عملہ" };
const TIMEZONES = ["Asia/Karachi", "Asia/Dubai", "Asia/Riyadh", "Europe/London", "UTC"];

export default function ProfilePage() {
  const { user, business, role, memberships, refreshBusiness } = useSession();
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
      setMessage("کاروبار کی تفصیل محفوظ ہو گئی۔");
    } catch (cause) {
      setError(errorText(cause, "تفصیل محفوظ نہیں ہو سکی۔"));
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
      setMessage("رکن شامل ہو گیا۔");
    } catch (cause) {
      setError(errorText(cause, "رکن شامل نہیں ہو سکا۔ پہلے اس شخص کا اکاؤنٹ بننا ضروری ہے۔"));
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
        <p className="subtle">آپ کا کردار: {role ? ROLE_UR[role] : "—"} · {memberships.length} کاروبار</p>
      </section>

      <section className="card profile-card" aria-labelledby="business-title">
        <h2 id="business-title" className="section-title">کاروبار</h2>
        <form className="form-stack" onSubmit={saveBusiness}>
          <label>کاروبار کا نام<input required disabled={!canManage} value={form.name} onChange={(event) => setForm({ ...form, name: event.target.value })} /></label>
          <div className="field-grid">
            <label>ٹائم زون
              <select disabled={!canManage} value={form.timezone} onChange={(event) => setForm({ ...form, timezone: event.target.value })}>
                {Array.from(new Set([form.timezone, ...TIMEZONES])).map((zone) => <option key={zone} value={zone}>{zone}</option>)}
              </select>
            </label>
            <label>ہفتہ وار رپورٹ
              <select disabled={!canManage} value={form.report_week_start} onChange={(event) => setForm({ ...form, report_week_start: event.target.value })}>
                <option value="monday">پیر سے اتوار</option>
                <option value="saturday">ہفتہ سے جمعہ</option>
              </select>
            </label>
          </div>
          {canManage && <button className="button primary" disabled={busy}>{busy ? "محفوظ ہو رہا ہے…" : "محفوظ کریں"}</button>}
        </form>
      </section>

      <section className="card profile-card" aria-labelledby="members-title">
        <h2 id="members-title" className="section-title">ٹیم</h2>
        <ul className="member-list">
          {members.map((member) => (
            <li key={member.id} className="setting-row">
              <span>{member.full_name}<small className="subtle" dir="ltr"> {member.email ?? member.phone}</small></span>
              <strong>{ROLE_UR[member.role] ?? member.role}</strong>
            </li>
          ))}
        </ul>
        {canManage && (
          <form className="form-stack" onSubmit={addMember}>
            <div className="field-grid">
              <label>ای میل یا فون<input required dir="ltr" value={newMember.contact} onChange={(event) => setNewMember({ ...newMember, contact: event.target.value })} /></label>
              <label>کردار
                <select value={newMember.role} onChange={(event) => setNewMember({ ...newMember, role: event.target.value })}>
                  <option value="staff">عملہ</option>
                  <option value="manager">منیجر</option>
                  {role === "owner" && <option value="owner">مالک</option>}
                </select>
              </label>
            </div>
            <button className="button secondary" disabled={busy}><UserPlus size={18} /> رکن شامل کریں</button>
          </form>
        )}
      </section>

      {message && <p className="success-text" role="status">{message}</p>}
      {error && <p className="error-text" role="alert">{error}</p>}
      <button className="button secondary" onClick={signOut}><LogOut size={18} /> سائن آؤٹ</button>
    </div>
  );
}
