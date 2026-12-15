import React from "react";

const STATUS_STYLES = {
  P: { label: "Present", cls: "bg-emerald-50 text-emerald-700 border-emerald-200" },
  WOP: { label: "Present (WO)", cls: "bg-emerald-50 text-emerald-700 border-emerald-200" },
  A: { label: "Absent", cls: "bg-red-50 text-red-700 border-red-200" },
  "½P": { label: "Half Day", cls: "bg-amber-50 text-amber-700 border-amber-200" },
  "½P(WO)": { label: "Half Day (WO)", cls: "bg-amber-50 text-amber-700 border-amber-200" },
  WO: { label: "Weekly Off", cls: "bg-slate-100 text-slate-600 border-slate-200" },
  HO: { label: "Holiday", cls: "bg-sky-50 text-sky-700 border-sky-200" },
  L: { label: "On Leave", cls: "bg-indigo-50 text-indigo-700 border-indigo-200" },
};

export default function StatusBadge({ code, isLate = false }) {
  const info = STATUS_STYLES[code] || {
    label: code || "-",
    cls: "bg-slate-100 text-slate-700 border-slate-200",
  };

  return (
    <span className="inline-flex items-center gap-1.5 whitespace-nowrap">
      <span
        className={`inline-flex items-center px-2.5 py-0.5 rounded-full text-xs font-semibold border whitespace-nowrap ${info.cls}`}
      >
        {code} · {info.label}
      </span>
      {isLate && (
        <span className="inline-flex items-center px-2 py-0.5 rounded-full text-[11px] font-semibold bg-orange-50 text-orange-700 border border-orange-200">
          Late
        </span>
      )}
    </span>
  );
}
