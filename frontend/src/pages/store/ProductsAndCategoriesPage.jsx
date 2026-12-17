import React, { useEffect, useState } from "react";
import { Download, Edit2, Plus, Sparkles, Upload, X } from "lucide-react";
import { formatINRCompact, storeApi, studentsApi } from "../../api/storeClient";
import ProductAvatar, { PRODUCT_SVG_PRESETS } from "../../components/ProductAvatar";

const DEFAULT_SIZES = ["24", "26", "28", "30", "32", "34", "XS", "S", "M", "L", "XL", "XXL"];

export function ProductsPage({ userRole, isSuperAdmin = false }) {
  const isAdmin = Boolean(isSuperAdmin);
  const [products, setProducts] = useState([]);
  const [categories, setCategories] = useState([]);
  const [suppliers, setSuppliers] = useState([]);
  const [classes, setClasses] = useState([]);
  const [years, setYears] = useState([]);
  const [q, setQ] = useState("");
  const [catFilter, setCatFilter] = useState("");
  const [typeFilter, setTypeFilter] = useState("");
  const [showModal, setShowModal] = useState(false);
  const [editing, setEditing] = useState(null);
  const [msg, setMsg] = useState("");

  const blankForm = () => ({
    name: "",
    product_code: "",
    sku: "",
    barcode: "",
    image_url: "",
    category: categories[0]?.id || "",
    product_type: "GENERAL",
    gender_applicability: "ALL",
    size: "",
    colour: "",
    unit: "Piece",
    purchase_rate: "0",
    selling_rate: "0",
    opening_stock: "0",
    minimum_stock_level: "5",
    supplier: "",
    has_variants: false,
    is_active: true,
    applicable_class_ids: [],
    subject: "",
    publisher: "",
    academic_year: years.find((y) => y.is_current)?.id || "",
    notebook_type: "",
    pages_count: "",
    ruling_type: "",
    variants: [],
  });

  const [form, setForm] = useState(blankForm);

  const loadAll = async () => {
    const [p, c, s, cl, yr] = await Promise.all([
      storeApi.products({ q, category_id: catFilter, product_type: typeFilter }),
      storeApi.categories(),
      storeApi.suppliers().catch(() => []),
      studentsApi.classes(),
      studentsApi.academicYears(),
    ]);
    setProducts(p || []);
    setCategories(c || []);
    setSuppliers(s || []);
    setClasses(cl || []);
    setYears(yr || []);
  };

  useEffect(() => {
    loadAll();
  }, [q, catFilter, typeFilter]);

  const openCreate = () => {
    setEditing(null);
    setForm(blankForm());
    setShowModal(true);
  };

  const openEdit = (p) => {
    setEditing(p);
    setForm({
      ...p,
      barcode: p.barcode || "",
      supplier: p.supplier || "",
      academic_year: p.academic_year || "",
      pages_count: p.pages_count || "",
      applicable_class_ids: p.applicable_class_ids || [],
      variants: p.variants || [],
    });
    setShowModal(true);
  };

  const addVariantRow = (sizeLabel = "28") => {
    const pcode = form.product_code || "UNIF";
    setForm((prev) => ({
      ...prev,
      has_variants: true,
      variants: [
        ...prev.variants,
        {
          size_label: sizeLabel,
          variant_name: `Size ${sizeLabel}`,
          gender: prev.gender_applicability || "ALL",
          colour: prev.colour || "",
          sku: `${pcode}-${sizeLabel}`,
          barcode: "",
          purchase_rate: prev.purchase_rate || "0",
          selling_rate: prev.selling_rate || "0",
          opening_stock: "0",
          minimum_stock_level: prev.minimum_stock_level || "5",
          is_active: true,
        },
      ],
    }));
  };

  const handleSave = async (e) => {
    e.preventDefault();
    setMsg("");
    try {
      if (editing) {
        await storeApi.updateProduct(editing.id, form);
        setMsg(`Updated ${form.name}.`);
      } else {
        await storeApi.createProduct(form);
        setMsg(`Created ${form.name}.`);
      }
      setShowModal(false);
      await loadAll();
    } catch (err) {
      alert(err.message);
    }
  };

  const handleExcelImport = async (e) => {
    const file = e.target.files?.[0];
    if (!file) return;
    const fd = new FormData();
    fd.append("file", file);
    try {
      const res = await storeApi.importProductsExcel(fd);
      setMsg(`Excel import: created ${res.created}, updated ${res.updated}, errors: ${(res.errors || []).length}`);
      loadAll();
    } catch (err) {
      alert(err.message);
    } finally {
      e.target.value = "";
    }
  };

  const handleLoadSamples = async () => {
    setMsg("");
    try {
      const catList = categories.length ? categories : await storeApi.categories();
      const pickCat = (...hints) => {
        const found = catList.find((c) => hints.some((h) => (c.name || "").toLowerCase().includes(h) || c.category_type === h.toUpperCase()));
        return found?.id || catList[0]?.id;
      };
      const samples = [
        {
          name: "English Reader Textbook",
          product_code: "BOOK-ENG-01",
          sku: "BOOK-ENG-01",
          category: pickCat("textbook", "book"),
          product_type: "TEXTBOOK",
          image_url: "svg:book",
          unit: "Book",
          purchase_rate: "110",
          selling_rate: "150",
          opening_stock: "40",
          minimum_stock_level: "5",
        },
        {
          name: "200-Page Ruled Notebook",
          product_code: "NB-200-01",
          sku: "NB-200-01",
          category: pickCat("notebook"),
          product_type: "NOTEBOOK",
          image_url: "svg:notebook",
          unit: "Piece",
          purchase_rate: "35",
          selling_rate: "50",
          opening_stock: "100",
          minimum_stock_level: "10",
        },
        {
          name: "School Uniform Shirt",
          product_code: "UNIF-SHIRT-01",
          sku: "UNIF-SHIRT-01",
          category: pickCat("shirt", "uniform"),
          product_type: "UNIFORM",
          image_url: "svg:uniform",
          unit: "Piece",
          purchase_rate: "240",
          selling_rate: "320",
          has_variants: true,
          variants: ["28", "30", "32"].map((sz) => ({
            size_label: sz,
            variant_name: `Size ${sz}`,
            gender: "ALL",
            sku: `UNIF-SHIRT-01-${sz}`,
            purchase_rate: "240",
            selling_rate: "320",
            opening_stock: "20",
            minimum_stock_level: "5",
            is_active: true,
          })),
        },
        {
          name: "Steel Mess Plate",
          product_code: "PLATE-ST-01",
          sku: "PLATE-ST-01",
          category: pickCat("other", "accessory"),
          product_type: "GENERAL",
          image_url: "svg:plate",
          unit: "Piece",
          purchase_rate: "90",
          selling_rate: "130",
          opening_stock: "35",
          minimum_stock_level: "5",
        },
        {
          name: "School Bag",
          product_code: "BAG-IES-01",
          sku: "BAG-IES-01",
          category: pickCat("bag", "accessory"),
          product_type: "GENERAL",
          image_url: "svg:bag",
          unit: "Piece",
          purchase_rate: "420",
          selling_rate: "550",
          opening_stock: "25",
          minimum_stock_level: "5",
        },
        {
          name: "School Belt & Tie Set",
          product_code: "BELT-TIE-01",
          sku: "BELT-TIE-01",
          category: pickCat("belt", "tie", "accessory"),
          product_type: "GENERAL",
          image_url: "svg:tie",
          unit: "Set",
          purchase_rate: "80",
          selling_rate: "120",
          opening_stock: "40",
          minimum_stock_level: "5",
        },
      ];
      let added = 0;
      for (const s of samples) {
        if (!s.category) continue;
        try {
          await storeApi.createProduct(s);
          added += 1;
        } catch {
          // ignore if product_code already exists
        }
      }
      setMsg(`Added ${added} sample store product(s) with SVG icons.`);
      await loadAll();
    } catch (err) {
      alert(err.message);
    }
  };

  return (
    <div className="space-y-3">
      {msg && (
        <div className="px-3 py-2 bg-emerald-50 border border-emerald-200 text-emerald-900 text-xs font-medium rounded-sm">
          {msg}
        </div>
      )}

      <div className="bg-white border border-slate-200 rounded-sm p-3 flex flex-wrap items-center justify-between gap-2">
        <div className="flex flex-wrap items-center gap-2">
          <input
            type="text"
            value={q}
            onChange={(e) => setQ(e.target.value)}
            placeholder="Search product, SKU, barcode..."
            className="px-2.5 py-1.5 text-xs border border-slate-300 rounded-sm w-56"
          />
          <select
            value={catFilter}
            onChange={(e) => setCatFilter(e.target.value)}
            className="px-2.5 py-1.5 text-xs border border-slate-300 rounded-sm bg-white"
          >
            <option value="">All Categories</option>
            {categories.map((c) => (
              <option key={c.id} value={c.id}>
                {c.name}
              </option>
            ))}
          </select>
          <select
            value={typeFilter}
            onChange={(e) => setTypeFilter(e.target.value)}
            className="px-2.5 py-1.5 text-xs border border-slate-300 rounded-sm bg-white"
          >
            <option value="">All Types</option>
            <option value="TEXTBOOK">Textbooks</option>
            <option value="NOTEBOOK">Notebooks</option>
            <option value="UNIFORM">Uniforms</option>
            <option value="GENERAL">General</option>
          </select>
        </div>

        <div className="flex flex-wrap items-center gap-1.5">
          <button
            type="button"
            onClick={() => storeApi.exportProductsExcel()}
            className="inline-flex items-center gap-1 px-2.5 py-1.5 text-xs font-semibold border border-slate-300 bg-white hover:bg-slate-50 rounded-sm"
          >
            <Download className="w-3.5 h-3.5" />
            Export Excel
          </button>
          {isAdmin && (
            <>
              <label className="inline-flex items-center gap-1 px-2.5 py-1.5 text-xs font-semibold border border-slate-300 bg-white hover:bg-slate-50 rounded-sm cursor-pointer">
                <Upload className="w-3.5 h-3.5" />
                Import Excel
                <input type="file" accept=".xlsx,.xlsm" className="hidden" onChange={handleExcelImport} />
              </label>
              <button
                type="button"
                onClick={handleLoadSamples}
                className="inline-flex items-center gap-1 px-2.5 py-1.5 text-xs font-semibold border border-blue-300 bg-blue-50 text-blue-900 hover:bg-blue-100 rounded-sm"
              >
                <Sparkles className="w-3.5 h-3.5" />
                Load Sample Items
              </button>
              <button
                type="button"
                onClick={openCreate}
                className="inline-flex items-center gap-1 px-3 py-1.5 text-xs font-semibold bg-slate-900 hover:bg-slate-800 text-white rounded-sm"
              >
                <Plus className="w-3.5 h-3.5" />
                Add Product
              </button>
            </>
          )}
        </div>
      </div>

      <div className="bg-white border border-slate-200 rounded-sm overflow-x-auto">
        <table className="w-full text-xs border-collapse">
          <thead className="bg-slate-100 border-b border-slate-200 text-slate-700">
            <tr>
              <th className="text-left px-3 py-2 font-semibold">Code / SKU</th>
              <th className="text-left px-2 py-2 font-semibold">Product Name</th>
              <th className="text-left px-2 py-2 font-semibold">Category</th>
              <th className="text-left px-2 py-2 font-semibold">Class / Type</th>
              <th className="text-right px-2 py-2 font-semibold">Purchase</th>
              <th className="text-right px-2 py-2 font-semibold">Selling</th>
              <th className="text-right px-2 py-2 font-semibold">Stock</th>
              <th className="text-left px-2 py-2 font-semibold">Status</th>
              {isAdmin && <th className="text-right px-3 py-2 font-semibold">Edit</th>}
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {products.map((p) => (
              <tr key={p.id} className="hover:bg-slate-50">
                <td className="px-3 py-1.5 font-mono">
                  <div>{p.product_code}</div>
                  <div className="text-[11px] text-slate-400">{p.sku}</div>
                </td>
                <td className="px-2 py-1.5">
                  <div className="flex items-center gap-2">
                    <ProductAvatar product={p} size="sm" />
                    <div>
                      <div className="font-semibold text-slate-900">{p.name}</div>
                      {p.has_variants && (
                        <div className="text-[11px] text-slate-500">
                          Sizes: {(p.variants || []).map((v) => `${v.size_label}(${v.available_stock})`).join(", ")}
                        </div>
                      )}
                    </div>
                  </div>
                </td>
                <td className="px-2 py-1.5 text-slate-600">{p.category_name}</td>
                <td className="px-2 py-1.5 text-slate-600">
                  {p.product_type}
                  {p.applicable_class_names?.length > 0 && ` · ${p.applicable_class_names.join(", ")}`}
                </td>
                <td className="px-2 py-1.5 text-right font-mono">{formatINRCompact(p.purchase_rate)}</td>
                <td className="px-2 py-1.5 text-right font-mono font-semibold">
                  {p.has_variants ? "Per Size" : formatINRCompact(p.selling_rate)}
                </td>
                <td className="px-2 py-1.5 text-right font-mono font-bold">{p.available_stock}</td>
                <td className="px-2 py-1.5">
                  <span
                    className={`px-1.5 py-0.5 text-[10px] font-bold rounded-sm ${
                      p.is_active ? "bg-emerald-50 text-emerald-800" : "bg-slate-100 text-slate-500"
                    }`}
                  >
                    {p.is_active ? "ACTIVE" : "INACTIVE"}
                  </span>
                </td>
                {isAdmin && (
                  <td className="px-3 py-1.5 text-right">
                    <button
                      type="button"
                      onClick={() => openEdit(p)}
                      className="inline-flex items-center gap-1 px-2 py-0.5 border border-slate-300 rounded-sm hover:bg-slate-100"
                    >
                      <Edit2 className="w-3 h-3" />
                      Edit
                    </button>
                  </td>
                )}
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      {showModal && (
        <div className="fixed inset-0 z-50 bg-slate-900/50 flex items-center justify-center p-4">
          <form
            onSubmit={handleSave}
            className="bg-white border border-slate-300 rounded-sm w-full max-w-3xl max-h-[92vh] flex flex-col"
          >
            <div className="px-4 py-2.5 border-b border-slate-200 flex justify-between items-center bg-slate-50">
              <h3 className="text-sm font-bold text-slate-900">
                {editing ? `Edit Product: ${editing.name}` : "Add New Store Product"}
              </h3>
              <button type="button" onClick={() => setShowModal(false)}>
                <X className="w-4 h-4 text-slate-500" />
              </button>
            </div>

            <div className="p-4 overflow-y-auto space-y-3 text-xs">
              {/* Product SVG Avatar Picker */}
              <div className="p-2.5 bg-slate-50 border border-slate-200 rounded-sm space-y-1.5">
                <div className="flex items-center justify-between">
                  <span className="font-semibold text-slate-700">Product Avatar Icon (Book / Uniform / Plate / Bag...)</span>
                  <div className="flex items-center gap-1.5">
                    <ProductAvatar product={form} size="sm" />
                    <span className="text-[11px] text-slate-500">
                      {form.image_url?.startsWith("svg:") ? form.image_url.slice(4).toUpperCase() : "AUTO"}
                    </span>
                  </div>
                </div>
                <div className="flex flex-wrap gap-1.5">
                  <button
                    type="button"
                    onClick={() => setForm({ ...form, image_url: "" })}
                    className={`px-2 py-1 rounded-sm border text-[11px] font-semibold ${
                      !form.image_url ? "bg-slate-900 text-white border-slate-900" : "bg-white text-slate-700 border-slate-300"
                    }`}
                  >
                    Auto Detect
                  </button>
                  {PRODUCT_SVG_PRESETS.map((preset) => {
                    const active = form.image_url === `svg:${preset.id}`;
                    return (
                      <button
                        key={preset.id}
                        type="button"
                        onClick={() => setForm({ ...form, image_url: `svg:${preset.id}` })}
                        className={`inline-flex items-center gap-1 px-1.5 py-0.5 rounded-sm border text-[11px] font-medium ${
                          active ? "border-blue-700 bg-blue-50 text-blue-900 font-bold" : "border-slate-300 bg-white text-slate-700"
                        }`}
                      >
                        <ProductAvatar presetOverride={preset.id} size="xs" />
                        <span>{preset.label}</span>
                      </button>
                    );
                  })}
                </div>
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-3 gap-2.5">
                <div>
                  <label className="block font-semibold mb-0.5">Product Name *</label>
                  <input
                    required
                    value={form.name}
                    onChange={(e) => setForm({ ...form, name: e.target.value })}
                    className="w-full px-2.5 py-1.5 border border-slate-300 rounded-sm"
                  />
                </div>
                <div>
                  <label className="block font-semibold mb-0.5">Product Code *</label>
                  <input
                    required
                    value={form.product_code}
                    onChange={(e) => setForm({ ...form, product_code: e.target.value })}
                    className="w-full px-2.5 py-1.5 border border-slate-300 rounded-sm"
                  />
                </div>
                <div>
                  <label className="block font-semibold mb-0.5">SKU</label>
                  <input
                    value={form.sku}
                    onChange={(e) => setForm({ ...form, sku: e.target.value })}
                    placeholder="Auto from code"
                    className="w-full px-2.5 py-1.5 border border-slate-300 rounded-sm"
                  />
                </div>
                <div>
                  <label className="block font-semibold mb-0.5">Category *</label>
                  <select
                    required
                    value={form.category}
                    onChange={(e) => setForm({ ...form, category: e.target.value })}
                    className="w-full px-2.5 py-1.5 border border-slate-300 rounded-sm bg-white"
                  >
                    {categories.map((c) => (
                      <option key={c.id} value={c.id}>
                        {c.name}
                      </option>
                    ))}
                  </select>
                </div>
                <div>
                  <label className="block font-semibold mb-0.5">Product Type</label>
                  <select
                    value={form.product_type}
                    onChange={(e) =>
                      setForm({
                        ...form,
                        product_type: e.target.value,
                        has_variants: e.target.value === "UNIFORM" ? true : form.has_variants,
                      })
                    }
                    className="w-full px-2.5 py-1.5 border border-slate-300 rounded-sm bg-white"
                  >
                    <option value="GENERAL">General</option>
                    <option value="UNIFORM">Uniform / Textile</option>
                    <option value="TEXTBOOK">Textbook</option>
                    <option value="NOTEBOOK">Notebook</option>
                  </select>
                </div>
                <div>
                  <label className="block font-semibold mb-0.5">Barcode (Optional)</label>
                  <input
                    value={form.barcode}
                    onChange={(e) => setForm({ ...form, barcode: e.target.value })}
                    className="w-full px-2.5 py-1.5 border border-slate-300 rounded-sm"
                  />
                </div>
                <div>
                  <label className="block font-semibold mb-0.5">Purchase Rate (₹)</label>
                  <input
                    type="number"
                    step="0.01"
                    value={form.purchase_rate}
                    onChange={(e) => setForm({ ...form, purchase_rate: e.target.value })}
                    className="w-full px-2.5 py-1.5 border border-slate-300 rounded-sm"
                  />
                </div>
                <div>
                  <label className="block font-semibold mb-0.5">Selling Rate (₹)</label>
                  <input
                    type="number"
                    step="0.01"
                    value={form.selling_rate}
                    onChange={(e) => setForm({ ...form, selling_rate: e.target.value })}
                    className="w-full px-2.5 py-1.5 border border-slate-300 rounded-sm"
                  />
                </div>
                <div>
                  <label className="block font-semibold mb-0.5">Gender Applicability</label>
                  <select
                    value={form.gender_applicability}
                    onChange={(e) => setForm({ ...form, gender_applicability: e.target.value })}
                    className="w-full px-2.5 py-1.5 border border-slate-300 rounded-sm bg-white"
                  >
                    <option value="ALL">All</option>
                    <option value="BOYS">Boys</option>
                    <option value="GIRLS">Girls</option>
                    <option value="UNISEX">Unisex</option>
                  </select>
                </div>
                <div>
                  <label className="block font-semibold mb-0.5">Colour</label>
                  <input
                    value={form.colour}
                    onChange={(e) => setForm({ ...form, colour: e.target.value })}
                    className="w-full px-2.5 py-1.5 border border-slate-300 rounded-sm"
                  />
                </div>
                <div>
                  <label className="block font-semibold mb-0.5">Unit</label>
                  <input
                    value={form.unit}
                    onChange={(e) => setForm({ ...form, unit: e.target.value })}
                    className="w-full px-2.5 py-1.5 border border-slate-300 rounded-sm"
                  />
                </div>
                <div>
                  <label className="block font-semibold mb-0.5">Supplier</label>
                  <select
                    value={form.supplier}
                    onChange={(e) => setForm({ ...form, supplier: e.target.value })}
                    className="w-full px-2.5 py-1.5 border border-slate-300 rounded-sm bg-white"
                  >
                    <option value="">None</option>
                    {suppliers.map((s) => (
                      <option key={s.id} value={s.id}>
                        {s.supplier_name}
                      </option>
                    ))}
                  </select>
                </div>
                {!form.has_variants && !editing && (
                  <div>
                    <label className="block font-semibold mb-0.5">Opening Stock</label>
                    <input
                      type="number"
                      min="0"
                      value={form.opening_stock}
                      onChange={(e) => setForm({ ...form, opening_stock: e.target.value })}
                      className="w-full px-2.5 py-1.5 border border-slate-300 rounded-sm"
                    />
                  </div>
                )}
                <div>
                  <label className="block font-semibold mb-0.5">Min Stock Alert</label>
                  <input
                    type="number"
                    min="0"
                    value={form.minimum_stock_level}
                    onChange={(e) => setForm({ ...form, minimum_stock_level: e.target.value })}
                    className="w-full px-2.5 py-1.5 border border-slate-300 rounded-sm"
                  />
                </div>
              </div>

              {/* Textbook / Notebook extra fields */}
              {form.product_type === "TEXTBOOK" && (
                <div className="grid grid-cols-3 gap-2.5 p-2.5 bg-slate-50 border border-slate-200 rounded-sm">
                  <div>
                    <label className="block font-semibold mb-0.5">Subject</label>
                    <input
                      value={form.subject}
                      onChange={(e) => setForm({ ...form, subject: e.target.value })}
                      className="w-full px-2 py-1 border border-slate-300 rounded-sm bg-white"
                    />
                  </div>
                  <div>
                    <label className="block font-semibold mb-0.5">Publisher</label>
                    <input
                      value={form.publisher}
                      onChange={(e) => setForm({ ...form, publisher: e.target.value })}
                      className="w-full px-2 py-1 border border-slate-300 rounded-sm bg-white"
                    />
                  </div>
                  <div>
                    <label className="block font-semibold mb-0.5">Academic Year</label>
                    <select
                      value={form.academic_year}
                      onChange={(e) => setForm({ ...form, academic_year: e.target.value })}
                      className="w-full px-2 py-1 border border-slate-300 rounded-sm bg-white"
                    >
                      <option value="">All Years</option>
                      {years.map((y) => (
                        <option key={y.id} value={y.id}>
                          {y.name}
                        </option>
                      ))}
                    </select>
                  </div>
                </div>
              )}

              {form.product_type === "NOTEBOOK" && (
                <div className="grid grid-cols-3 gap-2.5 p-2.5 bg-slate-50 border border-slate-200 rounded-sm">
                  <div>
                    <label className="block font-semibold mb-0.5">Notebook Type</label>
                    <input
                      value={form.notebook_type}
                      onChange={(e) => setForm({ ...form, notebook_type: e.target.value })}
                      placeholder="Long / King Size"
                      className="w-full px-2 py-1 border border-slate-300 rounded-sm bg-white"
                    />
                  </div>
                  <div>
                    <label className="block font-semibold mb-0.5">Pages</label>
                    <input
                      type="number"
                      value={form.pages_count}
                      onChange={(e) => setForm({ ...form, pages_count: e.target.value })}
                      className="w-full px-2 py-1 border border-slate-300 rounded-sm bg-white"
                    />
                  </div>
                  <div>
                    <label className="block font-semibold mb-0.5">Ruling</label>
                    <select
                      value={form.ruling_type}
                      onChange={(e) => setForm({ ...form, ruling_type: e.target.value })}
                      className="w-full px-2 py-1 border border-slate-300 rounded-sm bg-white"
                    >
                      <option value="">N/A</option>
                      <option value="RULED">Ruled</option>
                      <option value="UNRULED">Unruled</option>
                      <option value="SQUARE">Square</option>
                      <option value="FOUR_LINE">Four Line</option>
                      <option value="DOUBLE_LINE">Double Line</option>
                    </select>
                  </div>
                </div>
              )}

              {/* Class Applicability */}
              <div>
                <div className="font-semibold mb-1">Applicable Classes (for Textbooks / Uniforms)</div>
                <div className="flex flex-wrap gap-1.5">
                  {classes.map((c) => {
                    const checked = form.applicable_class_ids.includes(c.id);
                    return (
                      <label
                        key={c.id}
                        className={`px-2 py-1 border rounded-sm cursor-pointer ${
                          checked ? "bg-slate-900 text-white border-slate-900" : "bg-white border-slate-300"
                        }`}
                      >
                        <input
                          type="checkbox"
                          className="hidden"
                          checked={checked}
                          onChange={() =>
                            setForm((prev) => ({
                              ...prev,
                              applicable_class_ids: checked
                                ? prev.applicable_class_ids.filter((id) => id !== c.id)
                                : [...prev.applicable_class_ids, c.id],
                            }))
                          }
                        />
                        {c.name}
                      </label>
                    );
                  })}
                </div>
              </div>

              {/* Uniform Size Variants */}
              <div className="border border-slate-200 rounded-sm p-2.5 bg-slate-50 space-y-2">
                <div className="flex items-center justify-between">
                  <label className="inline-flex items-center gap-2 font-bold text-slate-900">
                    <input
                      type="checkbox"
                      checked={form.has_variants}
                      onChange={(e) => setForm({ ...form, has_variants: e.target.checked })}
                    />
                    Enable Uniform Size Variants (Size-wise Rate & Stock)
                  </label>
                  {form.has_variants && (
                    <div className="flex flex-wrap gap-1">
                      {["24", "26", "28", "30", "32", "S", "M", "L"].map((sz) => (
                        <button
                          key={sz}
                          type="button"
                          onClick={() => addVariantRow(sz)}
                          className="px-1.5 py-0.5 border border-slate-300 bg-white hover:bg-slate-100 rounded-sm text-[11px]"
                        >
                          +{sz}
                        </button>
                      ))}
                    </div>
                  )}
                </div>

                {form.has_variants && (
                  <table className="w-full text-[11px] bg-white border border-slate-200">
                    <thead className="bg-slate-100">
                      <tr>
                        <th className="p-1.5 text-left">Size</th>
                        <th className="p-1.5 text-left">SKU</th>
                        <th className="p-1.5 text-left">Barcode</th>
                        <th className="p-1.5 text-right">Purchase ₹</th>
                        <th className="p-1.5 text-right">Selling ₹</th>
                        {!editing && <th className="p-1.5 text-right">Opening Stk</th>}
                        <th className="p-1.5"></th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100">
                      {form.variants.map((v, idx) => (
                        <tr key={v.id || idx}>
                          <td className="p-1">
                            <input
                              value={v.size_label}
                              onChange={(e) => {
                                const val = e.target.value;
                                setForm((prev) => ({
                                  ...prev,
                                  variants: prev.variants.map((row, i) =>
                                    i === idx ? { ...row, size_label: val } : row
                                  ),
                                }));
                              }}
                              className="w-16 px-1.5 py-1 border border-slate-300 rounded-sm"
                            />
                          </td>
                          <td className="p-1">
                            <input
                              value={v.sku}
                              onChange={(e) => {
                                const val = e.target.value;
                                setForm((prev) => ({
                                  ...prev,
                                  variants: prev.variants.map((row, i) =>
                                    i === idx ? { ...row, sku: val } : row
                                  ),
                                }));
                              }}
                              className="w-28 px-1.5 py-1 border border-slate-300 rounded-sm"
                            />
                          </td>
                          <td className="p-1">
                            <input
                              value={v.barcode || ""}
                              onChange={(e) => {
                                const val = e.target.value;
                                setForm((prev) => ({
                                  ...prev,
                                  variants: prev.variants.map((row, i) =>
                                    i === idx ? { ...row, barcode: val } : row
                                  ),
                                }));
                              }}
                              className="w-24 px-1.5 py-1 border border-slate-300 rounded-sm"
                            />
                          </td>
                          <td className="p-1 text-right">
                            <input
                              type="number"
                              step="0.01"
                              value={v.purchase_rate}
                              onChange={(e) => {
                                const val = e.target.value;
                                setForm((prev) => ({
                                  ...prev,
                                  variants: prev.variants.map((row, i) =>
                                    i === idx ? { ...row, purchase_rate: val } : row
                                  ),
                                }));
                              }}
                              className="w-20 px-1.5 py-1 border border-slate-300 rounded-sm text-right"
                            />
                          </td>
                          <td className="p-1 text-right">
                            <input
                              type="number"
                              step="0.01"
                              value={v.selling_rate}
                              onChange={(e) => {
                                const val = e.target.value;
                                setForm((prev) => ({
                                  ...prev,
                                  variants: prev.variants.map((row, i) =>
                                    i === idx ? { ...row, selling_rate: val } : row
                                  ),
                                }));
                              }}
                              className="w-20 px-1.5 py-1 border border-slate-300 rounded-sm text-right"
                            />
                          </td>
                          {!editing && (
                            <td className="p-1 text-right">
                              <input
                                type="number"
                                min="0"
                                value={v.opening_stock || 0}
                                onChange={(e) => {
                                  const val = e.target.value;
                                  setForm((prev) => ({
                                    ...prev,
                                    variants: prev.variants.map((row, i) =>
                                      i === idx ? { ...row, opening_stock: val } : row
                                    ),
                                  }));
                                }}
                                className="w-16 px-1.5 py-1 border border-slate-300 rounded-sm text-right"
                              />
                            </td>
                          )}
                          <td className="p-1 text-right">
                            {!v.id && (
                              <button
                                type="button"
                                onClick={() =>
                                  setForm((prev) => ({
                                    ...prev,
                                    variants: prev.variants.filter((_, i) => i !== idx),
                                  }))
                                }
                                className="text-red-600"
                              >
                                <X className="w-3.5 h-3.5" />
                              </button>
                            )}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                )}
              </div>
            </div>

            <div className="px-4 py-2.5 border-t border-slate-200 flex justify-end gap-2 bg-slate-50">
              <button
                type="button"
                onClick={() => setShowModal(false)}
                className="px-3 py-1.5 text-xs border border-slate-300 bg-white rounded-sm"
              >
                Cancel
              </button>
              <button
                type="submit"
                className="px-4 py-1.5 text-xs font-semibold bg-slate-900 text-white rounded-sm"
              >
                Save Product
              </button>
            </div>
          </form>
        </div>
      )}
    </div>
  );
}

export function CategoriesPage({ userRole, isSuperAdmin = false }) {
  const isAdmin = Boolean(isSuperAdmin);
  const [categories, setCategories] = useState([]);
  const [form, setForm] = useState({ name: "", category_type: "OTHER", display_order: 20 });

  const load = () => storeApi.categories().then(setCategories).catch(() => {});
  useEffect(() => {
    load();
  }, []);

  const handleAdd = async (e) => {
    e.preventDefault();
    try {
      await storeApi.createCategory(form);
      setForm({ name: "", category_type: "OTHER", display_order: 20 });
      load();
    } catch (err) {
      alert(err.message);
    }
  };

  const toggleActive = async (cat) => {
    await storeApi.updateCategory(cat.id, { is_active: !cat.is_active });
    load();
  };

  return (
    <div className="space-y-3">
      {isAdmin && (
        <form
          onSubmit={handleAdd}
          className="bg-white border border-slate-200 rounded-sm p-3 flex flex-wrap items-end gap-2 text-xs"
        >
          <div>
            <label className="block font-semibold mb-0.5">Category Name</label>
            <input
              required
              value={form.name}
              onChange={(e) => setForm({ ...form, name: e.target.value })}
              placeholder="e.g. Sports Uniforms"
              className="px-2.5 py-1.5 border border-slate-300 rounded-sm w-56"
            />
          </div>
          <div>
            <label className="block font-semibold mb-0.5">Type</label>
            <select
              value={form.category_type}
              onChange={(e) => setForm({ ...form, category_type: e.target.value })}
              className="px-2.5 py-1.5 border border-slate-300 rounded-sm bg-white"
            >
              <option value="UNIFORM">Uniform & Textile</option>
              <option value="TEXTBOOK">Textbook</option>
              <option value="NOTEBOOK">Notebook</option>
              <option value="ACCESSORY">School Accessory</option>
              <option value="STATIONERY">Stationery</option>
              <option value="OTHER">Other</option>
            </select>
          </div>
          <div>
            <label className="block font-semibold mb-0.5">Order</label>
            <input
              type="number"
              value={form.display_order}
              onChange={(e) => setForm({ ...form, display_order: Number(e.target.value) })}
              className="px-2.5 py-1.5 border border-slate-300 rounded-sm w-20"
            />
          </div>
          <button
            type="submit"
            className="px-3 py-1.5 bg-slate-900 text-white font-semibold rounded-sm"
          >
            Add Category
          </button>
        </form>
      )}

      <div className="bg-white border border-slate-200 rounded-sm overflow-x-auto">
        <table className="w-full text-xs border-collapse">
          <thead className="bg-slate-100 border-b border-slate-200">
            <tr>
              <th className="text-left px-3 py-2 font-semibold">Order</th>
              <th className="text-left px-2 py-2 font-semibold">Category Name</th>
              <th className="text-left px-2 py-2 font-semibold">Type</th>
              <th className="text-right px-2 py-2 font-semibold">Products</th>
              <th className="text-left px-2 py-2 font-semibold">Status</th>
              {isAdmin && <th className="text-right px-3 py-2 font-semibold">Action</th>}
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {categories.map((c) => (
              <tr key={c.id}>
                <td className="px-3 py-1.5 font-mono">{c.display_order}</td>
                <td className="px-2 py-1.5 font-semibold text-slate-900">{c.name}</td>
                <td className="px-2 py-1.5 text-slate-600">{c.category_type}</td>
                <td className="px-2 py-1.5 text-right font-mono">{c.product_count}</td>
                <td className="px-2 py-1.5">{c.is_active ? "Active" : "Inactive"}</td>
                {isAdmin && (
                  <td className="px-3 py-1.5 text-right">
                    <button
                      type="button"
                      onClick={() => toggleActive(c)}
                      className="px-2 py-0.5 border border-slate-300 rounded-sm hover:bg-slate-100"
                    >
                      {c.is_active ? "Deactivate" : "Activate"}
                    </button>
                  </td>
                )}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
