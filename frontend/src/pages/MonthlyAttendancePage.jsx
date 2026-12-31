import React, { useEffect, useState } from "react";
import { Download, MessageSquare, Search } from "lucide-react";
import { apiRequest, downloadReportFile, formatMinutes } from "../api/client";

export default function MonthlyAttendancePage({ userRole, onOpenWhatsApp }) {
  const [month, setMonth] = useState("2026-12");
  const [departments, setDepartments] = useState([]);
  const [department, setDepartment] = useState("");
  const [search, setSearch] = useState("");
  const [rows, setRows] = useState([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    apiRequest("/departments/").then((d) => setDepartments(d.results || d)).catch(() => {});
  }, []);

  useEffect(() => {
    let active = true;
    setLoading(true);
    const params = new URLSearchParams({ month });
    if (department) params.set("department", department);
    if (search.trim()) params.set("search", search.trim());
    apiRequest(`/attendance/monthly/?${params.toString()}`)
      .then((res) => {
        if (active) setRows(res.rows || []);
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [month, department, search]);

  const [y, m] = month.split("-").map(Number);
  const daysInMonth = y && m ? new Date(y, m, 0).getDate() : 31;
  const dayNumbers = Array.from({ length: daysInMonth }, (_, i) => i + 1);

  const exportMonthly = (fmt, register = false) => {
    const start = `${month}-01`;
    const end = `${month}-${String(daysInMonth).padStart(2, "0")}`;
    const params = register
      ? { format: "xlsx", report_type: "monthly_register", month }
      : { format: fmt, report_type: "monthly", start_date: start, end_date: end };
    if (department) params.department = department;
    downloadReportFile(params).catch((e) => alert(e.message));
  };

  return (
    <div className="space-y-4">
      <div className="bg-white rounded-xl border border-slate-200 p-4 flex flex-wrap items-center justify-between gap-3 shadow-sm">
        <div className="flex flex-wrap items-center gap-3">
          <input
            type="month"
            value={month}
            onChange={(e) => setMonth(e.target.value)}
            className="px-3 py-1.5 rounded-lg border border-slate-300 text-sm"
          />
          <select
            value={department}
            onChange={(e) => setDepartment(e.target.value)}
            className="px-3 py-1.5 rounded-lg border border-slate-300 text-sm"
          >
            <option value="">All Departments</option>
            {departments.map((d) => (
              <option key={d.id} value={d.id}>
                {d.name}
              </option>
            ))}
          </select>
          <div className="relative">
            <Search className="w-4 h-4 text-slate-400 absolute left-3 top-2.5" />
            <input
              type="text"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Search teacher..."
              className="pl-9 pr-3 py-1.5 rounded-lg border border-slate-300 text-sm"
            />
          </div>
        </div>

        <div className="flex items-center gap-2">
          <button
            onClick={() => exportMonthly("xlsx", true)}
            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-emerald-600 hover:bg-emerald-700 text-white text-xs font-semibold"
          >
            <Download className="w-3.5 h-3.5" /> Register Excel
          </button>
          <button
            onClick={() => exportMonthly("xlsx", false)}
            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg border border-slate-300 bg-white hover:bg-slate-50 text-xs font-semibold"
          >
            <Download className="w-3.5 h-3.5" /> Detailed Excel
          </button>
          <button
            onClick={() => exportMonthly("pdf", false)}
            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg border border-slate-300 bg-white hover:bg-slate-50 text-xs font-semibold"
          >
            <Download className="w-3.5 h-3.5" /> PDF
          </button>
          {userRole === "ADMIN" && onOpenWhatsApp && (
            <button
              type="button"
              onClick={onOpenWhatsApp}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-indigo-600 hover:bg-indigo-700 text-white text-xs font-semibold"
            >
              <MessageSquare className="w-3.5 h-3.5" /> WhatsApp Monthly Images
            </button>
          )}
        </div>
      </div>

      <div className="bg-white rounded-xl border border-slate-200 shadow-sm overflow-hidden">
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="bg-slate-50 text-slate-600 border-b border-slate-200">
              <tr>
                <th className="px-3 py-2.5 font-semibold sticky left-0 z-10 w-14 bg-slate-50">Code</th>
                <th className="px-3 py-2.5 font-semibold sticky left-14 z-10 bg-slate-50 min-w-[160px]">Name</th>
                <th className="px-3 py-2.5 font-semibold">Dept</th>
                <th className="px-2 py-2.5 font-semibold text-emerald-700">P</th>
                <th className="px-2 py-2.5 font-semibold text-amber-700">½P</th>
                <th className="px-2 py-2.5 font-semibold text-red-700">A</th>
                <th className="px-2 py-2.5 font-semibold text-orange-700">Late</th>
                <th className="px-2 py-2.5 font-semibold">Hrs</th>
                <th className="px-2 py-2.5 font-semibold text-blue-700">%</th>
                {dayNumbers.map((d) => (
                  <th key={d} className="px-1.5 py-2.5 text-center font-mono text-[10px]">
                    {d}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {loading ? (
                <tr>
                  <td colSpan={9 + dayNumbers.length} className="px-4 py-8 text-center text-slate-400">
                    Loading monthly matrix...
                  </td>
                </tr>
              ) : (
                rows.map((r) => (
                  <tr key={r.employee_id} className="hover:bg-slate-50">
                    <td className="px-3 py-2 font-mono sticky left-0 z-10 w-14 bg-white">{r.employee_code}</td>
                    <td className="px-3 py-2 font-medium sticky left-14 z-10 bg-white">{r.employee_name}</td>
                    <td className="px-3 py-2 text-slate-500">{r.department_name}</td>
                    <td className="px-2 py-2 font-bold text-emerald-700">{r.present}</td>
                    <td className="px-2 py-2 font-bold text-amber-700">{r.half_day}</td>
                    <td className="px-2 py-2 font-bold text-red-700">{r.absent}</td>
                    <td className="px-2 py-2 font-bold text-orange-700">{r.late_count}</td>
                    <td className="px-2 py-2 font-mono">{formatMinutes(r.work_minutes)}</td>
                    <td className="px-2 py-2 font-bold text-blue-700">{r.attendance_percentage}%</td>
                    {dayNumbers.map((d) => {
                      const code = r.days?.[d] || r.days?.[String(d)] || "";
                      const color =
                        code === "P" || code === "WOP"
                          ? "text-emerald-700 bg-emerald-50"
                          : code === "A"
                          ? "text-red-700 bg-red-50"
                          : code === "½P" || code === "½P(WO)"
                          ? "text-amber-700 bg-amber-50"
                          : code === "WO"
                          ? "text-slate-400"
                          : "text-slate-300";
                      return (
                        <td key={d} className={`px-1 py-2 text-center font-mono text-[10px] ${color}`}>
                          {code || "·"}
                        </td>
                      );
                    })}
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
