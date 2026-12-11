"use client";

import Link from "next/link";
import { useEffect, useMemo, useState } from "react";
import { AlertTriangle, Mic2, MoveLeft } from "lucide-react";
import { api, money, Report } from "@/lib/api";
import { useLang } from "@/lib/lang-context";

type InventorySummary = { low_stock_count: number; out_of_stock_count: number };
type LowStock = { product_id: string; name: string; current_stock: string; unit_code: string; low_stock_threshold: string };

export default function HomePage() {
  const { t, lang } = useLang();
  const [weekly, setWeekly] = useState<Report | null>(null);
  const [daily, setDaily] = useState<Report | null>(null);
  const [inventory, setInventory] = useState<InventorySummary | null>(null);
  const [lowItems, setLowItems] = useState<LowStock[]>([]);
  const [unit, setUnit] = useState("");
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    Promise.all([
      api<Report>("/reports?period_type=weekly&week_start=monday"),
      api<Report>("/reports?period_type=daily"),
      api<InventorySummary>("/inventory/summary"),
      api<LowStock[]>("/inventory/low-stock"),
    ]).then(([week, today, stock, low]) => {
      setWeekly(week);
      setDaily(today);
      setInventory(stock);
      setLowItems(low.slice(0, 3));
      setUnit(Object.keys(week.units_sold_by_unit)[0] ?? "");
    }).catch((cause) => setError(cause instanceof Error ? cause.message : t("summaryLoading")))
      .finally(() => setLoading(false));
  }, [t]);

  const chart = useMemo(() => {
    if (!weekly || !unit) return [];
    return weekly.daily_totals.map((day) => ({ date: day.date, value: Number(day.units_by_unit[unit] ?? 0) }));
  }, [weekly, unit]);
  const maxValue = Math.max(1, ...chart.map((item) => item.value));
  const units = useMemo(() => Object.keys(weekly?.units_sold_by_unit ?? {}), [weekly]);
  const stockCount = (inventory?.low_stock_count ?? 0) + (inventory?.out_of_stock_count ?? 0);
  const locale = lang === "en" ? "en-PK" : "ur-PK";

  return (
    <div className="home-stack">
      <Link className="voice-hero" href="/voice">
        <div>
          <h2>{t("voiceHeroTitle")}</h2>
          <p>{t("voiceHeroDesc")}</p>
        </div>
        <span className="voice-round"><Mic2 size={29} aria-hidden="true" /></span>
      </Link>

      <section className="summary-row" aria-label={t("page_home")}>
        <div className="card summary-block">
          <span>{t("todaySales")}</span>
          <strong dir="ltr">{loading ? "—" : money(daily?.total_revenue ?? 0)}</strong>
        </div>
        <div className="card summary-block">
          <span>{t("lowStock")}</span>
          <strong>{loading ? "—" : stockCount}</strong>
        </div>
      </section>

      {error && <div className="card error-box" role="alert">{error}</div>}

      <section className="card chart-card" aria-labelledby="weekly-title">
        <div className="chart-heading">
          <div>
            <h2 id="weekly-title">{t("weeklySales")}</h2>
            <span className="subtle">{weekly?.period_start ?? ""} — {weekly?.period_end ?? ""}</span>
          </div>
          {units.length > 0 && (
            <label>
              <span className="visually-hidden">{t("selectUnit")}</span>
              <select value={unit} onChange={(e) => setUnit(e.target.value)}>
                {units.map((code) => <option key={code} value={code}>{unitUrdu(code)}</option>)}
              </select>
            </label>
          )}
        </div>
        {chart.length
          ? (
            <div className="bar-chart" role="img" aria-label={`${unitUrdu(unit)} ${t("weeklySales")}`}>
              {chart.map((bar) => (
                <div className="bar-column" key={bar.date} title={`${bar.date}: ${bar.value} ${unit}`}>
                  <span className="bar-track">
                    <span className="bar-fill" style={{ height: `${Math.max(3, (bar.value / maxValue) * 100)}%` }} />
                  </span>
                  <time>
                    {new Intl.DateTimeFormat(locale, { weekday: "short", timeZone: weekly?.timezone ?? "Asia/Karachi" })
                      .format(new Date(`${bar.date}T12:00:00`))}
                  </time>
                </div>
              ))}
            </div>
          )
          : <div className="empty-state">{loading ? t("reportLoading") : t("noSalesYet")}</div>
        }
        <p className="chart-insight">
          {weekly
            ? `${t("weeklyRevenue")} ${money(weekly.total_revenue, weekly.currency)} ${lang === "ur" ? "رہی۔" : lang === "ro" ? "rahi." : "."}`
            : t("noSalesYet")}
        </p>
      </section>

      <section aria-labelledby="urgent-title">
        <div className="section-heading-line">
          <h2 id="urgent-title" className="section-title">{t("watchStock")}</h2>
          <Link href="/inventory" className="text-link">{t("viewAll")} <MoveLeft size={17} /></Link>
        </div>
        {lowItems.length
          ? (
            <div className="urgent-list">
              {lowItems.map((item) => (
                <Link className="card urgent-item" href={`/inventory?product=${item.product_id}`} key={item.product_id}>
                  <div>
                    <strong>{item.name}</strong>
                    <span>{t("available")} {item.current_stock} {unitUrdu(item.unit_code)}</span>
                  </div>
                  <span className="status-pill"><AlertTriangle size={15} /> {t("lowStockBadge")}</span>
                </Link>
              ))}
            </div>
          )
          : (
            <div className="card empty-state">
              <strong>{loading ? t("stockLoading") : t("noUrgentStock")}</strong>
              <span>{t("urgentStockDesc")}</span>
            </div>
          )}
      </section>
    </div>
  );
}

function unitUrdu(unit: string): string {
  const values: Record<string, string> = { piece: "پیس", packet: "پیکٹ", box: "ڈبہ", kg: "کلو", gram: "گرام", litre: "لیٹر", ml: "ملی لیٹر", dozen: "درجن" };
  return values[unit] ?? unit;
}
