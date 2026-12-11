"use client";

import { FormEvent, useCallback, useEffect, useMemo, useState } from "react";
import { Download, FileText, PackageCheck, Volume2, X } from "lucide-react";
import { useSession } from "@/components/AppShell";
import { CommandReviewPanel } from "@/components/CommandReviewPanel";
import { useLang } from "@/lib/lang-context";
import {
  api,
  apiBlob,
  Command,
  downloadBlob,
  errorText,
  money,
  Page,
  qty,
  Report,
  RestockSuggestion,
  speak,
  unitUrdu,
  WeeklyReport,
} from "@/lib/api";

type Period = "daily" | "weekly" | "monthly";
const PERIOD_KEYS: Record<Period, string> = { daily: "daily", weekly: "weekly", monthly: "monthly" };
const SPEED_KEYS: Record<string, string> = { fast: "fast", slow: "slow", insufficient_data: "insufficientData" };

export default function ReportsPage() {
  const { role, business } = useSession();
  const { t } = useLang();
  const [period, setPeriod] = useState<Period>("weekly");
  const [date, setDate] = useState("");
  const [weekStart, setWeekStart] = useState<"monday" | "saturday">(business?.report_week_start ?? "monday");
  const [report, setReport] = useState<Report | null>(null);
  const [saved, setSaved] = useState<WeeklyReport[]>([]);
  const [suggestions, setSuggestions] = useState<RestockSuggestion[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [exporting, setExporting] = useState("");
  const [restocking, setRestocking] = useState<RestockSuggestion | null>(null);
  const [command, setCommand] = useState<Command | null>(null);
  const canSeeCost = role === "owner" || role === "manager";

  const query = useMemo(() => {
    const params = new URLSearchParams({ period_type: period, week_start: weekStart });
    if (date) params.set("period_date", date);
    return params.toString();
  }, [period, date, weekStart]);

  const load = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      setReport(await api<Report>(`/reports?${query}`));
    } catch (cause) {
      setError(errorText(cause, t("reportFailed")));
    } finally {
      setLoading(false);
    }
  }, [query]);

  const loadSide = useCallback(async () => {
    const [weekly, restock] = await Promise.allSettled([
      api<Page<WeeklyReport>>("/reports/weekly?page_size=8"),
      api<RestockSuggestion[]>("/restock-suggestions"),
    ]);
    if (weekly.status === "fulfilled") setSaved(weekly.value.items);
    if (restock.status === "fulfilled") setSuggestions(restock.value);
  }, []);

  useEffect(() => { void load(); }, [load]);
  useEffect(() => { void loadSide(); }, [loadSide]);

  const savedForPeriod = useMemo(
    () => (period === "weekly" && report ? saved.find((item) => item.period_start === report.period_start) : undefined),
    [period, report, saved],
  );

  async function exportReport(format: "pdf" | "csv") {
    setExporting(format);
    setError("");
    try {
      const blob = await apiBlob(`/reports/export?format=${format}&${query}`);
      downloadBlob(blob, `hissab-${period}-${report?.period_start ?? "report"}.${format}`);
    } catch (cause) {
      setError(errorText(cause, t("exportFailed")));
    } finally {
      setExporting("");
    }
  }

  async function dismiss(item: RestockSuggestion) {
    try {
      await api(`/restock-suggestions/${item.suggestion_id}/review`, { method: "POST", body: JSON.stringify({ action: "dismiss" }) });
      setSuggestions((list) => list.filter((entry) => entry.suggestion_id !== item.suggestion_id));
    } catch (cause) {
      setError(errorText(cause, t("dismissFailed")));
    }
  }

  const units = Object.entries(report?.units_sold_by_unit ?? {});
  const maxRevenue = Math.max(1, ...(report?.daily_totals ?? []).map((day) => Number(day.revenue)));

  return (
    <div className="page-stack">
      <section className="card report-toolbar" aria-label={t("page_reports")}>
        <div className="segmented" role="group" aria-label={t("weekly")}>
          {(Object.keys(PERIOD_KEYS) as Period[]).map((value) => (
            <button key={value} className={period === value ? "active" : ""} aria-pressed={period === value} onClick={() => setPeriod(value)}>{t(PERIOD_KEYS[value])}</button>
          ))}
        </div>
        <label>{t("date")}<input type="date" dir="ltr" value={date} onChange={(event) => setDate(event.target.value)} /></label>
        {period === "weekly" && (
          <label>{t("weekStart")}
            <select value={weekStart} onChange={(event) => setWeekStart(event.target.value as "monday" | "saturday")}>
              <option value="monday">{t("monToSun")}</option>
              <option value="saturday">{t("satToFri")}</option>
            </select>
          </label>
        )}
        <div className="export-buttons">
          <button className="button secondary" onClick={() => exportReport("pdf")} disabled={!!exporting || !report}><FileText size={17} /> {exporting === "pdf" ? t("exporting") : t("exportPDF")}</button>
          <button className="quiet-button" onClick={() => exportReport("csv")} disabled={!!exporting || !report}><Download size={17} /> CSV</button>
        </div>
      </section>

      {error && <div className="card error-box" role="alert">{error}</div>}
      {loading && <div className="empty-state" role="status">{t("reportLoading2")}</div>}

      {report && !loading && (
        <>
          <p className="subtle" dir="rtl">{t(PERIOD_KEYS[period])} {t("page_reports")}: <span dir="ltr">{report.period_start} — {report.period_end}</span> · {report.timezone}</p>
          <section className="summary-row" aria-label={t("page_reports")}>
            <div className="card summary-block"><span>{t("totalRevenue")}</span><strong dir="ltr">{money(report.total_revenue, report.currency)}</strong></div>
            <div className="card summary-block"><span>{t("unitsSold")}</span><strong dir="ltr">{units.length ? units.map(([unit, value]) => `${qty(value)} ${unitUrdu(unit)}`).join(" · ") : "0"}</strong></div>
          </section>

          {savedForPeriod?.explanation_ur && (
            <section className="card explanation-card">
              <div className="section-heading-line">
                <h2 className="section-title">{t("weeklySummary")}</h2>
                <button className="quiet-button" onClick={() => speak({ text: savedForPeriod.explanation_ur ?? "" }).catch(() => undefined)}><Volume2 size={17} /> {t("listen")}</button>
              </div>
              <p>{savedForPeriod.explanation_ur}</p>
            </section>
          )}

          {report.daily_totals.length > 1 && (
            <section className="card chart-card" aria-labelledby="daily-title">
              <h2 id="daily-title" className="section-title">{t("dailyRevenue")}</h2>
              <div className="bar-chart" role="img" aria-label={t("dailyRevenue")}>
                {report.daily_totals.map((day) => (
                  <div className="bar-column" key={day.date} title={`${day.date}: ${money(day.revenue, report.currency)}`}>
                    <span className="bar-track"><span className="bar-fill" style={{ height: `${Math.max(3, (Number(day.revenue) / maxRevenue) * 100)}%` }} /></span>
                    <time dir="ltr">{day.date.slice(5)}</time>
                  </div>
                ))}
              </div>
              <details>
                <summary>{t("viewNumbers")}</summary>
                <table className="data-table compact">
                  <thead><tr><th scope="col">{t("date")}</th><th scope="col" className="numeric">{t("colRevenue")}</th></tr></thead>
                  <tbody>{report.daily_totals.map((day) => <tr key={day.date}><td dir="ltr">{day.date}</td><td className="numeric" dir="ltr">{money(day.revenue, report.currency)}</td></tr>)}</tbody>
                </table>
              </details>
            </section>
          )}

          <section aria-labelledby="products-title">
            <h2 id="products-title" className="section-title">{t("byProduct")}</h2>
            {!report.products.length && <div className="card empty-state"><strong>{t("noSalesPeriod")}</strong></div>}
            <ul className="report-list only-mobile">
              {report.products.map((item) => (
                <li key={item.product_id} className="card report-row">
                  <div>
                    <span className="product-name-ur">{item.name_ur}</span>
                    <span className="product-name-en" dir="ltr">{item.name_en}</span>
                    <span className={`status-pill tone-${item.performance_label === "fast" ? "ok" : item.performance_label === "slow" ? "low" : "archived"}`}>{t(SPEED_KEYS[item.performance_label])}</span>
                  </div>
                  <div className="details">
                    <span dir="ltr">{qty(item.units_sold)} {unitUrdu(item.unit_code)} <small>({t("colPrevious")}: {qty(item.previous_units_sold)})</small></span>
                    <strong dir="ltr">{money(item.revenue, report.currency)}</strong>
                    <small>{t("colStock")}: <span dir="ltr">{qty(item.current_stock)}</span>{item.days_to_sell_current_stock && <> · ~{qty(item.days_to_sell_current_stock)} {t("daily")}</>}</small>
                    {canSeeCost && item.gross_profit !== null && <small>{t("colProfit")}: <span dir="ltr">{money(item.gross_profit, report.currency)}</span></small>}
                  </div>
                </li>
              ))}
            </ul>
            {report.products.length > 0 && (
              <div className="table-wrap card only-desktop">
                <table className="data-table">
                  <thead>
                    <tr>
                      <th scope="col">{t("colProduct")}</th>
                      <th scope="col" className="numeric">{t("colSales")}</th>
                      <th scope="col" className="numeric">{t("colPrevious")}</th>
                      <th scope="col" className="numeric">{t("colRevenue")}</th>
                      <th scope="col">{t("colSpeed")}</th>
                      <th scope="col" className="numeric">{t("colStockDays")}</th>
                      <th scope="col" className="numeric">{t("colRestockOut")}</th>
                      {canSeeCost && <th scope="col" className="numeric">{t("colProfit")}</th>}
                      {canSeeCost && <th scope="col" className="numeric">GMROI</th>}
                    </tr>
                  </thead>
                  <tbody>
                    {report.products.map((item) => (
                      <tr key={item.product_id}>
                        <td><span className="product-name-ur">{item.name_ur}</span><span className="product-name-en" dir="ltr">{item.name_en}</span></td>
                        <td className="numeric" dir="ltr">{qty(item.units_sold)} {unitUrdu(item.unit_code)}</td>
                        <td className="numeric" dir="ltr">{qty(item.previous_units_sold)}</td>
                        <td className="numeric" dir="ltr">{money(item.revenue, report.currency)}</td>
                        <td>{t(SPEED_KEYS[item.performance_label])}</td>
                        <td className="numeric" dir="ltr">{qty(item.current_stock)} / {item.days_to_sell_current_stock ? qty(item.days_to_sell_current_stock) : "—"}</td>
                        <td className="numeric" dir="ltr">{item.restock_count} / {item.stockout_count}</td>
                        {canSeeCost && <td className="numeric" dir="ltr">{item.gross_profit !== null ? money(item.gross_profit, report.currency) : "—"}</td>}
                        {canSeeCost && <td className="numeric" dir="ltr">{item.inventory_return ?? "—"}</td>}
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </section>
        </>
      )}

      <section aria-labelledby="restock-title">
        <h2 id="restock-title" className="section-title">{t("restockTitle")}</h2>
        {!suggestions.length && <div className="card empty-state"><strong>{t("noSuggestions")}</strong><span>{t("suggestionsNote")}</span></div>}
        <ul className="report-list">
          {suggestions.map((item) => (
            <li key={item.suggestion_id} className="card report-row">
              <div>
                <span className="product-name-ur">{item.product_name_ur}</span>
                <span className="product-name-en" dir="ltr">{item.product_name_en}</span>
                {item.confidence === "low" && <span className="status-pill tone-low">{t("lowConfidence")}</span>}
              </div>
              <div className="details">
                <span>{t("suggested")} <strong dir="ltr">{qty(item.suggested_quantity)} {unitUrdu(item.unit_code)}</strong></span>
                <small>{t("inStock")} <span dir="ltr">{qty(item.current_stock)}</span> · {t("sold28")} <span dir="ltr">{qty(item.units_sold_last_28_days)}</span></small>
                <div className="row-actions">
                  {role === "owner" && <button className="button secondary small" onClick={() => setRestocking(item)}><PackageCheck size={16} /> {t("orderStock")}</button>}
                  {canSeeCost && <button className="quiet-button" onClick={() => dismiss(item)}>{t("dismiss7")}</button>}
                </div>
              </div>
            </li>
          ))}
        </ul>
        <p className="subtle">{t("restockNote")}</p>
      </section>

      {saved.length > 0 && (
        <section aria-labelledby="saved-title">
          <h2 id="saved-title" className="section-title">{t("savedWeekly")}</h2>
          <ul className="report-list">
            {saved.map((item) => (
              <li key={item.id} className="card report-row">
                <div><strong dir="ltr">{item.period_start} — {item.period_end}</strong><small className="subtle">{item.week_start === "saturday" ? t("satToFri") : t("monToSun")}</small></div>
                <div className="details">
                  <span dir="ltr">{item.report.total_revenue ? money(item.report.total_revenue, item.report.currency ?? "PKR") : "—"}</span>
                  <button className="quiet-button" onClick={() => { setPeriod("weekly"); setWeekStart(item.week_start as "monday" | "saturday"); setDate(item.period_start); }}>{t("openReport")}</button>
                </div>
              </li>
            ))}
          </ul>
        </section>
      )}

      {restocking && (
        <RestockSheet
          suggestion={restocking}
          onClose={() => setRestocking(null)}
          onCommand={(next) => { setRestocking(null); setCommand(next); }}
        />
      )}
      {command && <CommandReviewPanel initialCommand={command} onClose={() => { setCommand(null); void loadSide(); }} onSaved={() => void loadSide()} />}
    </div>
  );
}

function RestockSheet({ suggestion, onClose, onCommand }: { suggestion: RestockSuggestion; onClose: () => void; onCommand: (command: Command) => void }) {
  const { t } = useLang();
  const [quantity, setQuantity] = useState(suggestion.suggested_quantity);
  const [unitCost, setUnitCost] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  async function submit(event: FormEvent) {
    event.preventDefault(); setBusy(true); setError("");
    try {
      const edited = quantity !== suggestion.suggested_quantity;
      const result = await api<{ command: Command | null }>(`/restock-suggestions/${suggestion.suggestion_id}/review`, {
        method: "POST",
        body: JSON.stringify({ action: edited ? "edit" : "accept", quantity: edited ? quantity : null, unit_cost: unitCost }),
      });
      if (result.command) onCommand(result.command);
    } catch (cause) {
      setError(errorText(cause, t("restockFailed")));
    } finally { setBusy(false); }
  }

  return (
    <div className="review-overlay" role="dialog" aria-modal="true" aria-labelledby="restock-sheet-title">
      <section className="review-sheet card">
        <div className="sheet-heading">
          <h2 id="restock-sheet-title">{suggestion.product_name_ur}: {t("orderStock")}</h2>
          <button className="icon-button" onClick={onClose} aria-label={t("close")}><X /></button>
        </div>
        <ul className="basis-list">{suggestion.basis.map((line) => <li key={line}>{line}</li>)}</ul>
        <form className="form-stack" onSubmit={submit}>
          <label>{t("restockQty")} ({unitUrdu(suggestion.unit_code)})<input required inputMode="decimal" dir="ltr" value={quantity} onChange={(e) => setQuantity(e.target.value)} /></label>
          <label>{t("unitBuyPriceRs")}<input required inputMode="decimal" dir="ltr" value={unitCost} onChange={(e) => setUnitCost(e.target.value)} /></label>
          {error && <p className="error-text" role="alert">{error}</p>}
          <button className="button primary" disabled={busy}>{busy ? t("preparing") : t("reviewBtn")}</button>
        </form>
      </section>
    </div>
  );
}
