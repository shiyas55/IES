import React, { useEffect, useState } from "react";
import { Download, Edit3, Search, X } from "lucide-react";
import {
  apiRequest,
  downloadReportFile,
  formatClockTime,
  formatMinutes,
  loadOfflineCache,
  saveOfflineCache,
} from "../api/client";
import StatusBadge from "../components/StatusBadge";

export default function AttendanceTablePage({
  mode = "daily", // "daily" | "late" | "absentees" | "early"
  selectedDate,
  onDateChange,
  initialDepartment = "",
  userRole = "VIEWER",
  refreshKey = 0,
}) {
  const [records, setRecords] = useState([]);
  const [page, setPage] = useState(1);
  const [totalPages, setTotalPages] = useState(1);
  const [totalCount, setTotalCount] = useState(0);
  const [showingCached, setShowingCached] = useState(false);
  const [departments, setDepartments] = useState([]);
  const [department, setDepartment] = useState(initialDepartment);
  const [statusFilter, setStatusFilter] = useState("");
  const [search, setSearch] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  const [overrideTarget, setOverrideTarget] = useState(null);
  const [overrideStatus, setOverrideStatus] = useState("P");
  const [overrideReason, setOverrideReason] = useState("");
  const [savingOverride, setSavingOverride] = useState(false);

  useEffect(() => {
    setDepartment(initialDepartment);
    setPage(1);
  }, [initialDepartment]);

  useEffect(() => {
    setPage(1);
  }, [mode, selectedDate, department, statusFilter, search]);

  useEffect(() => {
    apiRequest("/departments/").then((d) => setDepartments(d.results || d)).catch(() => {});
  }, []);

  const loadData = () => {
    setLoading(true);
    setError("");
    setShowingCached(false);
    const params = new URLSearchParams();
    params.set("paginate", "1");
    params.set("page", String(page));
    params.set("page_size", "50");
    if (selectedDate) params.set("date", selectedDate);
    if (department) params.set("department", department);
    if (search.trim()) params.set("search", search.trim());

    if (mode === "absentees") {
      params.set("status", "A");
    } else if (mode === "late") {
      params.set("late_only", "true");
    } else if (mode === "early") {
      params.set("early_only", "true");
    } else if (statusFilter) {
      params.set("status", statusFilter);
    }

    const cacheKey = `att_${mode}_${selectedDate}_${department}_${statusFilter}_${page}`;
    apiRequest(`/attendance/?${params.toString()}`)
      .then((res) => {
        const list = res.results || res;
        setRecords(list);
        setTotalCount(res.count ?? list.length);
        setTotalPages(res.total_pages ?? 1);
        saveOfflineCache(cacheKey, res);
      })
      .catch((err) => {
        setError(err.message);
        const cached = loadOfflineCache(cacheKey);
        if (cached?.data) {
          const list = cached.data.results || cached.data;
          setRecords(list);
          setTotalCount(cached.data.count ?? list.length);
          setTotalPages(cached.data.total_pages ?? 1);
          setShowingCached(true);
        }
      })
      .finally(() => setLoading(false));
  };

  useEffect(() => {
    loadData();
  }, [mode, selectedDate, department, statusFilter, search, page, refreshKey]);

  const handleOverrideSubmit = async (e) => {
    e.preventDefault();
    if (!overrideTarget) return;
    setSavingOverride(true);
    try {
      await apiRequest(`/attendance/${overrideTarget.id}/override/`, {
        method: "POST",
        body: JSON.stringify({
          status_code: overrideStatus,
          override_reason: overrideReason,
        }),
      });
      setOverrideTarget(null);
      setOverrideReason("");
      loadData();
    } catch (err) {
      alert(err.message);
    } finally {
      setSavingOverride(false);
    }
  };

  const reportTypeMap = {
    daily: "daily",
    late: "late",
    absentees: "absent",
    early: "early",
  };

  const handleExport = (fmt) => {
    const params = {
      format: fmt,
      report_type: reportTypeMap[mode] || "daily",
    };
    if (selectedDate) params.date = selectedDate;
    if (department) params.department = department;
    if (statusFilter && mode === "daily") params.status = statusFilter;
    downloadReportFile(params).catch((e) => alert(e.message));
  };

  return (
    <div className="space-y-4">
      <div className="bg-white rounded-xl border border-slate-200 p-4 flex flex-wrap items-center justify-between gap-3 shadow-sm">
        <div className="flex flex-wrap items-center gap-3">
          <input
            type="date"
            value={selectedDate || ""}
            onChange={(e) => onDateChange(e.target.value)}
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

          {mode === "daily" && (
            <select
              value={statusFilter}
              onChange={(e) => setStatusFilter(e.target.value)}
              className="px-3 py-1.5 rounded-lg border border-slate-300 text-sm"
            >
              <option value="">All Statuses</option>
              <option value="P">Present (P)</option>
              <option value="A">Absent (A)</option>
              <option value="½P">Half Day (½P)</option>
              <option value="WO">Weekly Off (WO)</option>
              <option value="L">Leave (L)</option>
              <option value="HO">Holiday (HO)</option>
            </select>
          )}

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
            onClick={() => handleExport("xlsx")}
            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg border border-slate-300 bg-white hover:bg-slate-50 text-xs font-semibold text-slate-700"
          >
            <Download className="w-3.5 h-3.5" /> Excel
          </button>
          <button
            onClick={() => handleExport("pdf")}
            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg border border-slate-300 bg-white hover:bg-slate-50 text-xs font-semibold text-slate-700"
          >
            <Download className="w-3.5 h-3.5" /> PDF
          </button>
          <button
            onClick={() => handleExport("csv")}
            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg border border-slate-300 bg-white hover:bg-slate-50 text-xs font-semibold text-slate-700"
          >
            <Download className="w-3.5 h-3.5" /> CSV
          </button>
        </div>
      </div>

      {error && (
        <div className="p-4 rounded-xl bg-red-50 border border-red-200 text-xs text-red-700 font-medium">
          Database / Network Error: {error} {showingCached ? "(Displaying last-known cached records below)" : ""}
        </div>
      )}

      <div className="bg-white rounded-xl border border-slate-200 shadow-sm overflow-hidden">
        {/* Mobile Single-Viewport Card List */}
        <div className="md:hidden divide-y divide-slate-100">
          {loading && records.length === 0 ? (
            <div className="p-8 text-center text-xs text-slate-400">Loading records...</div>
          ) : records.length === 0 ? (
            <div className="p-8 text-center text-xs text-slate-400">
              No matching records for the selected filters.
            </div>
          ) : (
            records.map((rec) => (
              <div key={rec.id} className="p-3.5 space-y-2">
                <div className="flex items-start justify-between gap-2">
                  <div className="min-w-0">
                    <div className="text-sm font-semibold text-slate-900 truncate">{rec.employee_name}</div>
                    <div className="text-[11px] text-slate-500 time-text">
                      Code #{rec.employee_code} · {rec.department_name} · {rec.attendance_date}
                    </div>
                  </div>
                  <div className="flex items-center gap-1.5 shrink-0">
                    <StatusBadge code={rec.status_code} isLate={rec.is_late} />
                    {userRole === "ADMIN" && (
                      <button
                        onClick={() => {
                          setOverrideTarget(rec);
                          setOverrideStatus(rec.status_code);
                          setOverrideReason(rec.override_reason || "");
                        }}
                        className="p-1.5 rounded-md bg-slate-100 hover:bg-slate-200 text-slate-700"
                        aria-label="Options"
                      >
                        <Edit3 className="w-3.5 h-3.5" />
                      </button>
                    )}
                  </div>
                </div>
                <div className="flex flex-wrap items-center justify-between gap-2 text-xs text-slate-700 time-text">
                  <span>In: <b>{formatClockTime(rec.actual_in)}</b></span>
                  <span>
                    Out:{" "}
                    {rec.checkout_source === "AUTO" ? (
                      <b className="text-blue-700">{formatClockTime(rec.actual_out)} · AUTO</b>
                    ) : rec.is_system_entry_out || rec.missed_out_punch ? (
                      <b className="text-amber-700">Missed OUT</b>
                    ) : (
                      <b>{formatClockTime(rec.actual_out)}</b>
                    )}
                  </span>
                  <span className="text-slate-500">{formatMinutes(rec.work_duration_minutes)}</span>
                </div>
              </div>
            ))
          )}
        </div>

        <div className="hidden md:block overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead className="bg-slate-50 text-slate-600 text-xs uppercase tracking-wider border-b border-slate-200">
              <tr>
                <th className="px-4 py-3 font-semibold">Staff</th>
                <th className="px-4 py-3 font-semibold">Department</th>
                <th className="px-4 py-3 font-semibold">Date</th>
                <th className="px-4 py-3 font-semibold">In Time</th>
                <th className="px-4 py-3 font-semibold">Out Time</th>
                <th className="px-4 py-3 font-semibold">Work Time</th>
                <th className="px-4 py-3 font-semibold">Status</th>
                {userRole === "ADMIN" && <th className="px-4 py-3 font-semibold text-right">Edit</th>}
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100 text-[13px]">
              {loading ? (
                <tr>
                  <td colSpan={8} className="px-4 py-10 text-center text-slate-400">
                    Loading records...
                  </td>
                </tr>
              ) : records.length === 0 ? (
                <tr>
                  <td colSpan={8} className="px-4 py-10 text-center text-slate-400">
                    No matching records for the selected filters.
                  </td>
                </tr>
              ) : (
                records.map((rec) => (
                  <tr key={rec.id} className="hover:bg-slate-50/80 transition-colors">
                    <td className="px-4 py-3">
                      <div className="font-semibold text-slate-900">{rec.employee_name}</div>
                      <div className="text-[11px] text-slate-500 time-text">
                        Code #{rec.employee_code}
                      </div>
                    </td>
                    <td className="px-4 py-3 text-slate-600 whitespace-nowrap">
                      {rec.department_name}
                    </td>
                    <td className="px-4 py-3 text-slate-600 time-text whitespace-nowrap">
                      {rec.attendance_date}
                    </td>
                    <td className="px-4 py-3 font-medium text-slate-900 time-text whitespace-nowrap">
                      {formatClockTime(rec.actual_in)}
                    </td>
                    <td className="px-4 py-3 font-medium text-slate-900 time-text whitespace-nowrap">
                      {rec.checkout_source === "AUTO" ? (
                        <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-md bg-blue-50 text-blue-800 border border-blue-200 text-xs font-semibold">
                          {formatClockTime(rec.actual_out)} · AUTO
                        </span>
                      ) : rec.is_system_entry_out || rec.missed_out_punch ? (
                        <span className="inline-flex items-center px-2 py-0.5 rounded-md bg-amber-50 text-amber-700 border border-amber-200 text-xs font-semibold">
                          Missed OUT
                        </span>
                      ) : (
                        formatClockTime(rec.actual_out)
                      )}
                    </td>
                    <td className="px-4 py-3 font-medium text-slate-700 time-text whitespace-nowrap">
                      {formatMinutes(rec.work_duration_minutes)}
                    </td>
                    <td className="px-4 py-3">
                      <div className="flex flex-wrap items-center gap-1.5">
                        <StatusBadge code={rec.status_code} isLate={rec.is_late} />
                        {rec.school_late_minutes > 0 && (
                          <span className="text-[11px] font-medium text-orange-700 time-text">
                            +{rec.school_late_minutes}m late
                          </span>
                        )}
                        {rec.is_early_departure && rec.school_early_minutes > 0 && (
                          <span className="text-[11px] font-medium text-slate-500 time-text">
                            -{rec.school_early_minutes}m early
                          </span>
                        )}
                      </div>
                      {rec.is_admin_overridden && (
                        <div className="text-[11px] text-blue-600 mt-0.5">
                          Override: {rec.override_reason}
                        </div>
                      )}
                    </td>
                    {userRole === "ADMIN" && (
                      <td className="px-4 py-3 text-right">
                        <button
                          onClick={() => {
                            setOverrideTarget(rec);
                            setOverrideStatus(rec.status_code);
                            setOverrideReason(rec.override_reason || "");
                          }}
                          className="inline-flex items-center gap-1 px-2.5 py-1 rounded-md bg-slate-100 hover:bg-slate-200 text-slate-700 text-xs font-semibold"
                        >
                          <Edit3 className="w-3 h-3" /> Edit
                        </button>
                      </td>
                    )}
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
        {totalPages > 1 && (
          <div className="px-4 py-3 border-t border-slate-200 bg-slate-50 flex items-center justify-between text-xs text-slate-600">
            <span>
              Page <b>{page}</b> of <b>{totalPages}</b> ({totalCount} records)
            </span>
            <div className="flex gap-2">
              <button
                disabled={page <= 1}
                onClick={() => setPage((p) => Math.max(1, p - 1))}
                className="px-3 py-1 rounded border border-slate-300 bg-white disabled:opacity-50"
              >
                Previous
              </button>
              <button
                disabled={page >= totalPages}
                onClick={() => setPage((p) => Math.min(totalPages, p + 1))}
                className="px-3 py-1 rounded border border-slate-300 bg-white disabled:opacity-50"
              >
                Next
              </button>
            </div>
          </div>
        )}
      </div>

      {/* Admin Override Modal */}
      {overrideTarget && (
        <div className="fixed inset-0 bg-slate-900/50 z-50 flex items-center justify-center p-4">
          <form
            onSubmit={handleOverrideSubmit}
            className="bg-white rounded-xl max-w-md w-full p-6 space-y-4 shadow-xl"
          >
            <div className="flex items-center justify-between">
              <h4 className="text-sm font-bold text-slate-900">
                Administrator Status Override
              </h4>
              <button
                type="button"
                onClick={() => setOverrideTarget(null)}
                className="text-slate-400 hover:text-slate-700"
              >
                <X className="w-4 h-4" />
              </button>
            </div>
            <p className="text-xs text-slate-600">
              {overrideTarget.employee_name} ({overrideTarget.employee_code}) on{" "}
              <b>{overrideTarget.attendance_date}</b>
            </p>
            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">
                Approved Status
              </label>
              <select
                value={overrideStatus}
                onChange={(e) => setOverrideStatus(e.target.value)}
                className="w-full px-3 py-2 rounded-lg border border-slate-300 text-sm"
              >
                <option value="P">Present (P)</option>
                <option value="A">Absent (A)</option>
                <option value="½P">Half Day (½P)</option>
                <option value="L">On Leave (L)</option>
                <option value="HO">Holiday (HO)</option>
                <option value="WO">Weekly Off (WO)</option>
              </select>
            </div>
            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">
                Reason (Audit Logged)
              </label>
              <input
                type="text"
                required
                value={overrideReason}
                onChange={(e) => setOverrideReason(e.target.value)}
                placeholder="e.g. Official school duty / approved leave"
                className="w-full px-3 py-2 rounded-lg border border-slate-300 text-sm"
              />
            </div>
            <div className="flex justify-end gap-2 pt-2">
              <button
                type="button"
                onClick={() => setOverrideTarget(null)}
                className="px-4 py-2 rounded-lg border border-slate-300 text-xs font-semibold"
              >
                Cancel
              </button>
              <button
                type="submit"
                disabled={savingOverride}
                className="px-4 py-2 rounded-lg bg-blue-600 text-white text-xs font-semibold"
              >
                {savingOverride ? "Saving..." : "Save Override"}
              </button>
            </div>
          </form>
        </div>
      )}
    </div>
  );
}
