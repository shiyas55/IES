import React, { useEffect, useState } from "react";
import { Pencil, Phone, Search, UserCheck, X } from "lucide-react";
import {
  apiRequest,
  formatClockTime,
  formatMinutes,
  loadOfflineCache,
  saveOfflineCache,
} from "../api/client";
import StatusBadge from "../components/StatusBadge";

export default function TeachersPage({ userRole }) {
  const [employees, setEmployees] = useState(() => loadOfflineCache("employees_all")?.data || []);
  const [departments, setDepartments] = useState(() => loadOfflineCache("departments_all")?.data || []);
  const [departmentFilter, setDepartmentFilter] = useState("");
  const [search, setSearch] = useState("");
  const [loading, setLoading] = useState(true);
  const [selectedEmp, setSelectedEmp] = useState(null);
  const [history, setHistory] = useState(null);
  const [historyLoading, setHistoryLoading] = useState(false);
  const [editingPhoneId, setEditingPhoneId] = useState(null);
  const [phoneDraft, setPhoneDraft] = useState("");
  const [savingPhone, setSavingPhone] = useState(false);

  useEffect(() => {
    apiRequest("/departments/")
      .then((d) => {
        const list = d.results || d;
        setDepartments(list);
        saveOfflineCache("departments_all", list);
      })
      .catch(() => {});
  }, []);

  useEffect(() => {
    let active = true;
    setLoading(true);
    const params = new URLSearchParams();
    if (departmentFilter) params.set("department", departmentFilter);
    if (search.trim()) params.set("search", search.trim());
    apiRequest(`/employees/?${params.toString()}`)
      .then((res) => {
        if (!active) return;
        const list = res.results || res;
        setEmployees(list);
        if (!departmentFilter && !search.trim()) {
          saveOfflineCache("employees_all", list);
        }
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [departmentFilter, search]);

  const openHistory = async (emp) => {
    setSelectedEmp(emp);
    setHistoryLoading(true);
    try {
      const data = await apiRequest(`/employees/${emp.id}/attendance/`);
      setHistory(data);
    } finally {
      setHistoryLoading(false);
    }
  };

  const saveTeacherPhone = async (emp) => {
    setSavingPhone(true);
    try {
      const updated = await apiRequest(`/employees/${emp.id}/`, {
        method: "PATCH",
        body: JSON.stringify({ phone_number: phoneDraft.trim() }),
      });
      setEmployees((prev) => prev.map((e) => (e.id === emp.id ? { ...e, phone_number: updated.phone_number } : e)));
      setEditingPhoneId(null);
    } catch (err) {
      alert(err.message);
    } finally {
      setSavingPhone(false);
    }
  };

  return (
    <div className="space-y-4">
      <div className="bg-white rounded-xl border border-slate-200 p-4 flex flex-wrap items-center justify-between gap-3 shadow-sm">
        <div className="flex flex-wrap items-center gap-3">
          <div className="relative">
            <Search className="w-4 h-4 text-slate-400 absolute left-3 top-2.5" />
            <input
              type="text"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Search teacher or code..."
              className="pl-9 pr-3 py-1.5 rounded-lg border border-slate-300 text-sm focus:outline-none focus:ring-2 focus:ring-blue-500"
            />
          </div>
          <select
            value={departmentFilter}
            onChange={(e) => setDepartmentFilter(e.target.value)}
            className="px-3 py-1.5 rounded-lg border border-slate-300 text-sm"
          >
            <option value="">All Departments</option>
            {departments.map((d) => (
              <option key={d.id} value={d.id}>
                {d.name}
              </option>
            ))}
          </select>
        </div>
        <div className="text-xs font-semibold text-slate-500">
          Showing {employees.length} active staff
        </div>
      </div>

      <div className="bg-white rounded-xl border border-slate-200 shadow-sm overflow-hidden">
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="bg-slate-50 text-slate-600 border-b border-slate-200">
              <tr>
                <th className="px-4 py-3 font-semibold">Emp Code</th>
                <th className="px-4 py-3 font-semibold">Device ID</th>
                <th className="px-4 py-3 font-semibold">Full Name</th>
                <th className="px-4 py-3 font-semibold">Department</th>
                <th className="px-4 py-3 font-semibold">Phone</th>
                <th className="px-4 py-3 font-semibold">Status</th>
                <th className="px-4 py-3 font-semibold text-right">History</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {loading ? (
                <tr>
                  <td colSpan={7} className="px-4 py-8 text-center text-slate-400">
                    Loading staff directory...
                  </td>
                </tr>
              ) : employees.length === 0 ? (
                <tr>
                  <td colSpan={7} className="px-4 py-8 text-center text-slate-400">
                    No matching staff found.
                  </td>
                </tr>
              ) : (
                employees.map((emp) => (
                  <tr key={emp.id} className="hover:bg-slate-50">
                    <td className="px-4 py-2.5 font-mono font-semibold text-slate-700">
                      {emp.employee_code}
                    </td>
                    <td className="px-4 py-2.5 font-mono text-slate-500">{emp.device_code || "-"}</td>
                    <td className="px-4 py-2.5 font-semibold text-slate-900">{emp.full_name}</td>
                    <td className="px-4 py-2.5 text-slate-600">{emp.department_name}</td>
                    <td className="px-4 py-2.5 font-mono text-slate-700">
                      {editingPhoneId === emp.id ? (
                        <div className="flex items-center gap-1">
                          <input
                            type="text"
                            value={phoneDraft}
                            onChange={(e) => setPhoneDraft(e.target.value)}
                            placeholder="10-digit mobile"
                            className="w-28 px-2 py-1 rounded border border-slate-300 text-xs"
                          />
                          <button
                            type="button"
                            disabled={savingPhone}
                            onClick={() => saveTeacherPhone(emp)}
                            className="px-2 py-1 rounded bg-blue-600 text-white text-[11px] font-semibold"
                          >
                            Save
                          </button>
                          <button
                            type="button"
                            onClick={() => setEditingPhoneId(null)}
                            className="px-1.5 py-1 rounded border border-slate-200 text-[11px]"
                          >
                            Cancel
                          </button>
                        </div>
                      ) : (
                        <div className="flex items-center gap-1.5">
                          <span className={emp.phone_number ? "text-slate-800" : "text-slate-400"}>
                            {emp.phone_number ? (
                              <span className="inline-flex items-center gap-1">
                                <Phone className="w-3 h-3 text-emerald-600" />
                                {emp.phone_number}
                              </span>
                            ) : (
                              "—"
                            )}
                          </span>
                          {userRole === "ADMIN" && (
                            <button
                              type="button"
                              onClick={() => {
                                setEditingPhoneId(emp.id);
                                setPhoneDraft(emp.phone_number || "");
                              }}
                              title="Edit phone number"
                              className="p-1 rounded hover:bg-slate-200 text-slate-500"
                            >
                              <Pencil className="w-3 h-3" />
                            </button>
                          )}
                        </div>
                      )}
                    </td>
                    <td className="px-4 py-2.5">
                      <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full bg-emerald-50 text-emerald-700 border border-emerald-200 font-semibold">
                        <UserCheck className="w-3 h-3" /> {emp.status || "Working"}
                      </span>
                    </td>
                    <td className="px-4 py-2.5 text-right">
                      <button
                        onClick={() => openHistory(emp)}
                        className="px-3 py-1 rounded-md bg-blue-50 hover:bg-blue-100 text-blue-700 font-semibold"
                      >
                        View Attendance
                      </button>
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </div>

      {/* Individual Teacher History Modal */}
      {selectedEmp && (
        <div className="fixed inset-0 bg-slate-900/50 z-50 flex items-center justify-center p-4">
          <div className="bg-white rounded-2xl max-w-4xl w-full max-h-[85vh] flex flex-col shadow-xl overflow-hidden">
            <div className="px-6 py-4 border-b border-slate-200 flex items-center justify-between">
              <div>
                <h3 className="text-base font-bold text-slate-900">
                  {selectedEmp.full_name} (Code: {selectedEmp.employee_code})
                </h3>
                <p className="text-xs text-slate-500">{selectedEmp.department_name}</p>
              </div>
              <button
                onClick={() => {
                  setSelectedEmp(null);
                  setHistory(null);
                }}
                className="p-1.5 rounded-lg hover:bg-slate-100 text-slate-500"
              >
                <X className="w-5 h-5" />
              </button>
            </div>

            <div className="p-6 overflow-y-auto space-y-4">
              {historyLoading ? (
                <p className="text-sm text-slate-500 text-center py-8">Loading history...</p>
              ) : history ? (
                <>
                  <div className="grid grid-cols-2 sm:grid-cols-6 gap-3 text-center">
                    <div className="p-3 rounded-lg bg-emerald-50 border border-emerald-200">
                      <div className="text-[11px] text-emerald-700">Present</div>
                      <div className="text-lg font-bold text-emerald-800">{history.summary.present}</div>
                    </div>
                    <div className="p-3 rounded-lg bg-amber-50 border border-amber-200">
                      <div className="text-[11px] text-amber-700">Half Day</div>
                      <div className="text-lg font-bold text-amber-800">{history.summary.half_day}</div>
                    </div>
                    <div className="p-3 rounded-lg bg-red-50 border border-red-200">
                      <div className="text-[11px] text-red-700">Absent</div>
                      <div className="text-lg font-bold text-red-800">{history.summary.absent}</div>
                    </div>
                    <div className="p-3 rounded-lg bg-orange-50 border border-orange-200">
                      <div className="text-[11px] text-orange-700">Late</div>
                      <div className="text-lg font-bold text-orange-800">{history.summary.late}</div>
                    </div>
                    <div className="p-3 rounded-lg bg-blue-50 border border-blue-200">
                      <div className="text-[11px] text-blue-700">Early Out</div>
                      <div className="text-lg font-bold text-blue-800">{history.summary.early}</div>
                    </div>
                    <div className="p-3 rounded-lg bg-slate-100 border border-slate-200">
                      <div className="text-[11px] text-slate-600">Weekly Off</div>
                      <div className="text-lg font-bold text-slate-800">{history.summary.weekly_off}</div>
                    </div>
                  </div>

                  <div className="overflow-x-auto">
                    <table className="w-full text-left text-xs border border-slate-200 rounded-lg overflow-hidden">
                    <thead className="bg-slate-50 border-b border-slate-200">
                      <tr>
                        <th className="px-3 py-2">Date</th>
                        <th className="px-3 py-2">In</th>
                        <th className="px-3 py-2">Out</th>
                        <th className="px-3 py-2">Work Dur</th>
                        <th className="px-3 py-2">Status</th>
                        <th className="px-3 py-2">Punches</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100">
                      {history.records.map((r) => (
                        <tr key={r.id}>
                          <td className="px-3 py-2 time-text">{r.attendance_date}</td>
                          <td className="px-3 py-2 time-text whitespace-nowrap">{formatClockTime(r.actual_in)}</td>
                          <td className="px-3 py-2 time-text whitespace-nowrap">
                            {r.is_system_entry_out ? (
                              <span className="text-amber-700 font-semibold">Missed OUT</span>
                            ) : (
                              formatClockTime(r.actual_out)
                            )}
                          </td>
                          <td className="px-3 py-2 time-text whitespace-nowrap">{formatMinutes(r.work_duration_minutes)}</td>
                          <td className="px-3 py-2">
                            <StatusBadge code={r.status_code} isLate={r.is_late} />
                          </td>
                          <td className="px-3 py-2 font-mono text-[11px] text-slate-500">
                            {r.punch_records || "-"}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                    </table>
                  </div>
                </>
              ) : null}
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
