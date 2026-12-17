import React, { useEffect, useState } from "react";
import { Plus, Receipt, Wallet, PackagePlus } from "lucide-react";
import { formatINRCompact, storeApi } from "../../api/storeClient";
import ReceiptPrintModal from "../../components/ReceiptPrintModal";

export default function StoreDashboardPage({ onNavigate }) {
  const todayIso = new Date().toLocaleDateString("en-CA");
  const [date, setDate] = useState(todayIso);
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [selectedSale, setSelectedSale] = useState(null);

  const load = (d = date) => {
    setLoading(true);
    storeApi
      .dashboard(d)
      .then(setData)
      .catch(() => {})
      .finally(() => setLoading(false));
  };

  useEffect(() => {
    load(date);
  }, [date]);

  const m = data?.metrics || {};
  const cards = [
    { label: "Today's Total Sales", value: formatINRCompact(m.today_total_sales), tone: "text-slate-900" },
    { label: "Today's Cash Collection", value: formatINRCompact(m.today_cash_collection), tone: "text-emerald-700" },
    { label: "Today's GPay Collection", value: formatINRCompact(m.today_gpay_collection), tone: "text-blue-700" },
    { label: "Total Pending Payments", value: formatINRCompact(m.total_pending_payments), tone: "text-amber-700" },
    { label: "Today's Bills", value: m.today_bills_count ?? 0, tone: "text-slate-900" },
    { label: "Monthly Sales", value: formatINRCompact(m.monthly_sales), tone: "text-slate-900" },
    { label: "Total Products", value: m.total_products ?? 0, tone: "text-slate-900" },
    { label: "Available Stock (Units)", value: m.available_stock ?? 0, tone: "text-slate-900" },
    { label: "Low-Stock Items", value: m.low_stock_products ?? 0, tone: "text-amber-700" },
    { label: "Out-of-Stock Items", value: m.out_of_stock_products ?? 0, tone: "text-red-700" },
    { label: "Total Inventory Value", value: formatINRCompact(m.total_inventory_value), tone: "text-slate-900" },
  ];

  return (
    <div className="space-y-4">
      {/* Top Toolbar: Date Filter + Quick Actions */}
      <div className="bg-white border border-slate-200 rounded-sm p-3 flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <label className="text-xs font-semibold text-slate-600">Date:</label>
          <input
            type="date"
            value={date}
            onChange={(e) => setDate(e.target.value)}
            className="px-2.5 py-1 text-xs border border-slate-300 rounded-sm"
          />
          <button
            type="button"
            onClick={() => load(date)}
            className="px-2.5 py-1 text-xs font-semibold border border-slate-300 bg-slate-50 hover:bg-slate-100 rounded-sm"
          >
            Refresh
          </button>
        </div>

        <div className="flex flex-wrap items-center gap-1.5">
          <button
            type="button"
            onClick={() => onNavigate("store_billing")}
            className="inline-flex items-center gap-1 px-3 py-1.5 text-xs font-semibold bg-slate-900 hover:bg-slate-800 text-white rounded-sm"
          >
            <Receipt className="w-3.5 h-3.5" />
            New Bill
          </button>
          <button
            type="button"
            onClick={() => onNavigate("store_products")}
            className="inline-flex items-center gap-1 px-2.5 py-1.5 text-xs font-semibold border border-slate-300 bg-white hover:bg-slate-50 text-slate-800 rounded-sm"
          >
            <Plus className="w-3.5 h-3.5" />
            Add Product
          </button>
          <button
            type="button"
            onClick={() => onNavigate("store_stock_entry")}
            className="inline-flex items-center gap-1 px-2.5 py-1.5 text-xs font-semibold border border-slate-300 bg-white hover:bg-slate-50 text-slate-800 rounded-sm"
          >
            <PackagePlus className="w-3.5 h-3.5" />
            Stock Entry
          </button>
          <button
            type="button"
            onClick={() => onNavigate("store_payments")}
            className="inline-flex items-center gap-1 px-2.5 py-1.5 text-xs font-semibold border border-slate-300 bg-white hover:bg-slate-50 text-slate-800 rounded-sm"
          >
            <Wallet className="w-3.5 h-3.5" />
            Collect Payment
          </button>
        </div>
      </div>

      {/* Compact Metric Grid */}
      <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-4 xl:grid-cols-6 gap-2.5">
        {cards.map((c) => (
          <div key={c.label} className="bg-white border border-slate-200 rounded-sm px-3 py-2.5">
            <div className="text-[11px] font-medium text-slate-500 truncate">{c.label}</div>
            <div className={`text-base font-bold font-mono mt-0.5 ${c.tone}`}>
              {loading ? "—" : c.value}
            </div>
          </div>
        ))}
      </div>

      {/* Recent Transactions */}
      <div className="bg-white border border-slate-200 rounded-sm">
        <div className="px-3 py-2 border-b border-slate-200 flex items-center justify-between">
          <h3 className="text-xs font-bold uppercase text-slate-700">Recent Store Bills</h3>
          <button
            type="button"
            onClick={() => onNavigate("store_sales")}
            className="text-xs font-semibold text-blue-700 hover:underline"
          >
            View All Sales
          </button>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-xs border-collapse">
            <thead className="bg-slate-50 border-b border-slate-200 text-slate-700">
              <tr>
                <th className="text-left px-3 py-2 font-semibold">Bill No</th>
                <th className="text-left px-2 py-2 font-semibold">Date</th>
                <th className="text-left px-2 py-2 font-semibold">Student</th>
                <th className="text-left px-2 py-2 font-semibold">Class</th>
                <th className="text-left px-2 py-2 font-semibold">Mode</th>
                <th className="text-right px-2 py-2 font-semibold">Total</th>
                <th className="text-right px-2 py-2 font-semibold">Paid</th>
                <th className="text-right px-2 py-2 font-semibold">Pending</th>
                <th className="text-right px-3 py-2 font-semibold">Receipt</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {(data?.recent_transactions || []).length === 0 ? (
                <tr>
                  <td colSpan={9} className="px-3 py-6 text-center text-slate-500">
                    No bills recorded yet.
                  </td>
                </tr>
              ) : (
                data.recent_transactions.map((s) => (
                  <tr key={s.id} className="hover:bg-slate-50">
                    <td className="px-3 py-1.5 font-mono font-semibold text-slate-900">{s.bill_number}</td>
                    <td className="px-2 py-1.5 text-slate-600">
                      {new Date(s.bill_date).toLocaleDateString("en-GB")}
                    </td>
                    <td className="px-2 py-1.5 font-medium text-slate-900">
                      {s.student_name}{" "}
                      <span className="text-slate-400 font-mono">({s.admission_number})</span>
                    </td>
                    <td className="px-2 py-1.5 text-slate-600">
                      {[s.class_name, s.division_name].filter(Boolean).join(" ") || "—"}
                    </td>
                    <td className="px-2 py-1.5">{s.payment_mode}</td>
                    <td className="px-2 py-1.5 text-right font-mono">{formatINRCompact(s.total_amount)}</td>
                    <td className="px-2 py-1.5 text-right font-mono text-emerald-700">
                      {formatINRCompact(s.paid_amount)}
                    </td>
                    <td className="px-2 py-1.5 text-right font-mono text-amber-700">
                      {formatINRCompact(s.pending_amount)}
                    </td>
                    <td className="px-3 py-1.5 text-right">
                      <button
                        type="button"
                        onClick={() => setSelectedSale(s)}
                        className="px-2 py-0.5 border border-slate-300 bg-white hover:bg-slate-100 rounded-sm text-[11px] font-semibold"
                      >
                        Print
                      </button>
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </div>

      {selectedSale && (
        <ReceiptPrintModal sale={selectedSale} onClose={() => setSelectedSale(null)} />
      )}
    </div>
  );
}
