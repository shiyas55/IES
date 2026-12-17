import React, { useEffect, useState } from "react";
import { Download, MessageSquare, Printer, X } from "lucide-react";
import { formatINRCompact, storeApi } from "../api/storeClient";

export default function ReceiptPrintModal({ sale, onClose }) {
  const [settings, setSettings] = useState(null);
  const [format, setFormat] = useState("80MM");
  const [waPhone, setWaPhone] = useState(sale?.whatsapp_number || sale?.parent_contact || "");
  const [waStatus, setWaStatus] = useState("");
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    storeApi
      .settings()
      .then((s) => {
        setSettings(s);
        if (s?.printer_type) setFormat(s.printer_type);
      })
      .catch(() => {});
  }, []);

  if (!sale) return null;

  const schoolName = settings?.school_name || "IRSHAD ENGLISH SCHOOL";
  const subtitle = settings?.school_subtitle || "MELATTUR";
  const storeTitle = settings?.store_title || "SCHOOL STORE";
  const footer = settings?.receipt_footer || "Thank You";
  const clsText = [sale.class_name, sale.division_name].filter(Boolean).join(" ") || "—";

  const widthClass =
    format === "58MM" ? "w-[220px]" : format === "80MM" ? "w-[300px]" : "w-full max-w-[680px]";

  const handleBrowserPrint = () => {
    const el = document.getElementById("ies-printable-receipt");
    if (!el) return;
    const win = window.open("", "_blank", "width=760,height=900");
    if (!win) {
      window.print();
      return;
    }
    const pageCss =
      format === "58MM"
        ? "@page { size: 58mm auto; margin: 2mm; } body { width: 54mm; font-size: 10px; }"
        : format === "80MM"
        ? "@page { size: 80mm auto; margin: 3mm; } body { width: 74mm; font-size: 11px; }"
        : "@page { size: A4; margin: 14mm; } body { width: 100%; font-size: 12px; }";

    win.document.write(`<!doctype html><html><head><title>${sale.bill_number}</title><style>
      ${pageCss}
      body { font-family: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace; color: #0f172a; margin: 0 auto; }
      table { width: 100%; border-collapse: collapse; margin: 8px 0; }
      th, td { border-bottom: 1px dashed #cbd5e1; padding: 3px 2px; text-align: left; }
      th.r, td.r { text-align: right; }
      .center { text-align: center; }
      .bold { font-weight: 700; }
      .sep { border-top: 1px dashed #64748b; margin: 6px 0; }
    </style></head><body>${el.innerHTML}<script>window.onload=function(){window.print();}</script></body></html>`);
    win.document.close();
  };

  const handleSendWhatsApp = async () => {
    setBusy(true);
    setWaStatus("");
    try {
      const res = await storeApi.sendSaleWhatsApp(sale.id, { phone: waPhone });
      setWaStatus(
        res.status === "SENT"
          ? `Sent via WhatsApp to ${res.recipient_phone}`
          : res.status === "QUEUED"
          ? `Queued for ${res.recipient_phone} (will send when local bridge is online)`
          : `Status: ${res.status} (${res.error_message || "Check WhatsApp number/consent"})`
      );
    } catch (err) {
      setWaStatus(err.message);
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="fixed inset-0 z-50 bg-slate-900/60 flex items-center justify-center p-4">
      <div className="bg-white border border-slate-300 rounded w-full max-w-3xl max-h-[92vh] flex flex-col">
        <div className="px-4 py-2.5 border-b border-slate-200 flex items-center justify-between bg-slate-50">
          <div className="flex items-center gap-3">
            <h3 className="text-sm font-bold text-slate-900">Receipt Preview — {sale.bill_number}</h3>
            <div className="flex items-center border border-slate-300 rounded overflow-hidden text-xs">
              {["58MM", "80MM", "A4"].map((f) => (
                <button
                  key={f}
                  type="button"
                  onClick={() => setFormat(f)}
                  className={`px-2.5 py-1 font-semibold ${
                    format === f ? "bg-slate-900 text-white" : "bg-white text-slate-700 hover:bg-slate-100"
                  }`}
                >
                  {f}
                </button>
              ))}
            </div>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="p-1 text-slate-500 hover:text-slate-900"
            aria-label="Close"
          >
            <X className="w-4 h-4" />
          </button>
        </div>

        <div className="flex-1 overflow-y-auto p-5 bg-slate-100 flex justify-center">
          <div
            id="ies-printable-receipt"
            className={`${widthClass} bg-white border border-slate-300 p-4 font-mono text-xs text-slate-900`}
          >
            <div className="center text-center mb-2">
              <img
                src={settings?.logo_url || "/icons/icon-192.png"}
                alt="School Logo"
                className="h-10 mx-auto mb-1 object-contain"
              />
              <div className="bold font-bold text-sm">{schoolName}</div>
              <div>{subtitle}</div>
              <div className="bold font-bold mt-0.5">{storeTitle}</div>
              {settings?.contact_number && <div className="text-[11px]">Ph: {settings.contact_number}</div>}
            </div>

            <div className="sep border-t border-dashed border-slate-400 my-2" />

            <div className="space-y-0.5 text-[11px]">
              <div>
                <span className="bold font-bold">Bill No:</span> {sale.bill_number}
              </div>
              <div>
                <span className="bold font-bold">Date:</span>{" "}
                {new Date(sale.bill_date).toLocaleDateString("en-GB")}
              </div>
              <div>
                <span className="bold font-bold">Student:</span> {sale.student_name}
              </div>
              <div>
                <span className="bold font-bold">Admission No:</span> {sale.admission_number}
              </div>
              <div>
                <span className="bold font-bold">Class:</span> {clsText}
              </div>
            </div>

            <div className="sep border-t border-dashed border-slate-400 my-2" />

            <table className="w-full text-[11px]">
              <thead>
                <tr className="border-b border-dashed border-slate-400">
                  <th className="py-1 text-left">Item</th>
                  <th className="r py-1 text-right">Qty</th>
                  <th className="r py-1 text-right">Rate</th>
                  <th className="r py-1 text-right">Amount</th>
                </tr>
              </thead>
              <tbody>
                {(sale.items || []).map((it) => (
                  <tr key={it.id} className="border-b border-dashed border-slate-200">
                    <td className="py-1 pr-1">
                      {it.product_name}
                      {it.variant_label ? ` (${it.variant_label})` : ""}
                    </td>
                    <td className="r py-1 text-right">{it.quantity}</td>
                    <td className="r py-1 text-right">{formatINRCompact(it.unit_rate)}</td>
                    <td className="r py-1 text-right">{formatINRCompact(it.line_total)}</td>
                  </tr>
                ))}
              </tbody>
            </table>

            <div className="space-y-0.5 text-[11px] mt-2">
              <div className="flex justify-between">
                <span>Subtotal:</span>
                <span>{formatINRCompact(sale.subtotal)}</span>
              </div>
              {Number(sale.discount_amount || 0) > 0 && (
                <div className="flex justify-between">
                  <span>Discount:</span>
                  <span>{formatINRCompact(sale.discount_amount)}</span>
                </div>
              )}
              <div className="flex justify-between bold font-bold text-xs border-t border-dashed border-slate-400 pt-1">
                <span>Total:</span>
                <span>{formatINRCompact(sale.total_amount)}</span>
              </div>
              <div className="flex justify-between">
                <span>Paid:</span>
                <span>{formatINRCompact(sale.paid_amount)}</span>
              </div>
              <div className="flex justify-between bold font-bold">
                <span>Balance:</span>
                <span>{formatINRCompact(sale.pending_amount)}</span>
              </div>
              <div className="flex justify-between">
                <span>Payment:</span>
                <span>{sale.payment_mode}</span>
              </div>
            </div>

            <div className="sep border-t border-dashed border-slate-400 my-2" />
            <div className="center text-center text-[11px]">{footer}</div>
          </div>
        </div>

        <div className="px-4 py-3 border-t border-slate-200 bg-white flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-2">
            <input
              type="text"
              value={waPhone}
              onChange={(e) => setWaPhone(e.target.value)}
              placeholder="Parent WhatsApp No"
              className="px-2.5 py-1.5 text-xs border border-slate-300 rounded w-44"
            />
            <button
              type="button"
              disabled={busy}
              onClick={handleSendWhatsApp}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 text-xs font-semibold bg-emerald-700 hover:bg-emerald-800 text-white rounded"
            >
              <MessageSquare className="w-3.5 h-3.5" />
              Send WhatsApp
            </button>
            {waStatus && <span className="text-xs text-slate-700">{waStatus}</span>}
          </div>

          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={() => storeApi.downloadReceiptPdf(sale.id, format)}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 text-xs font-semibold border border-slate-300 bg-white hover:bg-slate-50 text-slate-800 rounded"
            >
              <Download className="w-3.5 h-3.5" />
              Download {format} PDF
            </button>
            <button
              type="button"
              onClick={handleBrowserPrint}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 text-xs font-semibold bg-slate-900 hover:bg-slate-800 text-white rounded"
            >
              <Printer className="w-3.5 h-3.5" />
              Print Receipt
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}
