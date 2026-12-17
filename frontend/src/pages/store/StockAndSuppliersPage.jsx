import React, { useEffect, useState } from "react";
import { Plus, X } from "lucide-react";
import { formatINRCompact, storeApi } from "../../api/storeClient";

export function StockEntryPage({ userRole, isSuperAdmin = false }) {
  const isAdmin = Boolean(isSuperAdmin);
  const [mode, setMode] = useState("PURCHASE"); // PURCHASE | ADJUSTMENT
  const [suppliers, setSuppliers] = useState([]);
  const [products, setProducts] = useState([]);
  const [purchases, setPurchases] = useState([]);
  const [msg, setMsg] = useState("");

  const [purForm, setPurForm] = useState({
    supplier_id: "",
    supplier_invoice_number: "",
    purchase_date: new Date().toLocaleDateString("en-CA"),
    notes: "",
    items: [],
  });

  const [adjForm, setAdjForm] = useState({
    product_id: "",
    variant_id: "",
    movement_type: "STOCK_ENTRY",
    quantity_change: "1",
    reason: "",
  });

  const loadAll = async () => {
    const [s, p, pur] = await Promise.all([
      storeApi.suppliers(),
      storeApi.products({ active_only: "true" }),
      storeApi.purchases(),
    ]);
    setSuppliers(s || []);
    setProducts(p || []);
    setPurchases(pur || []);
    if (s?.length && !purForm.supplier_id) {
      setPurForm((prev) => ({ ...prev, supplier_id: s[0].id }));
    }
  };

  useEffect(() => {
    loadAll();
  }, []);

  const addPurchaseRow = (prodId) => {
    const p = products.find((x) => x.id === prodId);
    if (!p) return;
    const firstVar = p.has_variants ? p.variants?.[0] : null;
    setPurForm((prev) => ({
      ...prev,
      items: [
        ...prev.items,
        {
          product_id: p.id,
          variant_id: firstVar?.id || "",
          quantity: 10,
          purchase_rate: firstVar ? firstVar.purchase_rate : p.purchase_rate,
        },
      ],
    }));
  };

  const handlePurchaseSubmit = async (e) => {
    e.preventDefault();
    setMsg("");
    try {
      const res = await storeApi.createStockEntryOrPurchase(purForm);
      setMsg(`Recorded supplier purchase ${res.purchase_number} (${formatINRCompact(res.total_amount)})`);
      setPurForm((prev) => ({ ...prev, supplier_invoice_number: "", notes: "", items: [] }));
      loadAll();
    } catch (err) {
      alert(err.message);
    }
  };

  const handleAdjSubmit = async (e) => {
    e.preventDefault();
    setMsg("");
    try {
      let delta = parseInt(adjForm.quantity_change || "0", 10);
      if (["DAMAGED", "MISSING"].includes(adjForm.movement_type) && delta > 0) {
        delta = -delta;
      }
      await storeApi.createStockEntryOrPurchase({ ...adjForm, quantity_change: delta });
      setMsg("Stock movement recorded.");
      setAdjForm({ ...adjForm, quantity_change: "1", reason: "" });
      loadAll();
    } catch (err) {
      alert(err.message);
    }
  };

  const adjProd = products.find((p) => p.id === adjForm.product_id);

  return (
    <div className="space-y-3">
      {msg && (
        <div className="px-3 py-2 bg-emerald-50 border border-emerald-200 text-emerald-900 text-xs font-medium rounded-sm">
          {msg}
        </div>
      )}

      {!isAdmin && (
        <div className="px-3 py-2 bg-amber-50 border border-amber-200 text-amber-900 text-xs rounded-sm">
          Read-only view: Only Administrators can record stock purchases or adjustments.
        </div>
      )}

      <div className="flex gap-1 border-b border-slate-200 pb-2">
        <button
          type="button"
          onClick={() => setMode("PURCHASE")}
          className={`px-3 py-1.5 text-xs font-semibold rounded-sm border ${
            mode === "PURCHASE" ? "bg-slate-900 text-white border-slate-900" : "bg-white border-slate-300"
          }`}
        >
          Supplier Purchase Entry
        </button>
        <button
          type="button"
          onClick={() => setMode("ADJUSTMENT")}
          className={`px-3 py-1.5 text-xs font-semibold rounded-sm border ${
            mode === "ADJUSTMENT" ? "bg-slate-900 text-white border-slate-900" : "bg-white border-slate-300"
          }`}
        >
          Direct Stock Entry / Damaged / Missing
        </button>
      </div>

      {isAdmin && mode === "PURCHASE" && (
        <form onSubmit={handlePurchaseSubmit} className="bg-white border border-slate-200 rounded-sm p-3 space-y-3 text-xs">
          <div className="grid grid-cols-1 sm:grid-cols-4 gap-2">
            <div>
              <label className="block font-semibold mb-0.5">Supplier *</label>
              <select
                required
                value={purForm.supplier_id}
                onChange={(e) => setPurForm({ ...purForm, supplier_id: e.target.value })}
                className="w-full px-2 py-1.5 border border-slate-300 rounded-sm bg-white"
              >
                <option value="">Select Supplier</option>
                {suppliers.map((s) => (
                  <option key={s.id} value={s.id}>
                    {s.supplier_name} {s.company_name ? `(${s.company_name})` : ""}
                  </option>
                ))}
              </select>
            </div>
            <div>
              <label className="block font-semibold mb-0.5">Supplier Invoice No</label>
              <input
                value={purForm.supplier_invoice_number}
                onChange={(e) => setPurForm({ ...purForm, supplier_invoice_number: e.target.value })}
                className="w-full px-2 py-1.5 border border-slate-300 rounded-sm"
              />
            </div>
            <div>
              <label className="block font-semibold mb-0.5">Purchase Date</label>
              <input
                type="date"
                value={purForm.purchase_date}
                onChange={(e) => setPurForm({ ...purForm, purchase_date: e.target.value })}
                className="w-full px-2 py-1.5 border border-slate-300 rounded-sm"
              />
            </div>
            <div>
              <label className="block font-semibold mb-0.5">Add Product</label>
              <select
                value=""
                onChange={(e) => addPurchaseRow(e.target.value)}
                className="w-full px-2 py-1.5 border border-slate-300 rounded-sm bg-white"
              >
                <option value="">+ Select product...</option>
                {products.map((p) => (
                  <option key={p.id} value={p.id}>
                    {p.product_code} - {p.name}
                  </option>
                ))}
              </select>
            </div>
          </div>

          {purForm.items.length > 0 && (
            <table className="w-full text-xs border border-slate-200">
              <thead className="bg-slate-100">
                <tr>
                  <th className="p-1.5 text-left">Product</th>
                  <th className="p-1.5 text-left">Variant / Size</th>
                  <th className="p-1.5 text-right">Qty</th>
                  <th className="p-1.5 text-right">Purchase Rate ₹</th>
                  <th className="p-1.5"></th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {purForm.items.map((it, idx) => {
                  const p = products.find((x) => x.id === it.product_id);
                  return (
                    <tr key={idx}>
                      <td className="p-1.5 font-medium">{p?.name}</td>
                      <td className="p-1.5">
                        {p?.has_variants ? (
                          <select
                            value={it.variant_id}
                            onChange={(e) =>
                              setPurForm((prev) => ({
                                ...prev,
                                items: prev.items.map((r, i) =>
                                  i === idx ? { ...r, variant_id: e.target.value } : r
                                ),
                              }))
                            }
                            className="px-2 py-1 border border-slate-300 rounded-sm bg-white"
                          >
                            {(p.variants || []).map((v) => (
                              <option key={v.id} value={v.id}>
                                Size {v.size_label}
                              </option>
                            ))}
                          </select>
                        ) : (
                          "—"
                        )}
                      </td>
                      <td className="p-1.5 text-right">
                        <input
                          type="number"
                          min={1}
                          value={it.quantity}
                          onChange={(e) =>
                            setPurForm((prev) => ({
                              ...prev,
                              items: prev.items.map((r, i) =>
                                i === idx ? { ...r, quantity: Number(e.target.value || 1) } : r
                              ),
                            }))
                          }
                          className="w-20 px-1.5 py-1 border border-slate-300 rounded-sm text-right"
                        />
                      </td>
                      <td className="p-1.5 text-right">
                        <input
                          type="number"
                          step="0.01"
                          value={it.purchase_rate}
                          onChange={(e) =>
                            setPurForm((prev) => ({
                              ...prev,
                              items: prev.items.map((r, i) =>
                                i === idx ? { ...r, purchase_rate: e.target.value } : r
                              ),
                            }))
                          }
                          className="w-24 px-1.5 py-1 border border-slate-300 rounded-sm text-right"
                        />
                      </td>
                      <td className="p-1.5 text-right">
                        <button
                          type="button"
                          onClick={() =>
                            setPurForm((prev) => ({
                              ...prev,
                              items: prev.items.filter((_, i) => i !== idx),
                            }))
                          }
                          className="text-red-600"
                        >
                          <X className="w-3.5 h-3.5" />
                        </button>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          )}

          <div className="flex justify-end">
            <button
              type="submit"
              disabled={!purForm.supplier_id || purForm.items.length === 0}
              className="px-4 py-1.5 bg-slate-900 disabled:opacity-50 text-white font-semibold rounded-sm"
            >
              Save Supplier Purchase & Add Stock
            </button>
          </div>
        </form>
      )}

      {isAdmin && mode === "ADJUSTMENT" && (
        <form onSubmit={handleAdjSubmit} className="bg-white border border-slate-200 rounded-sm p-3 grid grid-cols-1 sm:grid-cols-5 gap-2 items-end text-xs">
          <div>
            <label className="block font-semibold mb-0.5">Product *</label>
            <select
              required
              value={adjForm.product_id}
              onChange={(e) => setAdjForm({ ...adjForm, product_id: e.target.value, variant_id: "" })}
              className="w-full px-2 py-1.5 border border-slate-300 rounded-sm bg-white"
            >
              <option value="">Select Product</option>
              {products.map((p) => (
                <option key={p.id} value={p.id}>
                  {p.name}
                </option>
              ))}
            </select>
          </div>
          {adjProd?.has_variants && (
            <div>
              <label className="block font-semibold mb-0.5">Size Variant *</label>
              <select
                required
                value={adjForm.variant_id}
                onChange={(e) => setAdjForm({ ...adjForm, variant_id: e.target.value })}
                className="w-full px-2 py-1.5 border border-slate-300 rounded-sm bg-white"
              >
                <option value="">Select Size</option>
                {(adjProd.variants || []).map((v) => (
                  <option key={v.id} value={v.id}>
                    Size {v.size_label} (Stk: {v.available_stock})
                  </option>
                ))}
              </select>
            </div>
          )}
          <div>
            <label className="block font-semibold mb-0.5">Movement Type</label>
            <select
              value={adjForm.movement_type}
              onChange={(e) => setAdjForm({ ...adjForm, movement_type: e.target.value })}
              className="w-full px-2 py-1.5 border border-slate-300 rounded-sm bg-white"
            >
              <option value="STOCK_ENTRY">New Stock Entry (+)</option>
              <option value="MANUAL_ADJUSTMENT">Manual Adjustment (+/-)</option>
              <option value="DAMAGED">Damaged Stock (-)</option>
              <option value="MISSING">Missing Stock (-)</option>
            </select>
          </div>
          <div>
            <label className="block font-semibold mb-0.5">Quantity</label>
            <input
              type="number"
              required
              value={adjForm.quantity_change}
              onChange={(e) => setAdjForm({ ...adjForm, quantity_change: e.target.value })}
              className="w-full px-2 py-1.5 border border-slate-300 rounded-sm"
            />
          </div>
          <div>
            <label className="block font-semibold mb-0.5">Reason *</label>
            <input
              required
              value={adjForm.reason}
              onChange={(e) => setAdjForm({ ...adjForm, reason: e.target.value })}
              placeholder="Reason / Note"
              className="w-full px-2 py-1.5 border border-slate-300 rounded-sm"
            />
          </div>
          <div className="sm:col-span-5 flex justify-end">
            <button type="submit" className="px-4 py-1.5 bg-slate-900 text-white font-semibold rounded-sm">
              Record Stock Movement
            </button>
          </div>
        </form>
      )}

      {/* Recent Supplier Purchases */}
      <div className="bg-white border border-slate-200 rounded-sm overflow-x-auto">
        <div className="px-3 py-2 border-b border-slate-200 text-xs font-bold uppercase text-slate-700">
          Supplier Purchase History
        </div>
        <table className="w-full text-xs border-collapse">
          <thead className="bg-slate-50 border-b border-slate-200">
            <tr>
              <th className="text-left px-3 py-2">Purchase No</th>
              <th className="text-left px-2 py-2">Date</th>
              <th className="text-left px-2 py-2">Supplier</th>
              <th className="text-left px-2 py-2">Invoice No</th>
              <th className="text-right px-2 py-2">Items</th>
              <th className="text-right px-3 py-2">Total (₹)</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {purchases.map((pur) => (
              <tr key={pur.id}>
                <td className="px-3 py-1.5 font-mono font-semibold">{pur.purchase_number}</td>
                <td className="px-2 py-1.5">{pur.purchase_date}</td>
                <td className="px-2 py-1.5">{pur.supplier_name}</td>
                <td className="px-2 py-1.5">{pur.supplier_invoice_number || "—"}</td>
                <td className="px-2 py-1.5 text-right">{(pur.items || []).length}</td>
                <td className="px-3 py-1.5 text-right font-mono font-semibold">{formatINRCompact(pur.total_amount)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}

export function StockManagementPage({ userRole, isSuperAdmin = false }) {
  const isAdmin = Boolean(isSuperAdmin);
  const [tab, setTab] = useState("LEVELS"); // LEVELS | MOVEMENTS | VERIFY
  const [products, setProducts] = useState([]);
  const [movements, setMovements] = useState([]);
  const [verifyCounts, setVerifyCounts] = useState({});
  const [msg, setMsg] = useState("");

  const loadAll = async () => {
    const [p, m] = await Promise.all([storeApi.products({ active_only: "true" }), storeApi.stockMovements()]);
    setProducts(p || []);
    setMovements(m || []);
  };

  useEffect(() => {
    loadAll();
  }, []);

  const handleSaveVerification = async () => {
    const entries = Object.entries(verifyCounts)
      .filter(([, v]) => v !== "" && v !== undefined)
      .map(([key, physical_count]) => {
        const [product_id, variant_id] = key.split(":");
        return {
          product_id,
          variant_id: variant_id === "base" ? null : variant_id,
          physical_count: Number(physical_count),
        };
      });
    if (entries.length === 0) return;
    try {
      const res = await storeApi.verifyStock({ entries, reason: "Physical stock verification" });
      setMsg(`Physical stock verified. Adjustments recorded: ${res.adjusted_count}`);
      setVerifyCounts({});
      loadAll();
    } catch (err) {
      alert(err.message);
    }
  };

  return (
    <div className="space-y-3">
      {msg && (
        <div className="px-3 py-2 bg-emerald-50 border border-emerald-200 text-emerald-900 text-xs rounded-sm">
          {msg}
        </div>
      )}

      <div className="flex flex-wrap gap-1 border-b border-slate-200 pb-2">
        {[
          { id: "LEVELS", label: "Current Stock & Alerts" },
          { id: "MOVEMENTS", label: "Stock Movement History" },
          ...(isAdmin ? [{ id: "VERIFY", label: "Physical Stock Verification" }] : []),
        ].map((t) => (
          <button
            key={t.id}
            type="button"
            onClick={() => setTab(t.id)}
            className={`px-3 py-1.5 text-xs font-semibold border rounded-sm ${
              tab === t.id ? "bg-slate-900 text-white border-slate-900" : "bg-white border-slate-300"
            }`}
          >
            {t.label}
          </button>
        ))}
      </div>

      {tab === "LEVELS" && (
        <div className="bg-white border border-slate-200 rounded-sm overflow-x-auto">
          <table className="w-full text-xs border-collapse">
            <thead className="bg-slate-100 border-b border-slate-200">
              <tr>
                <th className="text-left px-3 py-2">Code</th>
                <th className="text-left px-2 py-2">Product</th>
                <th className="text-left px-2 py-2">Variant / Size</th>
                <th className="text-right px-2 py-2">Available</th>
                <th className="text-right px-2 py-2">Min Level</th>
                <th className="text-left px-3 py-2">Alert</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {products.flatMap((p) =>
                p.has_variants && p.variants?.length
                  ? p.variants.map((v) => ({
                      key: v.id,
                      code: p.product_code,
                      name: p.name,
                      variant: `Size ${v.size_label}`,
                      stock: v.available_stock,
                      min: v.minimum_stock_level,
                    }))
                  : [
                      {
                        key: p.id,
                        code: p.product_code,
                        name: p.name,
                        variant: "—",
                        stock: p.available_stock,
                        min: p.minimum_stock_level,
                      },
                    ]
              ).map((r) => (
                <tr key={r.key} className="hover:bg-slate-50">
                  <td className="px-3 py-1.5 font-mono">{r.code}</td>
                  <td className="px-2 py-1.5 font-medium">{r.name}</td>
                  <td className="px-2 py-1.5">{r.variant}</td>
                  <td className="px-2 py-1.5 text-right font-mono font-bold">{r.stock}</td>
                  <td className="px-2 py-1.5 text-right font-mono">{r.min}</td>
                  <td className="px-3 py-1.5">
                    {r.stock <= 0 ? (
                      <span className="px-1.5 py-0.5 bg-red-100 text-red-800 text-[10px] font-bold rounded-sm">
                        OUT OF STOCK
                      </span>
                    ) : r.stock <= r.min ? (
                      <span className="px-1.5 py-0.5 bg-amber-100 text-amber-800 text-[10px] font-bold rounded-sm">
                        LOW STOCK
                      </span>
                    ) : (
                      <span className="text-emerald-700 text-[11px] font-semibold">OK</span>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {tab === "MOVEMENTS" && (
        <div className="bg-white border border-slate-200 rounded-sm overflow-x-auto">
          <table className="w-full text-xs border-collapse">
            <thead className="bg-slate-100 border-b border-slate-200">
              <tr>
                <th className="text-left px-3 py-2">Date</th>
                <th className="text-left px-2 py-2">Product</th>
                <th className="text-left px-2 py-2">Variant</th>
                <th className="text-left px-2 py-2">Type</th>
                <th className="text-right px-2 py-2">Change</th>
                <th className="text-right px-2 py-2">Before → After</th>
                <th className="text-left px-2 py-2">Ref</th>
                <th className="text-left px-2 py-2">User</th>
                <th className="text-left px-3 py-2">Reason</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {movements.map((m) => (
                <tr key={m.id}>
                  <td className="px-3 py-1.5 text-slate-600">{new Date(m.created_at).toLocaleString("en-GB")}</td>
                  <td className="px-2 py-1.5 font-medium">{m.product_name}</td>
                  <td className="px-2 py-1.5">{m.variant_label || "—"}</td>
                  <td className="px-2 py-1.5 font-mono text-[11px]">{m.movement_type}</td>
                  <td className={`px-2 py-1.5 text-right font-mono font-bold ${m.quantity_change < 0 ? "text-red-700" : "text-emerald-700"}`}>
                    {m.quantity_change > 0 ? `+${m.quantity_change}` : m.quantity_change}
                  </td>
                  <td className="px-2 py-1.5 text-right font-mono">
                    {m.quantity_before} → {m.quantity_after}
                  </td>
                  <td className="px-2 py-1.5 font-mono">{m.reference_number || "—"}</td>
                  <td className="px-2 py-1.5">{m.performed_by_username}</td>
                  <td className="px-3 py-1.5 text-slate-600">{m.reason}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {tab === "VERIFY" && isAdmin && (
        <div className="bg-white border border-slate-200 rounded-sm p-3 space-y-2">
          <div className="flex items-center justify-between">
            <div className="text-xs text-slate-600">
              Enter physically counted quantities; differences will be logged as PHYSICAL_VERIFICATION adjustments.
            </div>
            <button
              type="button"
              onClick={handleSaveVerification}
              className="px-3 py-1.5 text-xs font-semibold bg-slate-900 text-white rounded-sm"
            >
              Apply Physical Counts
            </button>
          </div>
          <table className="w-full text-xs border-collapse border border-slate-200">
            <thead className="bg-slate-100">
              <tr>
                <th className="p-2 text-left">Product</th>
                <th className="p-2 text-left">Size</th>
                <th className="p-2 text-right">System Stock</th>
                <th className="p-2 text-right">Physical Count</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {products.flatMap((p) =>
                p.has_variants && p.variants?.length
                  ? p.variants.map((v) => ({
                      key: `${p.id}:${v.id}`,
                      name: p.name,
                      variant: v.size_label,
                      stock: v.available_stock,
                    }))
                  : [{ key: `${p.id}:base`, name: p.name, variant: "—", stock: p.available_stock }]
              ).map((r) => (
                <tr key={r.key}>
                  <td className="p-1.5 font-medium">{r.name}</td>
                  <td className="p-1.5">{r.variant}</td>
                  <td className="p-1.5 text-right font-mono">{r.stock}</td>
                  <td className="p-1.5 text-right">
                    <input
                      type="number"
                      min="0"
                      placeholder={String(r.stock)}
                      value={verifyCounts[r.key] ?? ""}
                      onChange={(e) => setVerifyCounts({ ...verifyCounts, [r.key]: e.target.value })}
                      className="w-24 px-2 py-1 border border-slate-300 rounded-sm text-right font-mono"
                    />
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}

export function SuppliersPage({ userRole, isSuperAdmin = false }) {
  const isAdmin = Boolean(isSuperAdmin);
  const [suppliers, setSuppliers] = useState([]);
  const [form, setForm] = useState({ supplier_name: "", company_name: "", phone_number: "", address: "" });

  const load = () => storeApi.suppliers().then(setSuppliers).catch(() => {});
  useEffect(() => {
    load();
  }, []);

  const handleAdd = async (e) => {
    e.preventDefault();
    try {
      await storeApi.createSupplier(form);
      setForm({ supplier_name: "", company_name: "", phone_number: "", address: "" });
      load();
    } catch (err) {
      alert(err.message);
    }
  };

  return (
    <div className="space-y-3">
      {isAdmin && (
        <form onSubmit={handleAdd} className="bg-white border border-slate-200 rounded-sm p-3 grid grid-cols-1 sm:grid-cols-5 gap-2 items-end text-xs">
          <div>
            <label className="block font-semibold mb-0.5">Supplier Name *</label>
            <input
              required
              value={form.supplier_name}
              onChange={(e) => setForm({ ...form, supplier_name: e.target.value })}
              className="w-full px-2 py-1.5 border border-slate-300 rounded-sm"
            />
          </div>
          <div>
            <label className="block font-semibold mb-0.5">Company Name</label>
            <input
              value={form.company_name}
              onChange={(e) => setForm({ ...form, company_name: e.target.value })}
              className="w-full px-2 py-1.5 border border-slate-300 rounded-sm"
            />
          </div>
          <div>
            <label className="block font-semibold mb-0.5">Phone Number</label>
            <input
              value={form.phone_number}
              onChange={(e) => setForm({ ...form, phone_number: e.target.value })}
              className="w-full px-2 py-1.5 border border-slate-300 rounded-sm"
            />
          </div>
          <div>
            <label className="block font-semibold mb-0.5">Address</label>
            <input
              value={form.address}
              onChange={(e) => setForm({ ...form, address: e.target.value })}
              className="w-full px-2 py-1.5 border border-slate-300 rounded-sm"
            />
          </div>
          <button type="submit" className="inline-flex items-center justify-center gap-1 py-1.5 px-3 bg-slate-900 text-white font-semibold rounded-sm">
            <Plus className="w-3.5 h-3.5" />
            Add Supplier
          </button>
        </form>
      )}

      <div className="bg-white border border-slate-200 rounded-sm overflow-x-auto">
        <table className="w-full text-xs border-collapse">
          <thead className="bg-slate-100 border-b border-slate-200">
            <tr>
              <th className="text-left px-3 py-2">Supplier Name</th>
              <th className="text-left px-2 py-2">Company</th>
              <th className="text-left px-2 py-2">Phone</th>
              <th className="text-left px-2 py-2">Address</th>
              <th className="text-right px-2 py-2">Purchases</th>
              <th className="text-right px-3 py-2">Total Purchased</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {suppliers.map((s) => (
              <tr key={s.id}>
                <td className="px-3 py-1.5 font-semibold">{s.supplier_name}</td>
                <td className="px-2 py-1.5">{s.company_name || "—"}</td>
                <td className="px-2 py-1.5">{s.phone_number || "—"}</td>
                <td className="px-2 py-1.5">{s.address || "—"}</td>
                <td className="px-2 py-1.5 text-right font-mono">{s.purchase_count || 0}</td>
                <td className="px-3 py-1.5 text-right font-mono font-semibold">{formatINRCompact(s.total_purchased || 0)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
