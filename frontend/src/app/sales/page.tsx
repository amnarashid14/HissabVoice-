"use client";

import { FormEvent, useCallback, useEffect, useMemo, useState } from "react";
import { PenLine, Plus, X } from "lucide-react";
import { useSession } from "@/components/AppShell";
import { CommandReviewPanel } from "@/components/CommandReviewPanel";
import { api, Command, errorText, localDateTime, money, Page, Product, qty, Sale, unitUrdu } from "@/lib/api";
import { useLang } from "@/lib/lang-context";

const PAGE_SIZE = 20;

export default function SalesPage() {
  const { role, business } = useSession();
  const { t } = useLang();
  const [sales, setSales] = useState<Sale[]>([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [products, setProducts] = useState<Product[]>([]);
  const [productFilter, setProductFilter] = useState("");
  const [from, setFrom] = useState("");
  const [to, setTo] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [entering, setEntering] = useState(false);
  const [correcting, setCorrecting] = useState<Sale | null>(null);
  const [command, setCommand] = useState<Command | null>(null);
  const timezone = business?.timezone ?? "Asia/Karachi";

  useEffect(() => {
    api<Page<Product>>("/products?status=active&page_size=100")
      .then((result) => setProducts(result.items))
      .catch(() => undefined);
  }, []);

  const load = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const search = new URLSearchParams({ page: String(page), page_size: String(PAGE_SIZE) });
      if (productFilter) search.set("product_id", productFilter);
      if (from) search.set("start_at", new Date(`${from}T00:00:00`).toISOString());
      if (to) search.set("end_at", new Date(`${to}T23:59:59`).toISOString());
      const result = await api<Page<Sale>>(`/sales?${search}`);
      setSales(result.items);
      setTotal(result.total);
    } catch (cause) {
      setError(errorText(cause, t("recordFailed")));
    } finally {
      setLoading(false);
    }
  }, [page, productFilter, from, to]);

  useEffect(() => {
    void load();
  }, [load]);

  const pageTotal = useMemo(() => sales.reduce((sum, sale) => sum + Number(sale.total_amount), 0), [sales]);
  const pages = Math.max(1, Math.ceil(total / PAGE_SIZE));

  return (
    <div className="page-stack">
      <div className="toolbar">
        <button className="button primary add-entry" onClick={() => setEntering(true)}><Plus size={19} /> {t("recordSale")}</button>
      </div>

      <section className="card filter-panel" aria-label={t("recordSale")}>
        <label>{t("colProduct")}
          <select value={productFilter} onChange={(event) => { setProductFilter(event.target.value); setPage(1); }}>
            <option value="">{t("allProducts")}</option>
            {products.map((product) => <option key={product.id} value={product.id}>{product.name_ur} — {product.name_en}</option>)}
          </select>
        </label>
        <label>{t("from")}<input type="date" dir="ltr" value={from} onChange={(event) => { setFrom(event.target.value); setPage(1); }} /></label>
        <label>{t("to")}<input type="date" dir="ltr" value={to} onChange={(event) => { setTo(event.target.value); setPage(1); }} /></label>
      </section>

      {error && <div className="card error-box" role="alert">{error}</div>}
      {!loading && !sales.length && (
        <div className="card empty-state">
          <strong>{t("noSalesFound")}</strong>
          <span>{t("voiceSaleHint")}</span>
        </div>
      )}

      {sales.length > 0 && (
        <>
          <p className="subtle">{t("pageTotal")} <strong dir="ltr">{money(pageTotal)}</strong> · {t("totalEntries")} {total}</p>
          <ul className="report-list only-mobile">
            {sales.map((sale) => (
              <li key={sale.id} className="card report-row">
                <div>
                  <span className="product-name-ur">{sale.product_name_ur}</span>
                  <span className="product-name-en" dir="ltr">{sale.product_name_en}</span>
                  <small className="subtle" dir="ltr">{localDateTime(sale.created_at, timezone)}</small>
                </div>
                <div className="details">
                  <span dir="ltr">{qty(sale.quantity)} {unitUrdu(sale.unit_code)} × {money(sale.unit_price, sale.currency)}</span>
                  <strong dir="ltr">{money(sale.total_amount, sale.currency)}</strong>
                  {role === "owner" && <button className="quiet-button" onClick={() => setCorrecting(sale)}><PenLine size={16} /> {t("correct")}</button>}
                </div>
              </li>
            ))}
          </ul>
          <div className="table-wrap card only-desktop">
            <table className="data-table">
              <caption className="visually-hidden">{t("page_sales")}</caption>
              <thead>
                <tr>
                  <th scope="col">{t("colTime")}</th>
                  <th scope="col">{t("colProduct")}</th>
                  <th scope="col" className="numeric">{t("colQty")}</th>
                  <th scope="col" className="numeric">{t("colPrice")}</th>
                  <th scope="col" className="numeric">{t("colTotal")}</th>
                  {role === "owner" && <th scope="col"><span className="visually-hidden">{t("colAction")}</span></th>}
                </tr>
              </thead>
              <tbody>
                {sales.map((sale) => (
                  <tr key={sale.id}>
                    <td dir="ltr">{localDateTime(sale.created_at, timezone)}</td>
                    <td><span className="product-name-ur">{sale.product_name_ur}</span><span className="product-name-en" dir="ltr">{sale.product_name_en}</span></td>
                    <td className="numeric" dir="ltr">{qty(sale.quantity)} {unitUrdu(sale.unit_code)}</td>
                    <td className="numeric" dir="ltr">{money(sale.unit_price, sale.currency)}</td>
                    <td className="numeric" dir="ltr">{money(sale.total_amount, sale.currency)}</td>
                    {role === "owner" && <td><button className="quiet-button" onClick={() => setCorrecting(sale)}>{t("correct")}</button></td>}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          {pages > 1 && (
            <nav className="pager" aria-label={t("page_sales")}>
              <button className="button secondary" disabled={page <= 1} onClick={() => setPage(page - 1)}>{t("prev")}</button>
              <span>{page} / {pages}</span>
              <button className="button secondary" disabled={page >= pages} onClick={() => setPage(page + 1)}>{t("next")}</button>
            </nav>
          )}
        </>
      )}
      {loading && <div className="empty-state" role="status">{t("recordLoading")}</div>}

      {entering && <SaleForm products={products} onClose={() => setEntering(false)} onCommand={(next) => { setEntering(false); setCommand(next); }} />}
      {correcting && <CorrectionForm sale={correcting} onClose={() => setCorrecting(null)} onCommand={(next) => { setCorrecting(null); setCommand(next); }} />}
      {command && <CommandReviewPanel initialCommand={command} onClose={() => { setCommand(null); void load(); }} onSaved={() => void load()} />}
    </div>
  );
}

function Sheet({ title, onClose, children }: { title: string; onClose: () => void; children: React.ReactNode }) {
  const { t } = useLang();
  return (
    <div className="review-overlay" role="dialog" aria-modal="true" aria-labelledby="sheet-title">
      <section className="review-sheet card">
        <div className="sheet-heading"><h2 id="sheet-title">{title}</h2><button className="icon-button" onClick={onClose} aria-label={t("close")}><X /></button></div>
        {children}
      </section>
    </div>
  );
}

function SaleForm({ products, onClose, onCommand }: { products: Product[]; onClose: () => void; onCommand: (command: Command) => void }) {
  const { t } = useLang();
  const [productId, setProductId] = useState("");
  const [quantity, setQuantity] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const product = products.find((item) => item.id === productId);
  const estimate = product?.selling_price && quantity ? Number(product.selling_price) * Number(quantity) : null;

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (!product) return;
    setBusy(true); setError("");
    try {
      onCommand(await api<Command>("/sales/preview", { method: "POST", body: JSON.stringify({ product_id: product.id, quantity, unit_code: product.unit_code }) }));
    } catch (cause) {
      setError(errorText(cause, t("saleFailed")));
    } finally { setBusy(false); }
  }

  return (
    <Sheet title={t("recordSale")} onClose={onClose}>
      <form className="form-stack" onSubmit={submit}>
        <label>{t("colProduct")}
          <select required value={productId} onChange={(e) => setProductId(e.target.value)}>
            <option value="">{t("selectProduct")}</option>
            {products.map((item) => <option key={item.id} value={item.id}>{item.name_ur} — {item.name_en} ({qty(item.current_stock)} {unitUrdu(item.unit_code)})</option>)}
          </select>
        </label>
        <label>{t("quantity")} {product ? `(${unitUrdu(product.unit_code)})` : ""}
          <input required inputMode="decimal" dir="ltr" value={quantity} onChange={(e) => setQuantity(e.target.value)} />
        </label>
        {product && (
          <p className="subtle">
            {t("sellPriceLabel")} <span dir="ltr">{product.selling_price ? money(product.selling_price) : t("notSet2")}</span>
            {estimate !== null && <> · {t("estimatedTotal")} <strong dir="ltr">{money(estimate)}</strong></>}
          </p>
        )}
        {error && <p className="error-text" role="alert">{error}</p>}
        <button className="button primary" disabled={busy || !product}>{busy ? t("preparing") : t("reviewBtn")}</button>
      </form>
    </Sheet>
  );
}

function CorrectionForm({ sale, onClose, onCommand }: { sale: Sale; onClose: () => void; onCommand: (command: Command) => void }) {
  const { t } = useLang();
  const [voidSale, setVoidSale] = useState(true);
  const [corrected, setCorrected] = useState("");
  const [note, setNote] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  async function submit(event: FormEvent) {
    event.preventDefault();
    setBusy(true); setError("");
    try {
      onCommand(await api<Command>(`/sales/${sale.id}/correction`, { method: "POST", body: JSON.stringify({ corrected_quantity: voidSale ? "0" : corrected, reason_note: note || null }) }));
    } catch (cause) {
      setError(errorText(cause, t("correctionFailed")));
    } finally { setBusy(false); }
  }

  return (
    <Sheet title={t("correct")} onClose={onClose}>
      <div className="review-grid">
        <div className="review-row"><span>{t("colProduct")}</span><strong>{sale.product_name_ur}</strong></div>
        <div className="review-row"><span>{t("colQty")}</span><strong dir="ltr">{qty(sale.quantity)} {unitUrdu(sale.unit_code)}</strong></div>
        <div className="review-row"><span>{t("colTotal")}</span><strong dir="ltr">{money(sale.total_amount, sale.currency)}</strong></div>
      </div>
      <form className="form-stack" onSubmit={submit}>
        <fieldset className="segmented" aria-label={t("correct")}>
          <button type="button" className={voidSale ? "active" : ""} onClick={() => setVoidSale(true)}>{t("voidSale")}</button>
          <button type="button" className={!voidSale ? "active" : ""} onClick={() => setVoidSale(false)}>{t("reducedQty")}</button>
        </fieldset>
        {!voidSale && (
          <label>{t("actualSaleQty")} ({unitUrdu(sale.unit_code)})
            <input required inputMode="decimal" dir="ltr" value={corrected} onChange={(e) => setCorrected(e.target.value)} />
          </label>
        )}
        <label>{t("note")} {t("optional")}<input value={note} onChange={(e) => setNote(e.target.value)} /></label>
        <p className="subtle">{t("correctionNote")}</p>
        {error && <p className="error-text" role="alert">{error}</p>}
        <button className="button primary" disabled={busy}>{busy ? t("preparing") : t("reviewBtn")}</button>
      </form>
    </Sheet>
  );
}
