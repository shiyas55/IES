import React, { useEffect, useState } from "react";
import { MessageSquare, Printer, RotateCcw, Wallet, X } from "lucide-react";
import { formatINRCompact, storeApi, studentsApi } from "../../api/storeClient";
import ReceiptPrintModal from "../../components/ReceiptPrintModal";

export function SalesHistoryPage({ userRole, isSuperAdmin = false }) {
  const isAdmin = Boolean(isSuperAdmin);
  const [sales, setSales] = useState([]);
  const [q, setQ] = useState("");
  const [pstatus, setPstatus] = useState("");
  const [startDate, setStartDate] = useState("");
  const [endDate, setEndDate] = useState("");
  const [printSale, setPrintSale] = useState(null);

  const load = () => {
    storeApi
      .sales({ q, payment_status: pstatus, start_date: startDate, end_date: endDate })
      .then(setSales)
      .catch(() => {});
  };

  useEffect(() => {
    load();
  }, [q, pstatus, startDate, endDate]);

  const handleCancel = async (sale) => {
    const reason = window.prompt(`Enter cancellation reason for bill ${sale.bill_number}:`);
    if (!reason) return;
    try {
      await storeApi.cancelSale(sale.id, reason);
      load();
    } catch (err) {
      alert(err.message);
    }
  };

  return (
    <div className="space-y-3">
      <div className="bg-white border border-slate-200 rounded-sm p-3 flex flex-wrap items-center gap-2 text-xs">
        <input
          type="text"
          value={q}
          onChange={(e) => setQ(e.target.value)}
          placeholder="Search bill no, student, adm no..."
          className="px-2.5 py-1.5 border border-slate-300 rounded-sm w-56"
        />
        <select
          value={pstatus}
          onChange={(e) => setPstatus(e.target.value)}
          className="px-2.5 py-1.5 border border-slate-300 rounded-sm bg-white"
        >
          <option value="">All Payment Status</option>
          <option value="PAID">Paid</option>
          <option value="PARTIAL">Partial</option>
          <option value="UNPAID">Unpaid</option>
          <option value="CANCELLED">Cancelled</option>
        </select>
        <input
          type="date"
          value={startDate}
          onChange={(e) => setStartDate(e.target.value)}
          className="px-2 py-1.5 border border-slate-300 rounded-sm"
        />
        <input
          type="date"
          value={endDate}
          onChange={(e) => setEndDate(e.target.value)}
          className="px-2 py-1.5 border border-slate-300 rounded-sm"
        />
      </div>

      <div className="bg-white border border-slate-200 rounded-sm overflow-x-auto">
        <table className="w-full text-xs border-collapse">
          <thead className="bg-slate-100 border-b border-slate-200">
            <tr>
              <th className="text-left px-3 py-2">Bill No</th>
              <th className="text-left px-2 py-2">Date</th>
              <th className="text-left px-2 py-2">Student</th>
              <th className="text-left px-2 py-2">Class</th>
              <th className="text-left px-2 py-2">Mode</th>
              <th className="text-left px-2 py-2">Status</th>
              <th className="text-right px-2 py-2">Total</th>
              <th className="text-right px-2 py-2">Paid</th>
              <th className="text-right px-2 py-2">Pending</th>
              <th className="text-right px-3 py-2">Actions</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {sales.map((s) => (
              <tr key={s.id} className="hover:bg-slate-50">
                <td className="px-3 py-1.5 font-mono font-semibold">{s.bill_number}</td>
                <td className="px-2 py-1.5">{new Date(s.bill_date).toLocaleDateString("en-GB")}</td>
                <td className="px-2 py-1.5">
                  <span className="font-medium">{s.student_name}</span>{" "}
                  <span className="text-slate-400 font-mono">({s.admission_number})</span>
                </td>
                <td className="px-2 py-1.5">{[s.class_name, s.division_name].filter(Boolean).join(" ") || "—"}</td>
                <td className="px-2 py-1.5">{s.payment_mode}</td>
                <td className="px-2 py-1.5 font-semibold">{s.payment_status}</td>
                <td className="px-2 py-1.5 text-right font-mono">{formatINRCompact(s.total_amount)}</td>
                <td className="px-2 py-1.5 text-right font-mono text-emerald-700">{formatINRCompact(s.paid_amount)}</td>
                <td className="px-2 py-1.5 text-right font-mono text-amber-700">{formatINRCompact(s.pending_amount)}</td>
                <td className="px-3 py-1.5 text-right space-x-1 whitespace-nowrap">
                  <button
                    type="button"
                    onClick={() => setPrintSale(s)}
                    className="inline-flex items-center gap-1 px-2 py-0.5 border border-slate-300 bg-white hover:bg-slate-100 rounded-sm"
                  >
                    <Printer className="w-3 h-3" />
                    Print
                  </button>
                  {isAdmin && s.status !== "CANCELLED" && (
                    <button
                      type="button"
                      onClick={() => handleCancel(s)}
                      className="px-2 py-0.5 border border-red-300 text-red-700 hover:bg-red-50 rounded-sm"
                    >
                      Cancel
                    </button>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      {printSale && <ReceiptPrintModal sale={printSale} onClose={() => setPrintSale(null)} />}
    </div>
  );
}

export function PendingPaymentsPage({ userRole }) {
  const canCollect = ["ADMIN", "STOREKEEPER", "ACCOUNTANT"].includes(userRole);
  const [rows, setRows] = useState([]);
  const [classes, setClasses] = useState([]);
  const [q, setQ] = useState("");
  const [classId, setClassId] = useState("");
  const [collectSale, setCollectSale] = useState(null);
  const [collectForm, setCollectForm] = useState({
    amount: "",
    payment_method: "CASH",
    transaction_reference: "",
    send_whatsapp: true,
  });
  const [msg, setMsg] = useState("");

  const load = () => {
    storeApi.pendingPayments({ q, class_id: classId }).then(setRows).catch(() => {});
  };

  useEffect(() => {
    studentsApi.classes().then(setClasses).catch(() => {});
  }, []);

  useEffect(() => {
    load();
  }, [q, classId]);

  const handleCollect = async (e) => {
    e.preventDefault();
    try {
      await storeApi.collectPendingPayment({
        sale_id: collectSale.id,
        ...collectForm,
      });
      setMsg(`Collected ${formatINRCompact(collectForm.amount)} for ${collectSale.bill_number}.`);
      setCollectSale(null);
      load();
    } catch (err) {
      alert(err.message);
    }
  };

  const handleReminder = async (sale) => {
    try {
      const res = await storeApi.sendSaleWhatsApp(sale.id, {
        is_reminder: true,
        phone: sale.whatsapp_number || sale.parent_contact || "",
      });
      setMsg(`Reminder for ${sale.bill_number}: ${res.status} (${res.recipient_phone || res.error_message})`);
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

      <div className="bg-white border border-slate-200 rounded-sm p-3 flex flex-wrap gap-2 text-xs">
        <input
          type="text"
          value={q}
          onChange={(e) => setQ(e.target.value)}
          placeholder="Search student, adm no, bill no..."
          className="px-2.5 py-1.5 border border-slate-300 rounded-sm w-60"
        />
        <select
          value={classId}
          onChange={(e) => setClassId(e.target.value)}
          className="px-2.5 py-1.5 border border-slate-300 rounded-sm bg-white"
        >
          <option value="">All Classes</option>
          {classes.map((c) => (
            <option key={c.id} value={c.id}>
              {c.name}
            </option>
          ))}
        </select>
      </div>

      <div className="bg-white border border-slate-200 rounded-sm overflow-x-auto">
        <table className="w-full text-xs border-collapse">
          <thead className="bg-slate-100 border-b border-slate-200">
            <tr>
              <th className="text-left px-3 py-2">Student</th>
              <th className="text-left px-2 py-2">Adm No</th>
              <th className="text-left px-2 py-2">Class</th>
              <th className="text-left px-2 py-2">Bill No</th>
              <th className="text-left px-2 py-2">Bill Date</th>
              <th className="text-left px-2 py-2">Parent Contact</th>
              <th className="text-right px-2 py-2">Total</th>
              <th className="text-right px-2 py-2">Paid</th>
              <th className="text-right px-2 py-2">Pending</th>
              <th className="text-right px-3 py-2">Actions</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {rows.length === 0 ? (
              <tr>
                <td colSpan={10} className="px-3 py-6 text-center text-slate-500">
                  No pending store balances.
                </td>
              </tr>
            ) : (
              rows.map((s) => (
                <tr key={s.id} className="hover:bg-slate-50">
                  <td className="px-3 py-1.5 font-semibold">{s.student_name}</td>
                  <td className="px-2 py-1.5 font-mono">{s.admission_number}</td>
                  <td className="px-2 py-1.5">{[s.class_name, s.division_name].filter(Boolean).join(" ") || "—"}</td>
                  <td className="px-2 py-1.5 font-mono">{s.bill_number}</td>
                  <td className="px-2 py-1.5">{new Date(s.bill_date).toLocaleDateString("en-GB")}</td>
                  <td className="px-2 py-1.5">{s.parent_contact || s.whatsapp_number || "—"}</td>
                  <td className="px-2 py-1.5 text-right font-mono">{formatINRCompact(s.total_amount)}</td>
                  <td className="px-2 py-1.5 text-right font-mono">{formatINRCompact(s.paid_amount)}</td>
                  <td className="px-2 py-1.5 text-right font-mono font-bold text-amber-700">
                    {formatINRCompact(s.pending_amount)}
                  </td>
                  <td className="px-3 py-1.5 text-right space-x-1 whitespace-nowrap">
                    {canCollect && (
                      <button
                        type="button"
                        onClick={() => {
                          setCollectSale(s);
                          setCollectForm({
                            amount: s.pending_amount,
                            payment_method: "CASH",
                            transaction_reference: "",
                            send_whatsapp: true,
                          });
                        }}
                        className="inline-flex items-center gap-1 px-2 py-0.5 bg-slate-900 text-white rounded-sm font-semibold"
                      >
                        <Wallet className="w-3 h-3" />
                        Collect Payment
                      </button>
                    )}
                    <button
                      type="button"
                      onClick={() => handleReminder(s)}
                      className="inline-flex items-center gap-1 px-2 py-0.5 border border-emerald-600 text-emerald-700 hover:bg-emerald-50 rounded-sm font-semibold"
                    >
                      <MessageSquare className="w-3 h-3" />
                      Send Reminder
                    </button>
                  </td>
                </tr>
              ))
            )}
          </tbody>
        </table>
      </div>

      {collectSale && (
        <div className="fixed inset-0 z-50 bg-slate-900/50 flex items-center justify-center p-4">
          <form onSubmit={handleCollect} className="bg-white border border-slate-300 rounded-sm w-full max-w-md p-4 space-y-3 text-xs">
            <div className="flex justify-between items-center border-b border-slate-200 pb-2">
              <h3 className="text-sm font-bold">Collect Payment — {collectSale.bill_number}</h3>
              <button type="button" onClick={() => setCollectSale(null)}>
                <X className="w-4 h-4" />
              </button>
            </div>
            <div className="bg-slate-50 p-2 border border-slate-200 rounded-sm">
              <div>Student: <strong>{collectSale.student_name}</strong></div>
              <div>Pending Balance: <strong className="text-amber-700 font-mono">{formatINRCompact(collectSale.pending_amount)}</strong></div>
            </div>
            <div>
              <label className="block font-semibold mb-0.5">Amount Received (₹) *</label>
              <input
                type="number"
                step="0.01"
                min="1"
                max={collectSale.pending_amount}
                required
                value={collectForm.amount}
                onChange={(e) => setCollectForm({ ...collectForm, amount: e.target.value })}
                className="w-full px-2.5 py-1.5 border border-slate-300 rounded-sm font-mono"
              />
            </div>
            <div>
              <label className="block font-semibold mb-0.5">Payment Method</label>
              <select
                value={collectForm.payment_method}
                onChange={(e) => setCollectForm({ ...collectForm, payment_method: e.target.value })}
                className="w-full px-2.5 py-1.5 border border-slate-300 rounded-sm bg-white"
              >
                <option value="CASH">Cash</option>
                <option value="GPAY">GPay / UPI</option>
              </select>
            </div>
            {collectForm.payment_method === "GPAY" && (
              <div>
                <label className="block font-semibold mb-0.5">UPI Reference (Optional)</label>
                <input
                  value={collectForm.transaction_reference}
                  onChange={(e) => setCollectForm({ ...collectForm, transaction_reference: e.target.value })}
                  className="w-full px-2.5 py-1.5 border border-slate-300 rounded-sm"
                />
              </div>
            )}
            <label className="inline-flex items-center gap-1.5">
              <input
                type="checkbox"
                checked={collectForm.send_whatsapp}
                onChange={(e) => setCollectForm({ ...collectForm, send_whatsapp: e.target.checked })}
              />
              Send WhatsApp payment confirmation
            </label>
            <div className="flex justify-end gap-2 pt-2 border-t border-slate-200">
              <button type="button" onClick={() => setCollectSale(null)} className="px-3 py-1.5 border border-slate-300 rounded-sm">
                Cancel
              </button>
              <button type="submit" className="px-4 py-1.5 bg-slate-900 text-white font-semibold rounded-sm">
                Confirm Payment
              </button>
            </div>
          </form>
        </div>
      )}
    </div>
  );
}

export function SalesReturnsPage({ userRole, isSuperAdmin = false }) {
  const isAdmin = Boolean(isSuperAdmin);
  const [returns, setReturns] = useState([]);
  const [products, setProducts] = useState([]);
  const [billSearch, setBillSearch] = useState("");
  const [foundSale, setFoundSale] = useState(null);
  const [returnType, setReturnType] = useState("EXCHANGE");
  const [reason, setReason] = useState("");
  const [settlementMethod, setSettlementMethod] = useState("CASH");
  const [lineDrafts, setLineDrafts] = useState({});
  const [msg, setMsg] = useState("");

  const loadAll = async () => {
    const [rets, prods] = await Promise.all([storeApi.returns(), storeApi.products({ active_only: "true" })]);
    setReturns(rets || []);
    setProducts(prods || []);
  };

  useEffect(() => {
    loadAll();
  }, []);

  const searchBill = async (e) => {
    e.preventDefault();
    const res = await storeApi.sales({ q: billSearch.trim() });
    if (res?.length) {
      setFoundSale(res[0]);
      setLineDrafts({});
    } else {
      alert("No bill found matching that number or student.");
    }
  };

  const handleSubmitReturn = async (e) => {
    e.preventDefault();
    const items = Object.entries(lineDrafts)
      .filter(([, v]) => Number(v.returned_quantity || 0) > 0)
      .map(([sale_item_id, v]) => ({
        sale_item_id,
        returned_quantity: Number(v.returned_quantity),
        is_sellable: v.is_sellable !== false,
        replacement_product_id: v.replacement_product_id || null,
        replacement_variant_id: v.replacement_variant_id || null,
        replacement_quantity: Number(v.replacement_quantity || 0),
      }));

    if (items.length === 0) {
      alert("Select at least one item quantity to return or exchange.");
      return;
    }

    try {
      const res = await storeApi.createReturn({
        sale_id: foundSale.id,
        return_type: returnType,
        reason,
        settlement_method: settlementMethod,
        items,
      });
      setMsg(`Processed ${res.return_number} (Net Diff: ${formatINRCompact(res.net_difference)})`);
      setFoundSale(null);
      setReason("");
      setLineDrafts({});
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

      {isAdmin && (
        <div className="bg-white border border-slate-200 rounded-sm p-3 space-y-3 text-xs">
          <form onSubmit={searchBill} className="flex flex-wrap items-center gap-2">
            <input
              type="text"
              value={billSearch}
              onChange={(e) => setBillSearch(e.target.value)}
              placeholder="Enter Bill No (e.g. IES-2026-000001) to Return / Exchange..."
              className="px-2.5 py-1.5 border border-slate-300 rounded-sm w-80"
            />
            <button type="submit" className="px-3 py-1.5 bg-slate-900 text-white font-semibold rounded-sm">
              Load Bill
            </button>
          </form>

          {foundSale && (
            <form onSubmit={handleSubmitReturn} className="border-t border-slate-200 pt-3 space-y-3">
              <div className="flex flex-wrap gap-4 bg-slate-50 p-2 border border-slate-200 rounded-sm">
                <span>Bill: <strong>{foundSale.bill_number}</strong></span>
                <span>Student: <strong>{foundSale.student_name}</strong></span>
                <select
                  value={returnType}
                  onChange={(e) => setReturnType(e.target.value)}
                  className="px-2 py-0.5 border border-slate-300 rounded-sm bg-white"
                >
                  <option value="EXCHANGE">Size / Product Exchange</option>
                  <option value="RETURN">Product Return / Refund</option>
                </select>
                <select
                  value={settlementMethod}
                  onChange={(e) => setSettlementMethod(e.target.value)}
                  className="px-2 py-0.5 border border-slate-300 rounded-sm bg-white"
                >
                  <option value="CASH">Settle via Cash</option>
                  <option value="GPAY">Settle via GPay</option>
                </select>
              </div>

              <table className="w-full text-xs border border-slate-200">
                <thead className="bg-slate-100">
                  <tr>
                    <th className="p-1.5 text-left">Sold Item</th>
                    <th className="p-1.5 text-right">Returnable Qty</th>
                    <th className="p-1.5 text-right">Return Qty</th>
                    <th className="p-1.5 text-center">Sellable?</th>
                    {returnType === "EXCHANGE" && <th className="p-1.5 text-left">Replacement Item / Size</th>}
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {(foundSale.items || []).map((it) => {
                    const rem = it.quantity - (it.returned_quantity || 0);
                    const draft = lineDrafts[it.id] || {};
                    const repProd = products.find((p) => p.id === (draft.replacement_product_id || it.product));
                    return (
                      <tr key={it.id}>
                        <td className="p-1.5">
                          {it.product_name} {it.variant_label ? `(${it.variant_label})` : ""}
                        </td>
                        <td className="p-1.5 text-right font-mono">{rem}</td>
                        <td className="p-1.5 text-right">
                          <input
                            type="number"
                            min={0}
                            max={rem}
                            value={draft.returned_quantity || 0}
                            onChange={(e) =>
                              setLineDrafts({
                                ...lineDrafts,
                                [it.id]: {
                                  ...draft,
                                  returned_quantity: Number(e.target.value || 0),
                                  replacement_product_id: draft.replacement_product_id || it.product,
                                  replacement_quantity: Number(e.target.value || 0),
                                },
                              })
                            }
                            className="w-16 px-1.5 py-0.5 border border-slate-300 rounded-sm text-right"
                          />
                        </td>
                        <td className="p-1.5 text-center">
                          <input
                            type="checkbox"
                            checked={draft.is_sellable !== false}
                            onChange={(e) =>
                              setLineDrafts({
                                ...lineDrafts,
                                [it.id]: { ...draft, is_sellable: e.target.checked },
                              })
                            }
                          />
                        </td>
                        {returnType === "EXCHANGE" && (
                          <td className="p-1.5 space-x-1">
                            <select
                              value={draft.replacement_product_id || it.product}
                              onChange={(e) =>
                                setLineDrafts({
                                  ...lineDrafts,
                                  [it.id]: { ...draft, replacement_product_id: e.target.value, replacement_variant_id: "" },
                                })
                              }
                              className="px-1.5 py-0.5 border border-slate-300 rounded-sm bg-white"
                            >
                              {products.map((p) => (
                                <option key={p.id} value={p.id}>
                                  {p.name}
                                </option>
                              ))}
                            </select>
                            {repProd?.has_variants && (
                              <select
                                value={draft.replacement_variant_id || ""}
                                onChange={(e) =>
                                  setLineDrafts({
                                    ...lineDrafts,
                                    [it.id]: { ...draft, replacement_variant_id: e.target.value },
                                  })
                                }
                                className="px-1.5 py-0.5 border border-slate-300 rounded-sm bg-white"
                              >
                                <option value="">Select Size</option>
                                {(repProd.variants || []).map((v) => (
                                  <option key={v.id} value={v.id}>
                                    Size {v.size_label} (Stk: {v.available_stock})
                                  </option>
                                ))}
                              </select>
                            )}
                          </td>
                        )}
                      </tr>
                    );
                  })}
                </tbody>
              </table>

              <div className="flex flex-wrap gap-2 items-center justify-between">
                <input
                  required
                  value={reason}
                  onChange={(e) => setReason(e.target.value)}
                  placeholder="Required: Return / exchange reason (e.g. Size 28 exchanged for 30)"
                  className="flex-1 min-w-[260px] px-2.5 py-1.5 border border-slate-300 rounded-sm"
                />
                <button type="submit" className="inline-flex items-center gap-1 px-4 py-1.5 bg-slate-900 text-white font-semibold rounded-sm">
                  <RotateCcw className="w-3.5 h-3.5" />
                  Process {returnType}
                </button>
              </div>
            </form>
          )}
        </div>
      )}

      <div className="bg-white border border-slate-200 rounded-sm overflow-x-auto">
        <div className="px-3 py-2 border-b border-slate-200 text-xs font-bold uppercase text-slate-700">
          Return & Exchange History
        </div>
        <table className="w-full text-xs border-collapse">
          <thead className="bg-slate-50 border-b border-slate-200">
            <tr>
              <th className="text-left px-3 py-2">Return No</th>
              <th className="text-left px-2 py-2">Date</th>
              <th className="text-left px-2 py-2">Bill No</th>
              <th className="text-left px-2 py-2">Student</th>
              <th className="text-left px-2 py-2">Type</th>
              <th className="text-right px-2 py-2">Returned</th>
              <th className="text-right px-2 py-2">Replacement</th>
              <th className="text-right px-2 py-2">Net Diff</th>
              <th className="text-left px-3 py-2">Reason</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {returns.map((r) => (
              <tr key={r.id}>
                <td className="px-3 py-1.5 font-mono font-semibold">{r.return_number}</td>
                <td className="px-2 py-1.5">{new Date(r.created_at).toLocaleDateString("en-GB")}</td>
                <td className="px-2 py-1.5 font-mono">{r.bill_number}</td>
                <td className="px-2 py-1.5">{r.student_name}</td>
                <td className="px-2 py-1.5">{r.return_type}</td>
                <td className="px-2 py-1.5 text-right font-mono">{formatINRCompact(r.return_total)}</td>
                <td className="px-2 py-1.5 text-right font-mono">{formatINRCompact(r.replacement_total)}</td>
                <td className="px-2 py-1.5 text-right font-mono font-semibold">{formatINRCompact(r.net_difference)}</td>
                <td className="px-3 py-1.5 text-slate-600">{r.reason}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
