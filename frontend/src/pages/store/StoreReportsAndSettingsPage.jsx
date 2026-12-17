import React, { useEffect, useState } from "react";
import { Download, FileText, Printer, Save } from "lucide-react";
import { storeApi, studentsApi } from "../../api/storeClient";

const REPORT_TYPES = [
  { id: "daily_sales", label: "Daily Sales Report" },
  { id: "monthly_sales", label: "Monthly Sales Report" },
  { id: "academic_year_sales", label: "Academic Year Sales Report" },
  { id: "cash_collection", label: "Cash Collection Report" },
  { id: "gpay_collection", label: "GPay Collection Report" },
  { id: "pending_payments", label: "Pending Payment Report" },
  { id: "student_wise", label: "Student-Wise Purchase Report" },
  { id: "class_wise", label: "Class-Wise Sales Report" },
  { id: "product_wise", label: "Product-Wise Sales Report" },
  { id: "category_wise", label: "Category-Wise Sales Report" },
  { id: "uniform_size_stock", label: "Uniform Size-Wise Stock Report" },
  { id: "textbook_stock", label: "Textbook Stock Report" },
  { id: "stock_movement", label: "Stock Movement Report" },
  { id: "low_stock", label: "Low-Stock Report" },
  { id: "purchases", label: "Purchase Report" },
  { id: "sales_returns", label: "Sales Return Report" },
  { id: "gross_profit", label: "Gross Profit Report" },
  { id: "daily_closing", label: "Daily Closing Report" },
];

export function StoreReportsPage() {
  const todayIso = new Date().toLocaleDateString("en-CA");
  const [reportType, setReportType] = useState("daily_sales");
  const [startDate, setStartDate] = useState(todayIso);
  const [endDate, setEndDate] = useState(todayIso);
  const [q, setQ] = useState("");
  const [classId, setClassId] = useState("");
  const [classes, setClasses] = useState([]);
  const [report, setReport] = useState(null);
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    studentsApi.classes().then(setClasses).catch(() => {});
  }, []);

  const loadReport = () => {
    setLoading(true);
    storeApi
      .report({ report_type: reportType, start_date: startDate, end_date: endDate, q, class_id: classId })
      .then(setReport)
      .catch(() => {})
      .finally(() => setLoading(false));
  };

  useEffect(() => {
    loadReport();
  }, [reportType, startDate, endDate, q, classId]);

  return (
    <div className="space-y-3">
      <div className="bg-white border border-slate-200 rounded-sm p-3 flex flex-wrap items-end justify-between gap-2 text-xs">
        <div className="flex flex-wrap items-end gap-2">
          <div>
            <label className="block font-semibold mb-0.5">Report Type</label>
            <select
              value={reportType}
              onChange={(e) => setReportType(e.target.value)}
              className="px-2.5 py-1.5 border border-slate-300 rounded-sm bg-white"
            >
              {REPORT_TYPES.map((r) => (
                <option key={r.id} value={r.id}>
                  {r.label}
                </option>
              ))}
            </select>
          </div>
          <div>
            <label className="block font-semibold mb-0.5">From</label>
            <input
              type="date"
              value={startDate}
              onChange={(e) => setStartDate(e.target.value)}
              className="px-2 py-1.5 border border-slate-300 rounded-sm"
            />
          </div>
          <div>
            <label className="block font-semibold mb-0.5">To</label>
            <input
              type="date"
              value={endDate}
              onChange={(e) => setEndDate(e.target.value)}
              className="px-2 py-1.5 border border-slate-300 rounded-sm"
            />
          </div>
          <div>
            <label className="block font-semibold mb-0.5">Class</label>
            <select
              value={classId}
              onChange={(e) => setClassId(e.target.value)}
              className="px-2 py-1.5 border border-slate-300 rounded-sm bg-white"
            >
              <option value="">All Classes</option>
              {classes.map((c) => (
                <option key={c.id} value={c.id}>
                  {c.name}
                </option>
              ))}
            </select>
          </div>
          <div>
            <label className="block font-semibold mb-0.5">Search</label>
            <input
              type="text"
              value={q}
              onChange={(e) => setQ(e.target.value)}
              placeholder="Filter rows..."
              className="px-2.5 py-1.5 border border-slate-300 rounded-sm w-40"
            />
          </div>
        </div>

        <div className="flex flex-wrap gap-1.5">
          <button
            type="button"
            onClick={() =>
              storeApi.downloadReport({
                report_type: reportType,
                start_date: startDate,
                end_date: endDate,
                q,
                class_id: classId,
                format: "xlsx",
              })
            }
            className="inline-flex items-center gap-1 px-2.5 py-1.5 border border-slate-300 bg-white hover:bg-slate-50 font-semibold rounded-sm"
          >
            <Download className="w-3.5 h-3.5" />
            Excel
          </button>
          <button
            type="button"
            onClick={() =>
              storeApi.downloadReport({
                report_type: reportType,
                start_date: startDate,
                end_date: endDate,
                q,
                class_id: classId,
                format: "pdf",
              })
            }
            className="inline-flex items-center gap-1 px-2.5 py-1.5 border border-slate-300 bg-white hover:bg-slate-50 font-semibold rounded-sm"
          >
            <FileText className="w-3.5 h-3.5" />
            PDF
          </button>
          <button
            type="button"
            onClick={() => window.print()}
            className="inline-flex items-center gap-1 px-2.5 py-1.5 bg-slate-900 text-white font-semibold rounded-sm"
          >
            <Printer className="w-3.5 h-3.5" />
            Print
          </button>
        </div>
      </div>

      {report?.summary && Object.keys(report.summary).length > 0 && (
        <div className="flex flex-wrap gap-2">
          {Object.entries(report.summary).map(([k, v]) => (
            <div key={k} className="bg-white border border-slate-200 rounded-sm px-3 py-1.5 text-xs">
              <span className="text-slate-500 capitalize">{k.replace(/_/g, " ")}: </span>
              <strong className="font-mono text-slate-900">{v}</strong>
            </div>
          ))}
        </div>
      )}

      <div className="bg-white border border-slate-200 rounded-sm overflow-x-auto">
        <div className="px-3 py-2 border-b border-slate-200 text-xs font-bold text-slate-800">
          {report?.title || "Report"}
        </div>
        <table className="w-full text-xs border-collapse">
          <thead className="bg-slate-100 border-b border-slate-200">
            <tr>
              {(report?.headers || []).map((h) => (
                <th key={h} className="text-left px-2.5 py-2 font-semibold">
                  {h}
                </th>
              ))}
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {loading ? (
              <tr>
                <td colSpan={(report?.headers || []).length || 1} className="px-3 py-6 text-center text-slate-500">
                  Loading report...
                </td>
              </tr>
            ) : (report?.rows || []).length === 0 ? (
              <tr>
                <td colSpan={(report?.headers || []).length || 1} className="px-3 py-6 text-center text-slate-500">
                  No matching rows for selected filters.
                </td>
              </tr>
            ) : (
              report.rows.map((r, idx) => (
                <tr key={idx} className="hover:bg-slate-50">
                  {r.map((cell, ci) => (
                    <td key={ci} className="px-2.5 py-1.5">
                      {cell}
                    </td>
                  ))}
                </tr>
              ))
            )}
          </tbody>
        </table>
      </div>
    </div>
  );
}

export function StoreSettingsPage({ userRole, isSuperAdmin = false }) {
  const isAdmin = Boolean(isSuperAdmin);
  const [form, setForm] = useState(null);
  const [msg, setMsg] = useState("");

  useEffect(() => {
    storeApi.settings().then(setForm).catch(() => {});
  }, []);

  if (!form) {
    return <div className="p-6 text-xs text-slate-500">Loading store settings...</div>;
  }

  const handleSave = async (e) => {
    e.preventDefault();
    setMsg("");
    try {
      const updated = await storeApi.updateSettings(form);
      setForm(updated);
      setMsg("Store receipt and printer settings saved.");
    } catch (err) {
      alert(err.message);
    }
  };

  return (
    <form onSubmit={handleSave} className="bg-white border border-slate-200 rounded-sm p-4 space-y-3 text-xs max-w-2xl">
      <h3 className="text-sm font-bold text-slate-900 border-b border-slate-200 pb-2">
        School Store Receipt, Numbering & Printer Settings
      </h3>
      {msg && (
        <div className="px-3 py-2 bg-emerald-50 border border-emerald-200 text-emerald-900 rounded-sm">{msg}</div>
      )}

      <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
        <div>
          <label className="block font-semibold mb-0.5">School Name (Receipt Header)</label>
          <input
            disabled={!isAdmin}
            value={form.school_name}
            onChange={(e) => setForm({ ...form, school_name: e.target.value })}
            className="w-full px-2.5 py-1.5 border border-slate-300 rounded-sm"
          />
        </div>
        <div>
          <label className="block font-semibold mb-0.5">Subtitle / Location</label>
          <input
            disabled={!isAdmin}
            value={form.school_subtitle}
            onChange={(e) => setForm({ ...form, school_subtitle: e.target.value })}
            className="w-full px-2.5 py-1.5 border border-slate-300 rounded-sm"
          />
        </div>
        <div>
          <label className="block font-semibold mb-0.5">Store Title</label>
          <input
            disabled={!isAdmin}
            value={form.store_title}
            onChange={(e) => setForm({ ...form, store_title: e.target.value })}
            className="w-full px-2.5 py-1.5 border border-slate-300 rounded-sm"
          />
        </div>
        <div>
          <label className="block font-semibold mb-0.5">Contact Number</label>
          <input
            disabled={!isAdmin}
            value={form.contact_number}
            onChange={(e) => setForm({ ...form, contact_number: e.target.value })}
            className="w-full px-2.5 py-1.5 border border-slate-300 rounded-sm"
          />
        </div>
        <div className="sm:col-span-2">
          <label className="block font-semibold mb-0.5">Address</label>
          <input
            disabled={!isAdmin}
            value={form.address}
            onChange={(e) => setForm({ ...form, address: e.target.value })}
            className="w-full px-2.5 py-1.5 border border-slate-300 rounded-sm"
          />
        </div>
        <div className="sm:col-span-2">
          <label className="block font-semibold mb-0.5">Logo Image URL or Data URI</label>
          <input
            disabled={!isAdmin}
            value={form.logo_url}
            onChange={(e) => setForm({ ...form, logo_url: e.target.value })}
            placeholder="https://... or /icons/icon-192.png"
            className="w-full px-2.5 py-1.5 border border-slate-300 rounded-sm"
          />
        </div>
        <div>
          <label className="block font-semibold mb-0.5">Default Printer Format</label>
          <select
            disabled={!isAdmin}
            value={form.printer_type}
            onChange={(e) => setForm({ ...form, printer_type: e.target.value })}
            className="w-full px-2.5 py-1.5 border border-slate-300 rounded-sm bg-white"
          >
            <option value="58MM">58 mm Thermal Printer</option>
            <option value="80MM">80 mm Thermal Printer</option>
            <option value="A4">A4 Invoice</option>
          </select>
        </div>
        <div>
          <label className="block font-semibold mb-0.5">Bill Number Prefix</label>
          <input
            disabled={!isAdmin}
            value={form.bill_prefix}
            onChange={(e) => setForm({ ...form, bill_prefix: e.target.value })}
            className="w-full px-2.5 py-1.5 border border-slate-300 rounded-sm"
          />
        </div>
        <div className="sm:col-span-2">
          <label className="block font-semibold mb-0.5">Receipt Footer</label>
          <input
            disabled={!isAdmin}
            value={form.receipt_footer}
            onChange={(e) => setForm({ ...form, receipt_footer: e.target.value })}
            className="w-full px-2.5 py-1.5 border border-slate-300 rounded-sm"
          />
        </div>
      </div>

      <div className="space-y-1.5 pt-1">
        <label className="flex items-center gap-2">
          <input
            type="checkbox"
            disabled={!isAdmin}
            checked={form.auto_print_on_save}
            onChange={(e) => setForm({ ...form, auto_print_on_save: e.target.checked })}
          />
          Open Receipt Preview automatically after saving a bill
        </label>
        <label className="flex items-center gap-2">
          <input
            type="checkbox"
            disabled={!isAdmin}
            checked={form.auto_send_whatsapp_bill}
            onChange={(e) => setForm({ ...form, auto_send_whatsapp_bill: e.target.checked })}
          />
          Automatically queue WhatsApp bill receipt (for consented parents)
        </label>
        <label className="flex items-center gap-2">
          <input
            type="checkbox"
            disabled={!isAdmin}
            checked={form.auto_send_whatsapp_payment}
            onChange={(e) => setForm({ ...form, auto_send_whatsapp_payment: e.target.checked })}
          />
          Automatically queue WhatsApp payment confirmation on pending collection
        </label>
      </div>

      {isAdmin && (
        <div className="pt-2 border-t border-slate-200 flex justify-end">
          <button
            type="submit"
            className="inline-flex items-center gap-1.5 px-4 py-1.5 bg-slate-900 text-white font-semibold rounded-sm"
          >
            <Save className="w-3.5 h-3.5" />
            Save Settings
          </button>
        </div>
      )}
    </form>
  );
}
