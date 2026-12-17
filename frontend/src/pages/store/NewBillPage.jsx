import React, { useEffect, useMemo, useRef, useState } from "react";
import {
  AlertTriangle,
  Barcode,
  BookOpen,
  CheckCircle2,
  MessageSquare,
  PackagePlus,
  Plus,
  Printer,
  Save,
  Search,
  Shirt,
  Trash2,
  X,
} from "lucide-react";
import { formatINRCompact, storeApi, studentsApi } from "../../api/storeClient";
import ProductAvatar from "../../components/ProductAvatar";
import ReceiptPrintModal from "../../components/ReceiptPrintModal";
import StudentAvatar from "../../components/StudentAvatar";

const DRAFT_STORAGE_KEY = "ies_store_pos_draft_v1";

function newIdempotencyKey() {
  if (typeof crypto !== "undefined" && crypto.randomUUID) {
    return `bill-${crypto.randomUUID()}`;
  }
  return `bill-${Date.now()}-${Math.random().toString(36).slice(2, 10)}`;
}

function formatClassDiv(clsName, divName) {
  if (!clsName) return divName || "—";
  if (!divName) return clsName;
  if (divName.toUpperCase().startsWith(clsName.toUpperCase())) return divName;
  return `${clsName} ${divName}`;
}

export default function NewBillPage({ isOnline = true, onNavigate, user }) {
  const isTeacher = user?.role === "TEACHER";
  const isSuperAdmin = Boolean(user?.is_superuser);
  const assignedDivs = user?.assigned_divisions || [];
  const [mobileTab, setMobileTab] = useState("catalog"); // catalog | cart
  const [classes, setClasses] = useState([]);
  const [categories, setCategories] = useState([]);
  const [products, setProducts] = useState([]);
  const [packages, setPackages] = useState([]);
  const [settings, setSettings] = useState(null);

  // Student search & selection
  const [studentQuery, setStudentQuery] = useState("");
  const [studentClassFilter, setStudentClassFilter] = useState("");
  const [studentResults, setStudentResults] = useState([]);
  const [selectedStudent, setSelectedStudent] = useState(null);

  // Product / barcode / category filters
  const [prodQuery, setProdQuery] = useState("");
  const [barcodeInput, setBarcodeInput] = useState("");
  const [selectedCategoryId, setSelectedCategoryId] = useState("");
  const [sizePickerProduct, setSizePickerProduct] = useState(null);

  // Cart & Payment
  const [cart, setCart] = useState([]);
  const [billDiscount, setBillDiscount] = useState("0");
  const [paymentMode, setPaymentMode] = useState("CASH");
  const [initialMethod, setInitialMethod] = useState("CASH");
  const [receivedAmount, setReceivedAmount] = useState("");
  const [tenderedAmount, setTenderedAmount] = useState("");
  const [txnRef, setTxnRef] = useState("");
  const [notes, setNotes] = useState("");
  const [idempotencyKey, setIdempotencyKey] = useState(() => newIdempotencyKey());

  const [saving, setSaving] = useState(false);
  const [errorMsg, setErrorMsg] = useState("");
  const [successMsg, setSuccessMsg] = useState("");
  const [completedSale, setCompletedSale] = useState(null);

  const studentInputRef = useRef(null);
  const productInputRef = useRef(null);
  const barcodeInputRef = useRef(null);

  const loadCatalog = async () => {
    try {
      const [cls, cats, prods, pkgs, st] = await Promise.all([
        studentsApi.classes(),
        storeApi.categories(true),
        storeApi.products({ active_only: "true" }),
        storeApi.packages({ active_only: "true" }),
        storeApi.settings().catch(() => null),
      ]);
      setClasses(cls || []);
      setCategories(cats || []);
      setProducts(prods || []);
      setPackages(pkgs || []);
      if (st) setSettings(st);
    } catch (err) {
      setErrorMsg(err.message || "Failed to load catalog.");
    }
  };

  useEffect(() => {
    loadCatalog();
    // Restore unsaved draft if available
    try {
      const raw = localStorage.getItem(DRAFT_STORAGE_KEY);
      if (raw) {
        const d = JSON.parse(raw);
        if (d.selectedStudent) setSelectedStudent(d.selectedStudent);
        if (Array.isArray(d.cart) && d.cart.length > 0) setCart(d.cart);
        if (d.paymentMode) setPaymentMode(d.paymentMode);
        if (d.billDiscount) setBillDiscount(d.billDiscount);
      }
    } catch {
      // ignore
    }
  }, []);

  // Persist local draft automatically
  useEffect(() => {
    try {
      if (selectedStudent || cart.length > 0) {
        localStorage.setItem(
          DRAFT_STORAGE_KEY,
          JSON.stringify({ selectedStudent, cart, paymentMode, billDiscount })
        );
      } else {
        localStorage.removeItem(DRAFT_STORAGE_KEY);
      }
    } catch {
      // ignore
    }
  }, [selectedStudent, cart, paymentMode, billDiscount]);

  // Student live search
  useEffect(() => {
    const timer = setTimeout(() => {
      if (!studentQuery.trim() && !studentClassFilter) {
        setStudentResults([]);
        return;
      }
      studentsApi
        .list({ q: studentQuery.trim(), class_id: studentClassFilter, status: "ACTIVE", limit: 25 })
        .then((res) => setStudentResults(res.results || []))
        .catch(() => { });
    }, 180);
    return () => clearTimeout(timer);
  }, [studentQuery, studentClassFilter]);

  // Keyboard shortcuts: F2 Student, F4 Product, F9 Save
  useEffect(() => {
    const onKey = (e) => {
      if (e.key === "F2") {
        e.preventDefault();
        studentInputRef.current?.focus();
      } else if (e.key === "F4") {
        e.preventDefault();
        productInputRef.current?.focus();
      } else if (e.key === "F9") {
        e.preventDefault();
        if (!saving && selectedStudent && cart.length > 0) {
          handleSaveBill({ printAfter: false, sendWhatsApp: false });
        }
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  });

  const subtotal = useMemo(() => {
    return cart.reduce((acc, item) => {
      const gross = Number(item.unit_rate || 0) * Number(item.quantity || 0);
      const disc = Number(item.discount_amount || 0);
      return acc + Math.max(0, gross - disc);
    }, 0);
  }, [cart]);

  const grandTotal = useMemo(() => {
    return Math.max(0, subtotal - Number(billDiscount || 0));
  }, [subtotal, billDiscount]);

  const paidPreview = useMemo(() => {
    if (paymentMode === "CASH" || paymentMode === "GPAY") return grandTotal;
    if (paymentMode === "NOT_PAID") return 0;
    return Math.min(grandTotal, Math.max(0, Number(receivedAmount || 0)));
  }, [paymentMode, grandTotal, receivedAmount]);

  const pendingPreview = Math.max(0, grandTotal - paidPreview);
  const cashChangePreview = useMemo(() => {
    const t = Number(tenderedAmount || 0);
    const target = paymentMode === "CASH" ? grandTotal : paidPreview;
    return t > target ? t - target : 0;
  }, [tenderedAmount, grandTotal, paidPreview, paymentMode]);

  // Class-specific recommendations when a student is selected
  const recommendedPackages = useMemo(() => {
    if (!selectedStudent?.class_id) return packages;
    return packages.filter((p) => p.school_class === selectedStudent.class_id);
  }, [packages, selectedStudent]);

  const filteredProducts = useMemo(() => {
    const q = prodQuery.trim().toLowerCase();
    return products.filter((p) => {
      if (selectedCategoryId && p.category !== selectedCategoryId) return false;
      if (!q) return true;
      const inVariants = (p.variants || []).some(
        (v) =>
          (v.sku || "").toLowerCase().includes(q) ||
          (v.barcode || "").toLowerCase().includes(q) ||
          (v.size_label || "").toLowerCase().includes(q)
      );
      return (
        (p.name || "").toLowerCase().includes(q) ||
        (p.product_code || "").toLowerCase().includes(q) ||
        (p.sku || "").toLowerCase().includes(q) ||
        (p.barcode || "").toLowerCase().includes(q) ||
        (p.subject || "").toLowerCase().includes(q) ||
        inVariants
      );
    });
  }, [products, prodQuery, selectedCategoryId]);

  const classApplicableProducts = useMemo(() => {
    if (!selectedStudent?.class_id) return [];
    return filteredProducts.filter((p) =>
      (p.applicable_class_ids || []).includes(selectedStudent.class_id)
    );
  }, [filteredProducts, selectedStudent]);

  const addLineToCart = ({ product, variant = null, quantity = 1, packageId = null, discount = 0 }) => {
    setErrorMsg("");
    const avail = variant ? variant.available_stock : product.available_stock;
    if (avail <= 0) {
      setErrorMsg(`Out of stock: ${product.name}${variant ? ` (${variant.size_label})` : ""}`);
      return;
    }

    const key = `${product.id}:${variant?.id || "base"}`;
    setCart((prev) => {
      const idx = prev.findIndex((x) => x.key === key);
      if (idx >= 0) {
        const nextQty = prev[idx].quantity + quantity;
        if (nextQty > avail) {
          setErrorMsg(`Cannot exceed available stock (${avail}) for ${product.name}.`);
          return prev;
        }
        return prev.map((x, i) => (i === idx ? { ...x, quantity: nextQty } : x));
      }
      if (quantity > avail) {
        setErrorMsg(`Only ${avail} units available for ${product.name}.`);
        return prev;
      }
      return [
        ...prev,
        {
          key,
          product_id: product.id,
          variant_id: variant?.id || null,
          package_id: packageId,
          product_name: product.name,
          product_code: product.product_code,
          product_type: product.product_type,
          category_name: product.category_name,
          image_url: product.image_url || "",
          variant_label: variant ? variant.size_label : product.size || "",
          unit_rate: Number(variant ? variant.selling_rate : product.selling_rate),
          available_stock: avail,
          quantity,
          discount_amount: Number(discount || 0),
        },
      ];
    });
  };

  const handleProductClick = (product) => {
    if (product.has_variants) {
      setSizePickerProduct(product);
    } else {
      addLineToCart({ product, quantity: 1 });
    }
  };

  const handleAddPackage = (pkg) => {
    setErrorMsg("");
    let addedAny = false;
    for (const item of pkg.items || []) {
      const prod = products.find((p) => p.id === item.product);
      if (!prod) continue;
      const variant = item.variant
        ? (prod.variants || []).find((v) => v.id === item.variant)
        : null;
      const avail = variant ? variant.available_stock : prod.available_stock;
      if (avail < item.quantity) {
        setErrorMsg(
          `Insufficient stock for '${prod.name}' in package '${pkg.name}' (Available: ${avail}, Needed: ${item.quantity}).`
        );
        continue;
      }
      addLineToCart({
        product: prod,
        variant,
        quantity: item.quantity,
        packageId: pkg.id,
      });
      addedAny = true;
    }
    if (addedAny && Number(pkg.discount_amount || 0) > 0) {
      setBillDiscount((prev) => String(Number(prev || 0) + Number(pkg.discount_amount || 0)));
    }
  };

  const handleBarcodeSubmit = (e) => {
    e.preventDefault();
    const code = barcodeInput.trim().toLowerCase();
    if (!code) return;
    for (const p of products) {
      if ((p.barcode || "").toLowerCase() === code || (p.sku || "").toLowerCase() === code) {
        if (p.has_variants) {
          setSizePickerProduct(p);
        } else {
          addLineToCart({ product: p, quantity: 1 });
        }
        setBarcodeInput("");
        return;
      }
      for (const v of p.variants || []) {
        if ((v.barcode || "").toLowerCase() === code || (v.sku || "").toLowerCase() === code) {
          addLineToCart({ product: p, variant: v, quantity: 1 });
          setBarcodeInput("");
          return;
        }
      }
    }
    setErrorMsg(`No product or uniform variant matched barcode/SKU '${barcodeInput}'.`);
  };

  const resetBill = () => {
    setCart([]);
    setBillDiscount("0");
    setPaymentMode("CASH");
    setReceivedAmount("");
    setTenderedAmount("");
    setTxnRef("");
    setNotes("");
    setSelectedStudent(null);
    setStudentQuery("");
    setIdempotencyKey(newIdempotencyKey());
    localStorage.removeItem(DRAFT_STORAGE_KEY);
  };

  const handleSaveBill = async ({ printAfter = false, sendWhatsApp = false }) => {
    setErrorMsg("");
    setSuccessMsg("");
    if (!isOnline) {
      setErrorMsg("Internet connection unavailable. Your billing draft is saved locally; reconnect to finalize stock & bill.");
      return;
    }
    if (!selectedStudent) {
      setErrorMsg("Please select a student before saving the bill.");
      return;
    }
    if (cart.length === 0) {
      setErrorMsg("Add at least one book, uniform, or store item to the bill.");
      return;
    }
    if (paymentMode === "PARTIAL") {
      const rec = Number(receivedAmount || 0);
      if (rec <= 0 || rec >= grandTotal) {
        setErrorMsg("Partial payment received amount must be greater than 0 and less than total.");
        return;
      }
    }

    setSaving(true);
    try {
      const res = await storeApi.createSale({
        student_id: selectedStudent.id,
        items: cart.map((c) => ({
          product_id: c.product_id,
          variant_id: c.variant_id,
          package_id: c.package_id,
          quantity: c.quantity,
          unit_rate: c.unit_rate,
          discount_amount: c.discount_amount || 0,
        })),
        payment_mode: paymentMode,
        received_amount: paymentMode === "PARTIAL" ? receivedAmount : 0,
        initial_payment_method: initialMethod,
        tendered_amount: tenderedAmount || null,
        transaction_reference: txnRef,
        discount_amount: billDiscount || 0,
        notes,
        idempotency_key: idempotencyKey,
        send_whatsapp: sendWhatsApp,
      });
      const savedSale = res.sale;
      setSuccessMsg(`Saved Bill ${savedSale.bill_number} (${formatINRCompact(savedSale.total_amount)})`);
      await loadCatalog();
      resetBill();
      if (printAfter || settings?.auto_print_on_save) {
        setCompletedSale(savedSale);
      }
    } catch (err) {
      setErrorMsg(err.message);
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="space-y-3">
      {!isOnline && (
        <div className="px-3 py-2 bg-amber-50 border border-amber-300 text-amber-900 text-xs font-medium flex items-center gap-2 rounded-sm">
          <AlertTriangle className="w-4 h-4 shrink-0" />
          Offline mode detected: Unsaved billing draft is preserved locally. Reconnect before finalizing bill & stock deduction.
        </div>
      )}
      {errorMsg && (
        <div className="px-3 py-2 bg-red-50 border border-red-300 text-red-800 text-xs font-medium flex items-center justify-between rounded-sm">
          <span>{errorMsg}</span>
          <button type="button" onClick={() => setErrorMsg("")}>
            <X className="w-3.5 h-3.5" />
          </button>
        </div>
      )}
      {successMsg && (
        <div className="px-3 py-2 bg-emerald-50 border border-emerald-300 text-emerald-900 text-xs font-semibold flex items-center justify-between rounded-sm">
          <span className="flex items-center gap-1.5">
            <CheckCircle2 className="w-4 h-4" />
            {successMsg}
          </span>
          {onNavigate && (
            <button
              type="button"
              onClick={() => onNavigate("store_sales")}
              className="underline text-emerald-800"
            >
              View Sales History
            </button>
          )}
        </div>
      )}

      {/* TOP SECTION: Bill Metadata & Student Selector */}
      <div className="bg-white border border-slate-200 rounded-sm p-3">
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-3 items-start">
          <div className="lg:col-span-3 border-b lg:border-b-0 lg:border-r border-slate-200 pb-2 lg:pb-0 lg:pr-3">
            <div className="text-xs uppercase font-bold text-slate-500">Next Bill Number</div>
            <div className="text-base font-bold text-slate-900 font-mono">
              {settings
                ? `${settings.bill_prefix}-${new Date().getFullYear()}-${String(settings.next_bill_sequence).padStart(6, "0")}`
                : "AUTO-BILL"}
            </div>
            <div className="text-xs text-slate-500 mt-0.5">
              {new Date().toLocaleDateString("en-GB")} · {new Date().toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })}
            </div>
          </div>

          <div className="lg:col-span-9 space-y-2">
            <div className="flex flex-wrap items-center gap-2">
              <div className="relative flex-1 min-w-[220px]">
                <Search className="w-4 h-4 text-slate-400 absolute left-2.5 top-2.5" />
                <input
                  ref={studentInputRef}
                  type="text"
                  value={studentQuery}
                  onChange={(e) => setStudentQuery(e.target.value)}
                  placeholder="Search student by Name, Adm No, Class or Mobile (F2)..."
                  className="w-full pl-9 pr-3 py-2 text-sm border border-slate-300 rounded-sm focus:outline-none focus:border-slate-900"
                />
              </div>
              <select
                value={studentClassFilter}
                onChange={(e) => setStudentClassFilter(e.target.value)}
                className="px-3 py-2 text-sm border border-slate-300 rounded-sm bg-white"
              >
                <option value="">{isTeacher ? "My Assigned Class" : "All Classes"}</option>
                {classes.map((c) => (
                  <option key={c.id} value={c.id}>
                    {c.name}
                  </option>
                ))}
              </select>
              {isTeacher && (
                <span className="px-3 py-2 text-xs font-semibold bg-blue-50 border border-blue-200 text-blue-900 rounded-sm">
                  Class Scope:{" "}
                  {assignedDivs.length > 0
                    ? assignedDivs.map((d) => `${d.class_name} ${d.name}`).join(", ")
                    : "No class assigned"}
                </span>
              )}
            </div>

            {studentResults.length > 0 && (
              <div className="max-h-48 overflow-y-auto border border-slate-300 rounded-sm bg-white divide-y divide-slate-100">
                {studentResults.map((s) => (
                  <button
                    key={s.id}
                    type="button"
                    onClick={() => {
                      setSelectedStudent(s);
                      setStudentResults([]);
                      setStudentQuery("");
                    }}
                    className="w-full px-3 py-2 text-left hover:bg-slate-100 flex items-center justify-between text-sm"
                  >
                    <span>
                      <strong className="font-mono">{s.admission_number}</strong> · {s.full_name}{" "}
                      <span className="text-slate-500">
                        ({formatClassDiv(s.class_name, s.division_name)})
                      </span>
                    </span>
                    <span className="text-slate-500 text-xs">{s.mobile_number || "No mobile"}</span>
                  </button>
                ))}
              </div>
            )}

            {selectedStudent ? (
              <div className="bg-slate-50 border border-slate-200 rounded-sm px-3 py-2.5 flex flex-wrap items-center justify-between gap-2 text-sm">
                <div className="flex flex-wrap items-center gap-x-4 gap-y-1">
                  <StudentAvatar
                    studentId={selectedStudent.id}
                    hasPhoto={selectedStudent.has_photo}
                    name={selectedStudent.full_name}
                    size="md"
                  />
                  <div>
                    <span className="text-slate-500">Adm No:</span>{" "}
                    <strong className="font-mono text-slate-900">{selectedStudent.admission_number}</strong>
                  </div>
                  <div>
                    <span className="text-slate-500">Student:</span>{" "}
                    <strong className="text-slate-900">{selectedStudent.full_name}</strong>
                  </div>
                  <div>
                    <span className="text-slate-500">Class:</span>{" "}
                    <strong className="text-slate-900">
                      {formatClassDiv(selectedStudent.class_name, selectedStudent.division_name)}
                    </strong>
                  </div>
                  <div>
                    <span className="text-slate-500">Parent:</span>{" "}
                    <span className="text-slate-800">{selectedStudent.parent_name || "—"}</span>
                  </div>
                  <div>
                    <span className="text-slate-500">Mobile:</span>{" "}
                    <span className="text-slate-800">{selectedStudent.mobile_number || "—"}</span>
                  </div>
                </div>
                <button
                  type="button"
                  onClick={() => setSelectedStudent(null)}
                  className="text-sm text-red-700 hover:underline font-medium"
                >
                  Change Student
                </button>
              </div>
            ) : (
              <div className="text-sm text-slate-500">
                Select a student to load class-wise textbooks, book packages, and uniform recommendations.
              </div>
            )}
          </div>
        </div>
      </div>

      {/* Mobile/Tablet PWA Tab Switcher */}
      <div className="lg:hidden grid grid-cols-2 gap-1.5 bg-white border border-slate-200 p-1.5 rounded-sm">
        <button
          type="button"
          onClick={() => setMobileTab("catalog")}
          className={`py-2.5 text-sm font-bold rounded-sm ${mobileTab === "catalog" ? "bg-slate-900 text-white" : "text-slate-700 bg-slate-50"
            }`}
        >
          Books & Uniforms ({filteredProducts.length})
        </button>
        <button
          type="button"
          onClick={() => setMobileTab("cart")}
          className={`py-2.5 text-sm font-bold rounded-sm ${mobileTab === "cart" ? "bg-blue-700 text-white" : "text-slate-700 bg-slate-50"
            }`}
        >
          Bill & Pay ({cart.length}) · {formatINRCompact(grandTotal)}
        </button>
      </div>

      {/* MAIN SPLIT: LEFT CATALOG + RIGHT CART */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-3 pb-14 lg:pb-0">
        {/* LEFT SECTION: Book Packages + Class Items + Product Search & Uniform Size Picker */}
        <div className={`lg:col-span-7 bg-white border border-slate-200 rounded-sm p-3.5 space-y-3 ${mobileTab === "cart" ? "hidden lg:block" : ""}`}>
          <div className="grid grid-cols-1 sm:grid-cols-12 gap-2">
            <div className="sm:col-span-7 relative">
              <Search className="w-4 h-4 text-slate-400 absolute left-2.5 top-2.5" />
              <input
                ref={productInputRef}
                type="text"
                value={prodQuery}
                onChange={(e) => setProdQuery(e.target.value)}
                placeholder="Search books, uniforms, notebooks, SKU (F4)..."
                className="w-full pl-9 pr-3 py-2 text-sm border border-slate-300 rounded-sm focus:outline-none focus:border-slate-900"
              />
            </div>
            <form onSubmit={handleBarcodeSubmit} className="sm:col-span-5 relative flex">
              <Barcode className="w-4 h-4 text-slate-400 absolute left-2.5 top-2.5" />
              <input
                ref={barcodeInputRef}
                type="text"
                value={barcodeInput}
                onChange={(e) => setBarcodeInput(e.target.value)}
                placeholder="Scan Barcode / SKU + Enter"
                className="w-full pl-9 pr-2 py-2 text-sm border border-slate-300 rounded-sm focus:outline-none focus:border-slate-900"
              />
            </form>
          </div>

          {/* Category Filter Chips */}
          <div className="flex flex-wrap gap-1.5">
            <button
              type="button"
              onClick={() => setSelectedCategoryId("")}
              className={`px-2.5 py-1.5 text-xs font-semibold border rounded-sm ${selectedCategoryId === ""
                  ? "bg-slate-900 text-white border-slate-900"
                  : "bg-slate-50 text-slate-700 border-slate-300 hover:bg-slate-100"
                }`}
            >
              All Items
            </button>
            {categories.map((c) => (
              <button
                key={c.id}
                type="button"
                onClick={() => setSelectedCategoryId(c.id)}
                className={`px-2.5 py-1.5 text-xs font-semibold border rounded-sm ${selectedCategoryId === c.id
                    ? "bg-slate-900 text-white border-slate-900"
                    : "bg-slate-50 text-slate-700 border-slate-300 hover:bg-slate-100"
                  }`}
              >
                {c.name}
              </button>
            ))}
          </div>

          {/* Recommended Class Book Packages */}
          {recommendedPackages.length > 0 && (
            <div className="border border-slate-200 bg-slate-50 p-2.5 rounded-sm">
              <div className="text-xs font-bold uppercase text-slate-600 mb-1.5 flex items-center gap-1.5">
                <BookOpen className="w-4 h-4" />
                {selectedStudent?.class_name
                  ? `Recommended Book Packages for ${selectedStudent.class_name}`
                  : "Class Book Packages (1-Click Add)"}
              </div>
              <div className="flex flex-wrap gap-2">
                {recommendedPackages.map((pkg) => (
                  <button
                    key={pkg.id}
                    type="button"
                    onClick={() => handleAddPackage(pkg)}
                    className="inline-flex items-center gap-2 px-3 py-2 bg-white border border-slate-300 hover:border-slate-900 rounded-sm text-sm text-left"
                  >
                    <PackagePlus className="w-4 h-4 text-slate-700 shrink-0" />
                    <span>
                      <strong className="text-slate-900">{pkg.name}</strong>{" "}
                      <span className="text-slate-500 text-xs">
                        ({(pkg.items || []).length} items · {formatINRCompact(pkg.net_price)})
                      </span>
                    </span>
                  </button>
                ))}
              </div>
            </div>
          )}

          {/* Class-applicable Textbooks highlight if student selected */}
          {selectedStudent && classApplicableProducts.length > 0 && (
            <div className="border border-blue-200 bg-blue-50/50 p-2.5 rounded-sm">
              <div className="text-xs font-bold uppercase text-blue-900 mb-1.5">
                {selectedStudent.class_name} Textbooks & Class Items
              </div>
              <div className="flex flex-wrap gap-1.5">
                {classApplicableProducts.slice(0, 10).map((p) => (
                  <button
                    key={`rec-${p.id}`}
                    type="button"
                    onClick={() => handleProductClick(p)}
                    className="inline-flex items-center gap-1.5 px-2.5 py-1 text-sm bg-white border border-blue-300 hover:border-blue-700 rounded-sm text-slate-900"
                  >
                    <ProductAvatar product={p} size="xs" />
                    <span>+ {p.name} ({formatINRCompact(p.selling_rate)})</span>
                  </button>
                ))}
              </div>
            </div>
          )}

          {/* Uniform Size Quick Selector Inline Panel */}
          {sizePickerProduct && (
            <div className="border-2 border-slate-900 bg-slate-50 p-3 rounded-sm">
              <div className="flex items-center justify-between mb-2">
                <div className="text-sm font-bold text-slate-900 flex items-center gap-2">
                  <ProductAvatar product={sizePickerProduct} size="sm" />
                  <span>Select Size for {sizePickerProduct.name}</span>
                </div>
                <button
                  type="button"
                  onClick={() => setSizePickerProduct(null)}
                  className="text-sm text-slate-600 hover:text-slate-900 font-medium"
                >
                  Close
                </button>
              </div>
              <div className="grid grid-cols-2 sm:grid-cols-4 gap-2">
                {(sizePickerProduct.variants || [])
                  .filter((v) => v.is_active)
                  .map((v) => (
                    <button
                      key={v.id}
                      type="button"
                      disabled={v.available_stock <= 0}
                      onClick={() => {
                        addLineToCart({ product: sizePickerProduct, variant: v, quantity: 1 });
                      }}
                      className={`p-2.5 border rounded-sm text-left text-sm ${v.available_stock <= 0
                          ? "bg-slate-100 text-slate-400 border-slate-200 cursor-not-allowed"
                          : "bg-white border-slate-300 hover:border-slate-900 hover:bg-slate-50"
                        }`}
                    >
                      <div className="font-bold text-slate-900">
                        Size {v.size_label} {v.gender && v.gender !== "ALL" ? `(${v.gender})` : ""}
                      </div>
                      <div className="flex justify-between text-xs text-slate-600 mt-0.5">
                        <span>{formatINRCompact(v.selling_rate)}</span>
                        <span className={v.available_stock <= v.minimum_stock_level ? "text-amber-700 font-semibold" : ""}>
                          Stk: {v.available_stock}
                        </span>
                      </div>
                    </button>
                  ))}
              </div>
            </div>
          )}

          {/* Product Table */}
          <div className="border border-slate-200 rounded-sm overflow-x-auto max-h-[400px] overflow-y-auto">
            <table className="w-full text-sm border-collapse">
              <thead className="bg-slate-100 text-slate-700 sticky top-0 border-b border-slate-200 text-xs uppercase">
                <tr>
                  <th className="text-left px-3 py-2.5 font-semibold">Product</th>
                  <th className="text-left px-2.5 py-2.5 font-semibold">Category</th>
                  <th className="text-right px-2.5 py-2.5 font-semibold">Rate</th>
                  <th className="text-right px-2.5 py-2.5 font-semibold">Stock</th>
                  <th className="text-right px-3 py-2.5 font-semibold">Action</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {filteredProducts.length === 0 ? (
                  <tr>
                    <td colSpan={5} className="px-3 py-8 text-center text-slate-500 space-y-2 text-sm">
                      <div>No products available matching this filter.</div>
                      {isSuperAdmin && products.length === 0 && onNavigate && (
                        <button
                          type="button"
                          onClick={() => onNavigate("store_products")}
                          className="inline-flex items-center gap-1 px-3 py-2 bg-slate-900 text-white font-semibold rounded-sm text-sm"
                        >
                          <Plus className="w-4 h-4" />
                          Add Books & Uniforms in Products
                        </button>
                      )}
                    </td>
                  </tr>
                ) : (
                  filteredProducts.map((p) => (
                    <tr key={p.id} className="hover:bg-slate-50">
                      <td className="px-3 py-2">
                        <div className="flex items-center gap-2.5">
                          <ProductAvatar product={p} size="sm" />
                          <div>
                            <div className="font-semibold text-slate-900">{p.name}</div>
                            <div className="text-xs text-slate-500">
                              {p.product_code}
                              {p.applicable_class_names?.length > 0 && ` · ${p.applicable_class_names.join(", ")}`}
                              {p.has_variants && ` · ${(p.variants || []).length} sizes`}
                            </div>
                          </div>
                        </div>
                      </td>
                      <td className="px-2.5 py-2 text-slate-600 text-xs">{p.category_name}</td>
                      <td className="px-2.5 py-2 text-right font-mono font-semibold">
                        {p.has_variants ? "By Size" : formatINRCompact(p.selling_rate)}
                      </td>
                      <td className="px-2.5 py-2 text-right">
                        <span
                          className={`font-semibold ${p.available_stock <= 0
                              ? "text-red-700"
                              : p.available_stock <= p.minimum_stock_level
                                ? "text-amber-700"
                                : "text-emerald-700"
                            }`}
                        >
                          {p.available_stock}
                        </span>
                      </td>
                      <td className="px-3 py-2 text-right">
                        <button
                          type="button"
                          disabled={p.available_stock <= 0}
                          onClick={() => handleProductClick(p)}
                          className="inline-flex items-center gap-1 px-2.5 py-1.5 text-xs font-semibold bg-slate-900 hover:bg-slate-800 disabled:bg-slate-300 text-white rounded-sm"
                        >
                          <Plus className="w-3.5 h-3.5" />
                          {p.has_variants ? "Sizes" : "Add"}
                        </button>
                      </td>
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </div>
        </div>

        {/* RIGHT & BOTTOM SECTION: Selected Items Cart + Payment & Save */}
        <div className={`lg:col-span-5 flex flex-col gap-3 ${mobileTab === "catalog" ? "hidden lg:flex" : ""}`}>
          <div className="bg-white border border-slate-200 rounded-sm p-3.5 flex-1 flex flex-col">
            <div className="flex items-center justify-between border-b border-slate-200 pb-2 mb-2">
              <h3 className="text-sm font-bold uppercase text-slate-700">
                Bill Items ({cart.length})
              </h3>
              {cart.length > 0 && (
                <button
                  type="button"
                  onClick={resetBill}
                  className="text-xs text-red-700 hover:underline font-medium"
                >
                  Clear Cart
                </button>
              )}
            </div>

            <div className="flex-1 overflow-x-auto max-h-[290px] overflow-y-auto border border-slate-200 rounded-sm">
              <table className="w-full text-sm border-collapse">
                <thead className="bg-slate-100 text-slate-700 sticky top-0 border-b border-slate-200 text-xs uppercase">
                  <tr>
                    <th className="text-left px-2.5 py-2 font-semibold">Item / Size</th>
                    <th className="text-center px-1.5 py-2 font-semibold">Qty</th>
                    <th className="text-right px-1.5 py-2 font-semibold">Rate</th>
                    <th className="text-right px-2.5 py-2 font-semibold">Total</th>
                    <th className="px-1.5 py-2"></th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {cart.length === 0 ? (
                    <tr>
                      <td colSpan={5} className="px-3 py-8 text-center text-slate-400 text-sm">
                        Select books, packages, or uniform sizes from the left panel.
                      </td>
                    </tr>
                  ) : (
                    cart.map((item) => {
                      const lineTotal = Math.max(
                        0,
                        item.unit_rate * item.quantity - Number(item.discount_amount || 0)
                      );
                      return (
                        <tr key={item.key}>
                          <td className="px-2.5 py-2">
                            <div className="flex items-center gap-2">
                              <ProductAvatar product={item} size="xs" />
                              <div>
                                <div className="font-semibold text-slate-900">{item.product_name}</div>
                                {item.variant_label && (
                                  <div className="text-xs text-slate-500">Size: {item.variant_label}</div>
                                )}
                              </div>
                            </div>
                          </td>
                          <td className="px-1.5 py-2 text-center">
                            <div className="inline-flex items-center border border-slate-300 rounded-sm">
                              <button
                                type="button"
                                onClick={() =>
                                  setCart((prev) =>
                                    prev.map((x) =>
                                      x.key === item.key && x.quantity > 1
                                        ? { ...x, quantity: x.quantity - 1 }
                                        : x
                                    )
                                  )
                                }
                                className="px-2 py-1 bg-slate-50 hover:bg-slate-100 font-semibold"
                              >
                                -
                              </button>
                              <input
                                type="number"
                                min={1}
                                max={item.available_stock}
                                value={item.quantity}
                                onChange={(e) => {
                                  const v = Math.max(1, parseInt(e.target.value || "1", 10));
                                  if (v > item.available_stock) {
                                    setErrorMsg(`Max available stock is ${item.available_stock}`);
                                    return;
                                  }
                                  setCart((prev) =>
                                    prev.map((x) => (x.key === item.key ? { ...x, quantity: v } : x))
                                  );
                                }}
                                className="w-11 text-center text-sm py-1 focus:outline-none"
                              />
                              <button
                                type="button"
                                onClick={() => {
                                  if (item.quantity + 1 > item.available_stock) {
                                    setErrorMsg(`Max available stock is ${item.available_stock}`);
                                    return;
                                  }
                                  setCart((prev) =>
                                    prev.map((x) =>
                                      x.key === item.key ? { ...x, quantity: x.quantity + 1 } : x
                                    )
                                  );
                                }}
                                className="px-2 py-1 bg-slate-50 hover:bg-slate-100 font-semibold"
                              >
                                +
                              </button>
                            </div>
                          </td>
                          <td className="px-1.5 py-2 text-right font-mono">
                            {formatINRCompact(item.unit_rate)}
                          </td>
                          <td className="px-2.5 py-2 text-right font-mono font-semibold">
                            {formatINRCompact(lineTotal)}
                          </td>
                          <td className="px-1.5 py-2 text-right">
                            <button
                              type="button"
                              onClick={() =>
                                setCart((prev) => prev.filter((x) => x.key !== item.key))
                              }
                              className="text-red-600 hover:text-red-800 p-1"
                              title="Remove item"
                            >
                              <Trash2 className="w-4 h-4" />
                            </button>
                          </td>
                        </tr>
                      );
                    })
                  )}
                </tbody>
              </table>
            </div>

            {/* Totals & Payment Panel */}
            <div className="mt-3 pt-3 border-t border-slate-200 space-y-2.5 text-sm">
              <div className="grid grid-cols-2 gap-2">
                <div className="flex justify-between items-center bg-slate-50 px-3 py-2 border border-slate-200 rounded-sm">
                  <span className="text-slate-600">Subtotal</span>
                  <strong className="font-mono">{formatINRCompact(subtotal)}</strong>
                </div>
                <div className="flex justify-between items-center bg-slate-50 px-3 py-2 border border-slate-200 rounded-sm">
                  <span className="text-slate-600">Discount (₹)</span>
                  <input
                    type="number"
                    min="0"
                    step="1"
                    value={billDiscount}
                    onChange={(e) => setBillDiscount(e.target.value)}
                    className="w-24 text-right border border-slate-300 rounded-sm px-2 py-1 bg-white font-mono text-sm"
                  />
                </div>
              </div>

              <div className="flex justify-between items-center bg-slate-900 text-white px-3.5 py-2.5 rounded-sm">
                <span className="font-semibold uppercase tracking-wide text-sm">Grand Total</span>
                <span className="text-lg font-bold font-mono">{formatINRCompact(grandTotal)}</span>
              </div>

              {/* Payment Options (Strictly 4) */}
              <div>
                <div className="text-xs font-bold uppercase text-slate-600 mb-1.5">Payment Method</div>
                <div className="grid grid-cols-4 gap-1.5">
                  {[
                    { id: "CASH", label: "Cash" },
                    { id: "GPAY", label: "GPay / UPI" },
                    { id: "NOT_PAID", label: "Not Paid" },
                    { id: "PARTIAL", label: "Partial" },
                  ].map((pm) => (
                    <button
                      key={pm.id}
                      type="button"
                      onClick={() => setPaymentMode(pm.id)}
                      className={`py-2 px-2 text-sm font-semibold border rounded-sm ${paymentMode === pm.id
                          ? "bg-blue-700 text-white border-blue-700"
                          : "bg-white text-slate-700 border-slate-300 hover:bg-slate-50"
                        }`}
                    >
                      {pm.label}
                    </button>
                  ))}
                </div>
              </div>

              {paymentMode === "CASH" && (
                <div className="grid grid-cols-2 gap-2">
                  <div>
                    <label className="block text-xs font-medium text-slate-600 mb-1">Cash Tendered (₹)</label>
                    <input
                      type="number"
                      min="0"
                      value={tenderedAmount}
                      onChange={(e) => setTenderedAmount(e.target.value)}
                      placeholder={String(grandTotal)}
                      className="w-full px-3 py-2 text-sm border border-slate-300 rounded-sm font-mono"
                    />
                  </div>
                  <div className="bg-slate-50 border border-slate-200 px-3 py-2 rounded-sm flex flex-col justify-center">
                    <span className="text-xs text-slate-500">Change Return</span>
                    <strong className="font-mono text-base text-slate-900">{formatINRCompact(cashChangePreview)}</strong>
                  </div>
                </div>
              )}

              {paymentMode === "GPAY" && (
                <div>
                  <label className="block text-xs font-medium text-slate-600 mb-1">
                    GPay / UPI Transaction Ref (Optional)
                  </label>
                  <input
                    type="text"
                    value={txnRef}
                    onChange={(e) => setTxnRef(e.target.value)}
                    placeholder="e.g. UPI Ref 4123..."
                    className="w-full px-3 py-2 text-sm border border-slate-300 rounded-sm"
                  />
                </div>
              )}

              {paymentMode === "PARTIAL" && (
                <div className="grid grid-cols-3 gap-2">
                  <div>
                    <label className="block text-xs font-medium text-slate-600 mb-1">Received Now (₹)</label>
                    <input
                      type="number"
                      min="1"
                      max={Math.max(1, grandTotal - 1)}
                      value={receivedAmount}
                      onChange={(e) => setReceivedAmount(e.target.value)}
                      placeholder="1000"
                      className="w-full px-2.5 py-2 text-sm border border-slate-300 rounded-sm font-mono"
                    />
                  </div>
                  <div>
                    <label className="block text-xs font-medium text-slate-600 mb-1">Via</label>
                    <select
                      value={initialMethod}
                      onChange={(e) => setInitialMethod(e.target.value)}
                      className="w-full px-2.5 py-2 text-sm border border-slate-300 rounded-sm bg-white"
                    >
                      <option value="CASH">Cash</option>
                      <option value="GPAY">GPay</option>
                    </select>
                  </div>
                  <div className="bg-amber-50 border border-amber-200 px-2.5 py-1.5 rounded-sm flex flex-col justify-center">
                    <span className="text-xs text-amber-800">Pending</span>
                    <strong className="font-mono text-amber-900">{formatINRCompact(pendingPreview)}</strong>
                  </div>
                </div>
              )}

              <div className="grid grid-cols-2 gap-2 text-sm bg-slate-50 px-3 py-2 border border-slate-200 rounded-sm">
                <div>
                  Received: <strong className="text-emerald-700 font-mono">{formatINRCompact(paidPreview)}</strong>
                </div>
                <div className="text-right">
                  Pending: <strong className="text-amber-700 font-mono">{formatINRCompact(pendingPreview)}</strong>
                </div>
              </div>

              <div className="grid grid-cols-2 sm:grid-cols-4 gap-1.5 pt-1 text-sm">
                <button
                  type="button"
                  disabled={saving}
                  onClick={() => handleSaveBill({ printAfter: false, sendWhatsApp: false })}
                  className="inline-flex items-center justify-center gap-1.5 py-2.5 px-2.5 bg-slate-900 hover:bg-slate-800 disabled:opacity-50 text-white font-semibold rounded-sm"
                >
                  <Save className="w-4 h-4" />
                  Save Bill
                </button>
                <button
                  type="button"
                  disabled={saving}
                  onClick={() => handleSaveBill({ printAfter: true, sendWhatsApp: false })}
                  className="inline-flex items-center justify-center gap-1.5 py-2.5 px-2.5 bg-blue-700 hover:bg-blue-800 disabled:opacity-50 text-white font-semibold rounded-sm"
                >
                  <Printer className="w-4 h-4" />
                  Save & Print
                </button>
                <button
                  type="button"
                  disabled={saving}
                  onClick={() => handleSaveBill({ printAfter: true, sendWhatsApp: true })}
                  className="inline-flex items-center justify-center gap-1.5 py-2.5 px-2.5 bg-emerald-700 hover:bg-emerald-800 disabled:opacity-50 text-white font-semibold rounded-sm"
                >
                  <MessageSquare className="w-4 h-4" />
                  Save & WA
                </button>
                <button
                  type="button"
                  onClick={resetBill}
                  className="inline-flex items-center justify-center gap-1.5 py-2.5 px-2.5 border border-slate-300 bg-white hover:bg-slate-100 text-slate-800 font-semibold rounded-sm"
                >
                  Cancel
                </button>
              </div>
            </div>
          </div>
        </div>
      </div>

      {/* Sticky Mobile Checkout Summary */}
      {mobileTab === "catalog" && cart.length > 0 && (
        <div className="lg:hidden fixed bottom-12 inset-x-0 z-20 bg-slate-900 text-white px-3.5 py-2.5 flex items-center justify-between">
          <div className="text-sm">
            <span className="font-semibold">{cart.length} item(s)</span> ·{" "}
            <strong className="font-mono text-base">{formatINRCompact(grandTotal)}</strong>
          </div>
          <button
            type="button"
            onClick={() => setMobileTab("cart")}
            className="px-3.5 py-1.5 bg-blue-600 text-white text-sm font-bold rounded-sm"
          >
            Review & Pay →
          </button>
        </div>
      )}

      {completedSale && (
        <ReceiptPrintModal sale={completedSale} onClose={() => setCompletedSale(null)} />
      )}
    </div>
  );
}
