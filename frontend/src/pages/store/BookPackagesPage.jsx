import React, { useEffect, useState } from "react";
import { Plus, Trash2, X } from "lucide-react";
import { formatINRCompact, storeApi, studentsApi } from "../../api/storeClient";

export default function BookPackagesPage({ userRole, isSuperAdmin = false }) {
  const isAdmin = Boolean(isSuperAdmin);
  const [packages, setPackages] = useState([]);
  const [classes, setClasses] = useState([]);
  const [years, setYears] = useState([]);
  const [products, setProducts] = useState([]);
  const [showModal, setShowModal] = useState(false);
  const [form, setForm] = useState({
    name: "",
    school_class: "",
    academic_year: "",
    description: "",
    discount_amount: "0",
    items: [],
  });

  const loadAll = async () => {
    const [pkgs, cls, yrs, prods] = await Promise.all([
      storeApi.packages(),
      studentsApi.classes(),
      studentsApi.academicYears(),
      storeApi.products({ active_only: "true" }),
    ]);
    setPackages(pkgs || []);
    setClasses(cls || []);
    setYears(yrs || []);
    setProducts(prods || []);
  };

  useEffect(() => {
    loadAll();
  }, []);

  const openNew = () => {
    setForm({
      name: "",
      school_class: classes[0]?.id || "",
      academic_year: years.find((y) => y.is_current)?.id || years[0]?.id || "",
      description: "",
      discount_amount: "0",
      items: [],
    });
    setShowModal(true);
  };

  const addItem = (prodId) => {
    if (!prodId) return;
    setForm((prev) => ({
      ...prev,
      items: [...prev.items, { product_id: prodId, quantity: 1 }],
    }));
  };

  const handleSave = async (e) => {
    e.preventDefault();
    try {
      await storeApi.createPackage(form);
      setShowModal(false);
      loadAll();
    } catch (err) {
      alert(err.message);
    }
  };

  const previewTotal = form.items.reduce((sum, it) => {
    const p = products.find((x) => x.id === it.product_id);
    return sum + Number(p?.selling_rate || 0) * Number(it.quantity || 1);
  }, 0);

  return (
    <div className="space-y-3">
      <div className="bg-white border border-slate-200 rounded-sm p-3 flex items-center justify-between">
        <div className="text-xs text-slate-600">
          Predefined class-wise book & notebook packages deduct inventory from individual products on billing.
        </div>
        {isAdmin && (
          <button
            type="button"
            onClick={openNew}
            className="inline-flex items-center gap-1 px-3 py-1.5 text-xs font-semibold bg-slate-900 text-white rounded-sm"
          >
            <Plus className="w-3.5 h-3.5" />
            New Book Package
          </button>
        )}
      </div>

      <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
        {packages.map((pkg) => (
          <div key={pkg.id} className="bg-white border border-slate-200 rounded-sm p-3 space-y-2">
            <div className="flex items-start justify-between border-b border-slate-100 pb-2">
              <div>
                <h4 className="text-sm font-bold text-slate-900">{pkg.name}</h4>
                <div className="text-[11px] text-slate-500">
                  {pkg.class_name} · {pkg.academic_year_name}
                </div>
              </div>
              <div className="text-right">
                <div className="text-sm font-bold font-mono text-slate-900">
                  {formatINRCompact(pkg.net_price)}
                </div>
                {Number(pkg.discount_amount) > 0 && (
                  <div className="text-[10px] text-emerald-700">
                    Includes {formatINRCompact(pkg.discount_amount)} pkg discount
                  </div>
                )}
              </div>
            </div>
            <table className="w-full text-xs">
              <thead>
                <tr className="text-slate-500 border-b border-slate-100">
                  <th className="text-left py-1">Book / Item</th>
                  <th className="text-right py-1">Qty</th>
                  <th className="text-right py-1">Rate</th>
                  <th className="text-right py-1">Stock</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-50">
                {(pkg.items || []).map((it) => (
                  <tr key={it.id}>
                    <td className="py-1">{it.product_name}</td>
                    <td className="py-1 text-right font-mono">{it.quantity}</td>
                    <td className="py-1 text-right font-mono">{formatINRCompact(it.unit_rate)}</td>
                    <td className="py-1 text-right font-mono">{it.available_stock}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ))}
      </div>

      {showModal && (
        <div className="fixed inset-0 z-50 bg-slate-900/50 flex items-center justify-center p-4">
          <form
            onSubmit={handleSave}
            className="bg-white border border-slate-300 rounded-sm w-full max-w-2xl p-4 space-y-3 text-xs"
          >
            <div className="flex justify-between items-center border-b border-slate-200 pb-2">
              <h3 className="text-sm font-bold">Create Class Book Package</h3>
              <button type="button" onClick={() => setShowModal(false)}>
                <X className="w-4 h-4" />
              </button>
            </div>
            <div className="grid grid-cols-3 gap-2">
              <div>
                <label className="block font-semibold mb-0.5">Package Name *</label>
                <input
                  required
                  value={form.name}
                  onChange={(e) => setForm({ ...form, name: e.target.value })}
                  placeholder="Class 5 Book Package"
                  className="w-full px-2 py-1.5 border border-slate-300 rounded-sm"
                />
              </div>
              <div>
                <label className="block font-semibold mb-0.5">Class *</label>
                <select
                  required
                  value={form.school_class}
                  onChange={(e) => setForm({ ...form, school_class: e.target.value })}
                  className="w-full px-2 py-1.5 border border-slate-300 rounded-sm bg-white"
                >
                  {classes.map((c) => (
                    <option key={c.id} value={c.id}>
                      {c.name}
                    </option>
                  ))}
                </select>
              </div>
              <div>
                <label className="block font-semibold mb-0.5">Academic Year</label>
                <select
                  value={form.academic_year}
                  onChange={(e) => setForm({ ...form, academic_year: e.target.value })}
                  className="w-full px-2 py-1.5 border border-slate-300 rounded-sm bg-white"
                >
                  {years.map((y) => (
                    <option key={y.id} value={y.id}>
                      {y.name}
                    </option>
                  ))}
                </select>
              </div>
            </div>

            <div>
              <label className="block font-semibold mb-1">Add Textbooks / Notebooks to Package</label>
              <select
                value=""
                onChange={(e) => addItem(e.target.value)}
                className="w-full px-2 py-1.5 border border-slate-300 rounded-sm bg-white"
              >
                <option value="">+ Select product to add...</option>
                {products
                  .filter((p) => !p.has_variants)
                  .map((p) => (
                    <option key={p.id} value={p.id}>
                      {p.name} ({p.category_name}) — {formatINRCompact(p.selling_rate)}
                    </option>
                  ))}
              </select>
            </div>

            <div className="max-h-48 overflow-y-auto border border-slate-200 rounded-sm">
              <table className="w-full text-xs">
                <thead className="bg-slate-100">
                  <tr>
                    <th className="p-1.5 text-left">Item</th>
                    <th className="p-1.5 text-right">Qty</th>
                    <th className="p-1.5"></th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {form.items.map((it, idx) => {
                    const p = products.find((x) => x.id === it.product_id);
                    return (
                      <tr key={idx}>
                        <td className="p-1.5">{p?.name}</td>
                        <td className="p-1.5 text-right">
                          <input
                            type="number"
                            min={1}
                            value={it.quantity}
                            onChange={(e) =>
                              setForm((prev) => ({
                                ...prev,
                                items: prev.items.map((row, i) =>
                                  i === idx ? { ...row, quantity: Number(e.target.value || 1) } : row
                                ),
                              }))
                            }
                            className="w-16 px-1.5 py-0.5 border border-slate-300 rounded-sm text-right"
                          />
                        </td>
                        <td className="p-1.5 text-right">
                          <button
                            type="button"
                            onClick={() =>
                              setForm((prev) => ({
                                ...prev,
                                items: prev.items.filter((_, i) => i !== idx),
                              }))
                            }
                            className="text-red-600"
                          >
                            <Trash2 className="w-3.5 h-3.5" />
                          </button>
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>

            <div className="flex items-center justify-between pt-2 border-t border-slate-200">
              <div className="flex items-center gap-3">
                <span>
                  Gross Total: <strong>{formatINRCompact(previewTotal)}</strong>
                </span>
                <label className="inline-flex items-center gap-1">
                  Package Discount (₹):
                  <input
                    type="number"
                    min="0"
                    value={form.discount_amount}
                    onChange={(e) => setForm({ ...form, discount_amount: e.target.value })}
                    className="w-20 px-1.5 py-1 border border-slate-300 rounded-sm text-right"
                  />
                </label>
              </div>
              <button
                type="submit"
                className="px-4 py-1.5 bg-slate-900 text-white font-semibold rounded-sm"
              >
                Save Package
              </button>
            </div>
          </form>
        </div>
      )}
    </div>
  );
}
