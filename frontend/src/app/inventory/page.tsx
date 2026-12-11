"use client";

import { FormEvent, Suspense, useCallback, useEffect, useState } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import { Archive, PackagePlus, PenLine, Plus, Scale, Search, X } from "lucide-react";
import { useSession } from "@/components/AppShell";
import { CommandReviewPanel } from "@/components/CommandReviewPanel";
import { useLang } from "@/lib/lang-context";
import {
  api,
  Command,
  errorText,
  localDateTime,
  money,
  Page,
  Product,
  qty,
  reasonUrdu,
  stockStatus,
  UNIT_CODES,
  unitUrdu,
} from "@/lib/api";

type Filter = "all" | "low_out" | "archived" | "removed";
const FILTERS: Array<{ value: Filter; label: string }> = [
  { value: "all", label: "سب" },
  { value: "low_out", label: "کم / ختم" },
  { value: "archived", label: "آرکائیو" },
];

export default function InventoryPage() {
  return (
    <Suspense fallback={<div className="empty-state">فہرست کھل رہی ہے…</div>}>
      <Inventory />
    </Suspense>
  );
}

function Inventory() {
  const { role } = useSession();
  const { t } = useLang();
  const router = useRouter();
  const params = useSearchParams();
  const [filter, setFilter] = useState<Filter>("all");
  const [search, setSearch] = useState("");
  const [query, setQuery] = useState("");
  const [products, setProducts] = useState<Product[]>([]);
  const [total, setTotal] = useState(0);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [selected, setSelected] = useState<Product | null>(null);
  const [adding, setAdding] = useState(false);
  const [command, setCommand] = useState<Command | null>(null);
  const canSeeCost = role === "owner" || role === "manager";

  const load = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const search = new URLSearchParams({ status: filter, page_size: "100" });
      if (query) search.set("search", query);
      const page = await api<Page<Product>>(`/products?${search}`);
      setProducts(page.items);
      setTotal(page.total);
    } catch (cause) {
      setError(errorText(cause, t("listFailed")));
    } finally {
      setLoading(false);
    }
  }, [filter, query]);

  useEffect(() => {
    void load();
  }, [load]);

  useEffect(() => {
    const id = params.get("product");
    if (!id) return;
    api<Product>(`/products/${id}`).then(setSelected).catch(() => undefined);
  }, [params]);

  const closeDetail = () => {
    setSelected(null);
    if (params.get("product")) router.replace("/inventory");
  };

  const onCommand = (next: Command) => {
    setSelected(null);
    setAdding(false);
    setCommand(next);
  };

  return (
    <div className="page-stack">
      <div className="toolbar">
        <form className="search-box" role="search" onSubmit={(event) => { event.preventDefault(); setQuery(search.trim()); }}>
          <Search size={20} aria-hidden="true" />
          <input aria-label={t("searchLabel")} placeholder={t("searchProduct")} value={search}
            onChange={(event) => { setSearch(event.target.value); if (!event.target.value) setQuery(""); }} />
        </form>
        {canSeeCost && (
          <button className="button primary add-entry" onClick={() => setAdding(true)}>
            <Plus size={19} /> {t("newProduct")}
          </button>
        )}
      </div>

      <div className="filter-row" role="group" aria-label={t("colStatus")}>
        <button className={`filter-chip ${filter === "all" ? "active" : ""}`} aria-pressed={filter === "all"} onClick={() => setFilter("all")}>{t("filterAll")}</button>
        <button className={`filter-chip ${filter === "low_out" ? "active" : ""}`} aria-pressed={filter === "low_out"} onClick={() => setFilter("low_out")}>{t("filterLowOut")}</button>
        <button className={`filter-chip ${filter === "archived" ? "active" : ""}`} aria-pressed={filter === "archived"} onClick={() => setFilter("archived")}>{t("filterArchived")}</button>
        <button className={`filter-chip quiet ${filter === "removed" ? "active" : ""}`} aria-pressed={filter === "removed"} onClick={() => setFilter("removed")}>{t("filterRemoved")}</button>
      </div>

      {error && <div className="card error-box" role="alert">{error}</div>}
      {filter === "removed" && <p className="subtle">{t("removedNote")}</p>}

      {!loading && !products.length && (
        <div className="card empty-state">
          <strong>{query ? t("noProductFound") : filter === "all" ? t("noProducts") : t("noProductsInList")}</strong>
          {filter === "all" && !query && <span>{t("addFirstProduct")}</span>}
        </div>
      )}

      <div className="product-list only-mobile">
        {products.map((product) => (
          <ProductCard key={product.id} product={product} onOpen={() => setSelected(product)} />
        ))}
      </div>

      {products.length > 0 && (
        <div className="table-wrap card only-desktop">
          <table className="data-table">
            <caption className="visually-hidden">{t("page_inventory")}</caption>
            <thead>
              <tr>
                <th scope="col">{t("colProduct")}</th>
                <th scope="col" className="numeric">{t("colStock")}</th>
                <th scope="col">{t("colStatus")}</th>
                <th scope="col" className="numeric">{t("colSellPrice")}</th>
                {canSeeCost && <th scope="col" className="numeric">{t("colBuyPrice")}</th>}
                <th scope="col"><span className="visually-hidden">{t("colAction")}</span></th>
              </tr>
            </thead>
            <tbody>
              {products.map((product) => {
                const status = stockStatus(product);
                return (
                  <tr key={product.id}>
                    <td><span className="product-name-ur">{product.name_ur}</span><span className="product-name-en" dir="ltr">{product.name_en}</span></td>
                    <td className="numeric" dir="ltr">{qty(product.current_stock)} {unitUrdu(product.unit_code)}</td>
                    <td><span className={`status-pill tone-${status.tone}`}>{status.label}</span></td>
                    <td className="numeric" dir="ltr">{product.selling_price ? money(product.selling_price) : "—"}</td>
                    {canSeeCost && <td className="numeric" dir="ltr">{product.purchase_price ? money(product.purchase_price) : "—"}</td>}
                    <td><button className="quiet-button" onClick={() => setSelected(product)}>{t("detailBtn")}</button></td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}
      {loading && <div className="empty-state" role="status">{t("listLoading")}</div>}
      {!loading && total > products.length && <p className="subtle">{t("showingFirst").replace("{n}", String(products.length))}</p>}

      {selected && <ProductDetail product={selected} onClose={closeDetail} onCommand={onCommand} onChanged={load} />}
      {adding && <AddProductSheet onClose={() => setAdding(false)} onCommand={onCommand} />}
      {command && (
        <CommandReviewPanel
          initialCommand={command}
          onClose={() => { setCommand(null); void load(); }}
          onSaved={() => void load()}
        />
      )}
    </div>
  );
}

function ProductCard({ product, onOpen }: { product: Product; onOpen: () => void }) {
  const status = stockStatus(product);
  return (
    <button className="card product-card" onClick={onOpen}>
      <div>
        <span className="product-name-ur">{product.name_ur}</span>
        <span className="product-name-en" dir="ltr">{product.name_en}</span>
      </div>
      <div className="product-stock" dir="ltr">{qty(product.current_stock)} <small>{unitUrdu(product.unit_code)}</small></div>
      <div className="product-meta">
        <span className={`status-pill tone-${status.tone}`}>{status.label}</span>
        <span className="price" dir="ltr">{product.selling_price ? money(product.selling_price) : "—"}</span>
      </div>
    </button>
  );
}

function Sheet({ title, onClose, children }: { title: string; onClose: () => void; children: React.ReactNode }) {
  return (
    <div className="review-overlay" role="dialog" aria-modal="true" aria-labelledby="sheet-title">
      <section className="review-sheet card">
        <div className="sheet-heading">
          <h2 id="sheet-title">{title}</h2>
          <button className="icon-button" onClick={onClose} aria-label="بند کریں"><X /></button>
        </div>
        {children}
      </section>
    </div>
  );
}

function ProductDetail({
  product,
  onClose,
  onCommand,
  onChanged,
}: {
  product: Product;
  onClose: () => void;
  onCommand: (command: Command) => void;
  onChanged: () => Promise<void>;
}) {
  const { role } = useSession();
  const [mode, setMode] = useState<"view" | "stock" | "edit" | "archive">("view");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const status = stockStatus(product);
  const isOwner = role === "owner";
  const canEdit = (role === "owner" || role === "manager") && product.is_active;
  const recoverable = !product.is_active && product.lifecycle_state === "archived";
  const canArchive = isOwner && product.is_active && Number(product.current_stock) === 0;

  async function archive() {
    setBusy(true);
    setError("");
    try {
      await api<Product>(`/products/${product.id}`, { method: "DELETE" });
      await onChanged();
      onClose();
    } catch (cause) {
      setError(errorText(cause, "پروڈکٹ آرکائیو نہیں ہو سکا۔"));
    } finally {
      setBusy(false);
    }
  }

  return (
    <Sheet title={product.name_ur} onClose={onClose}>
      <p className="product-name-en" dir="ltr">{product.name_en}</p>
      <div className="detail-stock">
        <span>موجودہ اسٹاک</span>
        <strong dir="ltr">{qty(product.current_stock)} {unitUrdu(product.unit_code)}</strong>
        <span className={`status-pill tone-${status.tone}`}>{status.label}</span>
      </div>

      {recoverable && product.recovery_deadline && (
        <p className="attention-box">
          یہ پروڈکٹ اسٹاک ختم ہونے پر آرکائیو ہوا۔ {localDateTime(product.recovery_deadline)} تک نیا مال ڈال کر اسی پروڈکٹ کو بحال کیا جا سکتا ہے۔
        </p>
      )}
      {product.lifecycle_state === "removed" && <p className="attention-box">یہ پروڈکٹ فہرست سے ہٹ چکا ہے۔ اس کی پرانی فروخت رپورٹس میں موجود ہے۔</p>}

      {mode === "view" && (
        <>
          <div className="review-grid">
            <Line label="قیمتِ فروخت" value={product.selling_price ? money(product.selling_price) : "—"} />
            {(role === "owner" || role === "manager") && <Line label="خرید قیمت (تازہ)" value={product.purchase_price ? money(product.purchase_price) : "—"} />}
            <Line label="کم اسٹاک کی حد" value={product.low_stock_threshold ? `${qty(product.low_stock_threshold)} ${unitUrdu(product.unit_code)}` : "مقرر نہیں"} />
            <Line label="زمرہ" value={product.category ?? "—"} />
            {product.aliases && product.aliases.length > 0 && <Line label="دوسرے نام" value={product.aliases.map((item) => item.alias).join("، ")} />}
          </div>
          <div className="detail-actions">
            {isOwner && (product.is_active || recoverable) && <button className="button primary" onClick={() => setMode("stock")}><Scale size={18} /> اسٹاک درست کریں</button>}
            {canEdit && <button className="button secondary" onClick={() => setMode("edit")}><PenLine size={18} /> تفصیل بدلیں</button>}
            {canArchive && <button className="button danger" onClick={() => setMode("archive")}><Archive size={18} /> فہرست سے ہٹائیں</button>}
          </div>
        </>
      )}

      {mode === "stock" && <StockForm product={product} recoverOnly={recoverable} onCancel={() => setMode("view")} onCommand={onCommand} />}
      {mode === "edit" && <EditForm product={product} onCancel={() => setMode("view")} onCommand={onCommand} />}
      {mode === "archive" && (
        <div className="form-stack">
          <p className="attention-box">
            {product.name_ur} فہرست سے آرکائیو ہو جائے گا۔ 30 دن تک نیا مال ڈال کر اسے بحال کیا جا سکتا ہے، اس کے بعد یہ فہرست سے ہٹ جائے گا۔ فروخت کا پرانا ریکارڈ محفوظ رہے گا۔
          </p>
          <div className="review-actions">
            <button className="button secondary" onClick={() => setMode("view")} disabled={busy}>واپس</button>
            <button className="button danger" onClick={archive} disabled={busy}>{busy ? "انتظار کریں…" : "ہاں، آرکائیو کریں"}</button>
          </div>
        </div>
      )}
      {error && <p className="error-text" role="alert">{error}</p>}
    </Sheet>
  );
}

const STOCK_REASONS = ["entry_mistake", "household_use", "spoiled", "expired", "count_correction", "other"];

function StockForm({
  product,
  recoverOnly,
  onCancel,
  onCommand,
}: {
  product: Product;
  recoverOnly: boolean;
  onCancel: () => void;
  onCommand: (command: Command) => void;
}) {
  const [operation, setOperation] = useState<"add_stock" | "remove_stock" | "set_stock">("add_stock");
  const [quantity, setQuantity] = useState("");
  const [unitCost, setUnitCost] = useState(product.purchase_price ?? "");
  const [reason, setReason] = useState("");
  const [note, setNote] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const increases = operation === "add_stock" || (operation === "set_stock" && Number(quantity) > Number(product.current_stock));
  const needsReason = operation !== "add_stock";

  async function submit(event: FormEvent) {
    event.preventDefault();
    setBusy(true);
    setError("");
    try {
      const command = await api<Command>("/inventory/adjustments", {
        method: "POST",
        body: JSON.stringify({
          product_id: product.id,
          operation,
          quantity,
          unit_code: product.unit_code,
          unit_cost: increases && unitCost !== "" ? unitCost : null,
          reason_code: needsReason ? reason || null : null,
          reason_note: note || null,
        }),
      });
      onCommand(command);
    } catch (cause) {
      setError(errorText(cause, "جائزہ تیار نہیں ہو سکا۔"));
    } finally {
      setBusy(false);
    }
  }

  return (
    <form className="form-stack" onSubmit={submit}>
      <fieldset className="segmented" aria-label="کام منتخب کریں">
        <button type="button" className={operation === "add_stock" ? "active" : ""} onClick={() => setOperation("add_stock")}>نیا مال آیا</button>
        {!recoverOnly && <button type="button" className={operation === "remove_stock" ? "active" : ""} onClick={() => setOperation("remove_stock")}>کمی</button>}
        {!recoverOnly && <button type="button" className={operation === "set_stock" ? "active" : ""} onClick={() => setOperation("set_stock")}>گنتی درست کریں</button>}
      </fieldset>
      <label>{operation === "set_stock" ? `اصل گنتی (${unitUrdu(product.unit_code)})` : `مقدار (${unitUrdu(product.unit_code)})`}
        <input required inputMode="decimal" dir="ltr" value={quantity} onChange={(event) => setQuantity(event.target.value)} />
      </label>
      {increases && (
        <label>فی {unitUrdu(product.unit_code)} خرید قیمت (Rs)
          <input required inputMode="decimal" dir="ltr" value={unitCost} onChange={(event) => setUnitCost(event.target.value)} />
        </label>
      )}
      {needsReason && (
        <label>وجہ
          <select required value={reason} onChange={(event) => setReason(event.target.value)}>
            <option value="">وجہ منتخب کریں</option>
            {STOCK_REASONS.map((code) => <option key={code} value={code}>{reasonUrdu(code)}</option>)}
          </select>
        </label>
      )}
      {needsReason && reason === "sale" && <p className="subtle">گاہک کو فروخت کے لیے &quot;فروخت&quot; صفحے سے اندراج کریں۔</p>}
      {needsReason && (
        <label>نوٹ {reason === "other" ? "(ضروری)" : "(اختیاری)"}
          <input required={reason === "other"} value={note} onChange={(event) => setNote(event.target.value)} />
        </label>
      )}
      {reason === "entry_mistake" && <p className="subtle">غلط اندراج میں متعلقہ فروخت بھی اسی مقدار سے کم ہوگی۔ اگر کئی فروخت ممکن ہوں تو آپ سے پوچھا جائے گا۔</p>}
      {error && <p className="error-text" role="alert">{error}</p>}
      <div className="review-actions">
        <button type="button" className="button secondary" onClick={onCancel}>واپس</button>
        <button className="button primary" disabled={busy}>{busy ? "تیار ہو رہا ہے…" : "جائزہ دیکھیں"}</button>
      </div>
    </form>
  );
}

function EditForm({ product, onCancel, onCommand }: { product: Product; onCancel: () => void; onCommand: (command: Command) => void }) {
  const [form, setForm] = useState({
    name_ur: product.name_ur,
    name_en: product.name_en,
    selling_price: product.selling_price ?? "",
    low_stock_threshold: product.low_stock_threshold ?? "",
    category: product.category ?? "",
  });
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  async function submit(event: FormEvent) {
    event.preventDefault();
    const changes: Record<string, string> = {};
    if (form.name_ur !== product.name_ur) changes.name_ur = form.name_ur;
    if (form.name_en !== product.name_en) changes.name_en = form.name_en;
    if (form.selling_price !== (product.selling_price ?? "")) changes.selling_price = form.selling_price;
    if (form.low_stock_threshold !== (product.low_stock_threshold ?? "")) changes.low_stock_threshold = form.low_stock_threshold;
    if (form.category !== (product.category ?? "")) changes.category = form.category;
    if (!Object.keys(changes).length) {
      setError("کوئی تبدیلی نہیں کی گئی۔");
      return;
    }
    setBusy(true);
    setError("");
    try {
      onCommand(await api<Command>(`/products/${product.id}`, { method: "PATCH", body: JSON.stringify(changes) }));
    } catch (cause) {
      setError(errorText(cause, "جائزہ تیار نہیں ہو سکا۔"));
    } finally {
      setBusy(false);
    }
  }

  const field = (key: keyof typeof form) => ({
    value: form[key],
    onChange: (event: React.ChangeEvent<HTMLInputElement>) => setForm({ ...form, [key]: event.target.value }),
  });

  return (
    <form className="form-stack" onSubmit={submit}>
      <label>اردو نام<input required {...field("name_ur")} /></label>
      <label>English name<input required dir="ltr" {...field("name_en")} /></label>
      <div className="field-grid">
        <label>قیمتِ فروخت (Rs)<input inputMode="decimal" dir="ltr" {...field("selling_price")} /></label>
        <label>کم اسٹاک کی حد<input inputMode="decimal" dir="ltr" {...field("low_stock_threshold")} /></label>
      </div>
      <label>زمرہ (اختیاری)<input {...field("category")} /></label>
      {error && <p className="error-text" role="alert">{error}</p>}
      <div className="review-actions">
        <button type="button" className="button secondary" onClick={onCancel}>واپس</button>
        <button className="button primary" disabled={busy}>{busy ? "تیار ہو رہا ہے…" : "جائزہ دیکھیں"}</button>
      </div>
    </form>
  );
}

function AddProductSheet({ onClose, onCommand }: { onClose: () => void; onCommand: (command: Command) => void }) {
  const { role } = useSession();
  const [form, setForm] = useState({
    name_ur: "",
    name_en: "",
    unit_code: "piece",
    selling_price: "",
    initial_stock: "0",
    purchase_price: "",
    low_stock_threshold: "",
    category: "",
  });
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const hasStock = Number(form.initial_stock) > 0;

  async function submit(event: FormEvent) {
    event.preventDefault();
    setBusy(true);
    setError("");
    try {
      const command = await api<Command>("/products", {
        method: "POST",
        body: JSON.stringify({
          name: form.name_en || form.name_ur,
          name_ur: form.name_ur,
          name_en: form.name_en,
          unit_code: form.unit_code,
          selling_price: form.selling_price,
          initial_stock: form.initial_stock || "0",
          purchase_price: hasStock ? form.purchase_price : null,
          low_stock_threshold: form.low_stock_threshold || null,
          category: form.category || null,
        }),
      });
      onCommand(command);
    } catch (cause) {
      setError(errorText(cause, "پروڈکٹ کا جائزہ تیار نہیں ہو سکا۔"));
    } finally {
      setBusy(false);
    }
  }

  const field = (key: keyof typeof form) => ({
    value: form[key],
    onChange: (event: React.ChangeEvent<HTMLInputElement | HTMLSelectElement>) => setForm({ ...form, [key]: event.target.value }),
  });

  return (
    <Sheet title="نیا پروڈکٹ" onClose={onClose}>
      <p className="subtle">آپ مائیک سے بول کر بھی پروڈکٹ درج کر سکتے ہیں۔ محفوظ کرنے سے پہلے جائزہ دکھایا جائے گا۔</p>
      <form className="form-stack" onSubmit={submit}>
        <label>اردو نام<input required {...field("name_ur")} /></label>
        <label>English name<input required dir="ltr" {...field("name_en")} /></label>
        <div className="field-grid">
          <label>اکائی
            <select {...field("unit_code")}>{UNIT_CODES.map((code) => <option key={code} value={code}>{unitUrdu(code)}</option>)}</select>
          </label>
          <label>قیمتِ فروخت (Rs)<input required inputMode="decimal" dir="ltr" {...field("selling_price")} /></label>
        </div>
        {role === "owner" && (
          <div className="field-grid">
            <label>ابتدائی اسٹاک<input inputMode="decimal" dir="ltr" {...field("initial_stock")} /></label>
            {hasStock && <label>فی اکائی خرید قیمت (Rs)<input required inputMode="decimal" dir="ltr" {...field("purchase_price")} /></label>}
          </div>
        )}
        <details>
          <summary>مزید تفصیل (اختیاری)</summary>
          <div className="field-grid">
            <label>کم اسٹاک کی حد<input inputMode="decimal" dir="ltr" {...field("low_stock_threshold")} /></label>
            <label>زمرہ<input {...field("category")} /></label>
          </div>
        </details>
        {error && <p className="error-text" role="alert">{error}</p>}
        <button className="button primary" disabled={busy}><PackagePlus size={18} /> {busy ? "تیار ہو رہا ہے…" : "جائزہ دیکھیں"}</button>
      </form>
    </Sheet>
  );
}

function Line({ label, value }: { label: string; value: React.ReactNode }) {
  return <div className="review-row"><span>{label}</span><strong>{value}</strong></div>;
}
